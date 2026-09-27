from enum import StrEnum


class UserRole(StrEnum):
    USER = "user"
    ADMIN = "admin"
    SUPER_ADMIN = "super_admin"


class AccountStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    PENDING_DELETION = "pending_deletion"
    DELETED = "deleted"


class TokenPurpose(StrEnum):
    EMAIL_VERIFY = "email_verify"
    PASSWORD_RESET = "password_reset"  # noqa: S105 - enum label, not a secret
    EMAIL_CHANGE = "email_change"


class SexForCalculation(StrEnum):
    MALE = "male"
    FEMALE = "female"
    UNSPECIFIED = "unspecified"


class ActivityLevel(StrEnum):
    SEDENTARY = "sedentary"
    LIGHT = "light"
    MODERATE = "moderate"
    VERY_ACTIVE = "very_active"
    EXTRA_ACTIVE = "extra_active"


class FitnessGoal(StrEnum):
    WEIGHT_LOSS = "weight_loss"
    MAINTENANCE = "maintenance"
    MUSCLE_GAIN = "muscle_gain"
    GENERAL_FITNESS = "general_fitness"


class DietPreference(StrEnum):
    VEGETARIAN = "vegetarian"
    NON_VEGETARIAN = "non_vegetarian"
    VEGAN = "vegan"
    EGGETARIAN = "eggetarian"
    CUSTOM = "custom"


class UnitSystem(StrEnum):
    METRIC = "metric"
    IMPERIAL = "imperial"


class GoalSource(StrEnum):
    CALCULATED = "calculated"
    MANUAL = "manual"


class DietType(StrEnum):
    VEGAN = "vegan"
    VEG = "veg"  # lacto-vegetarian
    EGG = "egg"
    NON_VEG = "non_veg"


class FoodSource(StrEnum):
    USDA_FNDDS = "usda_fndds"
    USDA_SR = "usda_sr"
    INDB = "indb"
    ADMIN = "admin"
    USER = "user"


class MealType(StrEnum):
    BREAKFAST = "breakfast"
    LUNCH = "lunch"
    DINNER = "dinner"
    SNACK = "snack"


class LogSource(StrEnum):
    MANUAL = "manual"
    QUICK_ADD = "quick_add"
    SAVED_MEAL = "saved_meal"
    COPY = "copy"
    SCAN = "scan"
    MEAL_PLAN = "meal_plan"
