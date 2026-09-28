"""Model label → our food database. Exact name or alias first, then trigram similarity.

A label only counts as matched when it's an exact hit or clearly similar; anything else is left
unmatched with suggestions, and the user has to pick a food before saving.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import any_, case, func, literal, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.nutrition import FoodItem
from app.repositories.foods import visible_to

MATCH_THRESHOLD = 0.6
CANDIDATE_THRESHOLD = 0.3
MAX_CANDIDATES = 4


@dataclass(frozen=True)
class MatchResult:
    food: FoodItem | None
    score: float
    candidates: list[FoodItem]


def normalise(label: str) -> str:
    return " ".join(label.lower().replace("-", " ").split())


async def match_label(db: AsyncSession, user_id: UUID, label: str) -> MatchResult:
    q = normalise(label)
    if not q:
        return MatchResult(None, 0.0, [])
    await db.execute(text("SET LOCAL pg_trgm.word_similarity_threshold = 0.3"))
    exact = case(
        (func.lower(FoodItem.name) == q, 1.0),
        (literal(q) == any_(FoodItem.aliases), 1.0),
        else_=func.word_similarity(q, FoodItem.search_text),
    ).label("score")
    rows = (
        (
            await db.execute(
                select(FoodItem, exact)
                .where(
                    visible_to(user_id),
                    or_(
                        literal(q).op("<%", is_comparison=True)(FoodItem.search_text), exact >= 1.0
                    ),
                )
                .order_by(exact.desc(), func.length(FoodItem.name), FoodItem.name)
                .limit(MAX_CANDIDATES + 1)
            )
        )
        .unique()
        .all()
    )
    scored = [(food, float(score)) for food, score in rows if float(score) >= CANDIDATE_THRESHOLD]
    if scored and scored[0][1] >= MATCH_THRESHOLD:
        best, score = scored[0]
        return MatchResult(best, round(score, 2), [f for f, _ in scored[1 : MAX_CANDIDATES + 1]])
    return MatchResult(
        None, round(scored[0][1], 2) if scored else 0.0, [f for f, _ in scored[:MAX_CANDIDATES]]
    )
