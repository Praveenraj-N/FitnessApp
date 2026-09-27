"""Build seeds/data/{foods,servings}.csv from USDA FoodData Central downloads.

Nutrient values and portion weights are copied from USDA data unchanged (public domain, CC0);
only names, aliases, categories and diet labels come from seeds/usda_selection.csv.

Usage (from apps/api):
    uv run python -m seeds.build_usda <fdc_dir>

<fdc_dir> must contain the extracted CSV folders:
    FoodData_Central_survey_food_csv_2024-10-31/   (FNDDS)
    FoodData_Central_sr_legacy_food_csv_2018-04/   (SR Legacy)
"""

import csv
import sys
from collections import defaultdict
from pathlib import Path

SEEDS = Path(__file__).parent
DATASETS = {
    "fndds": (
        "FoodData_Central_survey_food_csv_2024-10-31",
        "FNDDS 2021-2023 (FDC release 2024-10-31)",
    ),
    "sr": ("FoodData_Central_sr_legacy_food_csv_2018-04", "SR Legacy (FDC release 2018-04)"),
}
# FNDDS keys food_nutrient by legacy nutrient number; SR Legacy by nutrient id.
NUTRIENTS = {
    "calories": ("1008", "208"),
    "protein_g": ("1003", "203"),
    "fat_g": ("1004", "204"),
    "carbs_g": ("1005", "205"),
    "fiber_g": ("1079", "291"),
    "sugar_g": ("2000", "269"),
    "sodium_mg": ("1093", "307"),
}
REQUIRED = ("calories", "protein_g", "carbs_g", "fat_g")
SKIP_PORTIONS = (
    "surface inch",
    "quantity not specified",
    "guideline amount",
    "school container",
    "pot (",
    "quart",
    "melted",
    "nlea serving",
)
# Default portion when no household portion is marked default; first match wins.
DEFAULT_HINTS = ("1 piece", "1 medium", "1 cup", "1 serving", "1 container", "1 slice")


def _csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _dataset_dir(root: Path, key: str) -> Path:
    folder = root / DATASETS[key][0]
    nested = folder / DATASETS[key][0]
    return nested if nested.exists() else folder


def _portion_label(row: dict[str, str], units: dict[str, str]) -> str:
    description = (row.get("portion_description") or "").strip()
    if description:
        label = description
    else:
        amount = row.get("amount", "").rstrip("0").rstrip(".") or "1"
        unit = units.get(row.get("measure_unit_id", ""), "")
        unit = "" if unit in ("undetermined", "") else unit
        label = " ".join(p for p in (amount, unit, (row.get("modifier") or "").strip()) if p)
    return label.replace("1 item", "1 piece")


def _default_index(labels: list[str]) -> int:
    lowered = [label.lower() for label in labels]
    for hint in DEFAULT_HINTS:
        for i, label in enumerate(lowered):
            if label.startswith(hint):
                return i
    return 0


def build(fdc_root: Path) -> None:  # noqa: PLR0912, PLR0915 - linear data pipeline
    selection = _csv(SEEDS / "usda_selection.csv")
    wanted: dict[str, set[str]] = defaultdict(set)
    for row in selection:
        wanted[row["dataset"]].add(row["fdc_id"])

    nutrients: dict[str, dict[str, float]] = defaultdict(dict)
    descriptions: dict[str, str] = {}
    portions: dict[str, list[tuple[str, float]]] = defaultdict(list)

    for key, ids in wanted.items():
        folder = _dataset_dir(fdc_root, key)
        by_number = {v: k for k, pair in NUTRIENTS.items() for v in pair}
        for r in _csv(folder / "food.csv"):
            if r["fdc_id"] in ids:
                descriptions[r["fdc_id"]] = r["description"]
        for r in _csv(folder / "food_nutrient.csv"):
            if r["fdc_id"] in ids and r["nutrient_id"] in by_number and r["amount"] != "":
                nutrients[r["fdc_id"]].setdefault(by_number[r["nutrient_id"]], float(r["amount"]))
        units = {u["id"]: u["name"] for u in _csv(folder / "measure_unit.csv")}
        for r in _csv(folder / "food_portion.csv"):
            if r["fdc_id"] not in ids or not r.get("gram_weight"):
                continue
            label = _portion_label(r, units)
            if any(skip in label.lower() for skip in SKIP_PORTIONS):
                continue
            portions[r["fdc_id"]].append((label, float(r["gram_weight"])))

    household_rows = _csv(SEEDS / "household_portions.csv")
    foods_out, servings_out, problems = [], [], []
    for row in selection:
        fdc_id = row["fdc_id"]
        values = nutrients.get(fdc_id, {})
        missing = [n for n in REQUIRED if n not in values]
        if fdc_id not in descriptions or missing:
            problems.append(f"{fdc_id} {row['name']}: missing {missing or 'food record'}")
            continue
        source = f"usda_{row['dataset']}"
        foods_out.append(
            {
                "source": source,
                "source_ref": fdc_id,
                "name": row["name"],
                "aliases": row["aliases"],
                "category": row["category"],
                "diet_type": row["diet_type"],
                "cuisine": row["cuisine"],
                **{n: values.get(n, "") for n in NUTRIENTS},
                "usda_description": descriptions[fdc_id],
                "usda_dataset": DATASETS[row["dataset"]][1],
            }
        )
        household = [h for h in household_rows if h["fdc_id"] == fdc_id]
        rows = [(h["label"], float(h["grams"]), h["is_default"] == "1") for h in household]
        rows += [(label, grams, False) for label, grams in portions.get(fdc_id, [])]
        seen: set[str] = set()
        unique = []
        for label, grams, is_default in rows:
            if label.lower() not in seen:
                seen.add(label.lower())
                unique.append((label, grams, is_default))
        if unique and not any(d for _, _, d in unique):
            idx = _default_index([label for label, _, _ in unique])
            unique[idx] = (unique[idx][0], unique[idx][1], True)
        for sort, (label, grams, is_default) in enumerate(unique):
            servings_out.append(
                {
                    "source_ref": fdc_id,
                    "label": label,
                    "grams": grams,
                    "is_default": int(is_default),
                    "sort_order": sort,
                }
            )

    out = SEEDS / "data"
    out.mkdir(exist_ok=True)
    with (out / "foods.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(foods_out[0]))
        writer.writeheader()
        writer.writerows(foods_out)
    with (out / "servings.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["source_ref", "label", "grams", "is_default", "sort_order"]
        )
        writer.writeheader()
        writer.writerows(servings_out)

    print(f"foods: {len(foods_out)}, servings: {len(servings_out)}")
    for p in problems:
        print("SKIPPED", p)
    if problems:
        sys.exit(1)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
