"""Stateless public calculators (used by the marketing site). Metric units only."""

from datetime import date

from fastapi import APIRouter

from app.api.deps import Limiter, ReqCtx
from app.schemas.common import Envelope, ok
from app.schemas.tools import BmiRequest, BmrRequest, TdeeRequest
from app.schemas.user import BmiOut, BmrOut, TargetsOut, TdeeOut
from app.services import calculations
from app.services.user_service import METRICS_DISCLAIMER

router = APIRouter(prefix="/tools", tags=["tools"])

_LIMIT = "60/minute"


def _age(data: BmrRequest) -> int:
    if data.age is not None:
        return data.age
    assert data.date_of_birth is not None
    return calculations.age_on(data.date_of_birth, date.today())


@router.post("/bmi", response_model=Envelope[BmiOut])
async def bmi(data: BmiRequest, limiter: Limiter, ctx: ReqCtx) -> Envelope[BmiOut]:
    await limiter.check(_LIMIT, "tools:ip", ctx.ip or "")
    result = calculations.bmi(data.weight_kg, data.height_cm)
    return ok(BmiOut(bmi=result.bmi, category=result.category, explanation=result.explanation))


@router.post("/bmr", response_model=Envelope[BmrOut])
async def bmr(data: BmrRequest, limiter: Limiter, ctx: ReqCtx) -> Envelope[BmrOut]:
    await limiter.check(_LIMIT, "tools:ip", ctx.ip or "")
    result = calculations.bmr_mifflin_st_jeor(
        data.weight_kg, data.height_cm, _age(data), data.sex_for_calculation
    )
    return ok(BmrOut(bmr=result.bmr, precise=result.precise, explanation=result.explanation))


class TdeeResponse(TdeeOut):
    bmr: int
    suggested_targets: TargetsOut
    disclaimer: str


@router.post("/tdee", response_model=Envelope[TdeeResponse])
async def tdee(data: TdeeRequest, limiter: Limiter, ctx: ReqCtx) -> Envelope[TdeeResponse]:
    await limiter.check(_LIMIT, "tools:ip", ctx.ip or "")
    bmr_value = calculations.bmr_mifflin_st_jeor(
        data.weight_kg, data.height_cm, _age(data), data.sex_for_calculation
    ).bmr
    tdee_value = calculations.tdee(bmr_value, data.activity_level)
    targets = calculations.suggested_targets(
        tdee_value, bmr_value, data.fitness_goal, data.weight_kg
    )
    factor = calculations.ACTIVITY_FACTORS[data.activity_level]
    return ok(
        TdeeResponse(
            tdee=tdee_value,
            bmr=bmr_value,
            activity_level=data.activity_level,
            activity_factor=factor,
            explanation=f"Estimated BMR x {factor} activity factor.",
            suggested_targets=TargetsOut(goal=data.fitness_goal, **targets.__dict__),
            disclaimer=METRICS_DISCLAIMER,
        )
    )
