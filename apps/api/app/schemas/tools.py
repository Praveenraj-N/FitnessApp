from datetime import date
from typing import Self

from pydantic import BaseModel, Field, model_validator

from app.models.enums import ActivityLevel, FitnessGoal, SexForCalculation


class BmiRequest(BaseModel):
    weight_kg: float = Field(ge=20, le=500)
    height_cm: float = Field(ge=50, le=280)


class BmrRequest(BmiRequest):
    age: int | None = Field(default=None, ge=18, le=100)
    date_of_birth: date | None = None
    sex_for_calculation: SexForCalculation

    @model_validator(mode="after")
    def _age_source(self) -> Self:
        if (self.age is None) == (self.date_of_birth is None):
            raise ValueError("Provide exactly one of age or date_of_birth.")
        return self


class TdeeRequest(BmrRequest):
    activity_level: ActivityLevel
    fitness_goal: FitnessGoal = FitnessGoal.MAINTENANCE
