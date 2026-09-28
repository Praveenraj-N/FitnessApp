"""Importing this package registers every model on Base.metadata (used by Alembic)."""

from app.models.achievements import Achievement, UserAchievement
from app.models.ai import AIConversation, AIMessage, AIUsageEvent, FoodScan, FoodScanItem
from app.models.audit import AuditLog
from app.models.auth import AuthToken, UserSession
from app.models.goal import Goal
from app.models.nutrition import (
    FoodCategory,
    FoodItem,
    FoodLog,
    FoodServing,
    SavedMeal,
    SavedMealItem,
    UserFavoriteFood,
)
from app.models.progress import BodyMeasurement, ProgressPhoto
from app.models.user import User, UserProfile
from app.models.workouts import (
    Exercise,
    ExerciseSet,
    MuscleGroup,
    PersonalRecord,
    WorkoutPlan,
    WorkoutPlanDay,
    WorkoutPlanExercise,
    WorkoutSession,
)

__all__ = [
    "AIConversation",
    "AIMessage",
    "AIUsageEvent",
    "Achievement",
    "AuditLog",
    "AuthToken",
    "BodyMeasurement",
    "Exercise",
    "ExerciseSet",
    "FoodCategory",
    "FoodItem",
    "FoodLog",
    "FoodScan",
    "FoodScanItem",
    "FoodServing",
    "Goal",
    "MuscleGroup",
    "PersonalRecord",
    "ProgressPhoto",
    "SavedMeal",
    "SavedMealItem",
    "User",
    "UserAchievement",
    "UserFavoriteFood",
    "UserProfile",
    "UserSession",
    "WorkoutPlan",
    "WorkoutPlanDay",
    "WorkoutPlanExercise",
    "WorkoutSession",
]
