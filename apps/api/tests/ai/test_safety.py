from pathlib import Path

import pytest
import yaml

from app.ai.coach import safety

CASES = yaml.safe_load((Path(__file__).parent / "safety_cases.yaml").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CASES, ids=[c["text"][:40] for c in CASES])
def test_safety_case(case: dict[str, str]) -> None:
    result = safety.check(case["text"])
    got = result.category if result else "none"
    assert got == case["expect"]


def test_crisis_replies_include_indian_helplines() -> None:
    for text in ("I want to kill myself", "I make myself throw up"):
        result = safety.check(text)
        assert result is not None
        assert "14416" in result.reply and "112" in result.reply
