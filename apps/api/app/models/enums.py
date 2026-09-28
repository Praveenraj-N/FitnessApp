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
    ACCOUNT_RESTORE = "account_restore"


class NotificationType(StrEnum):
    MEAL_REMINDER = "meal_reminder"  # nothing logged today by the chosen time
    WORKOUT_REMINDER = "workout_reminder"  # a planned training day with no workout yet
    WEIGH_IN_REMINDER = "weigh_in_reminder"  # weekly, when there's no weigh-in for 7 days
    PR = "pr"
    ACHIEVEMENT = "achievement"
    SUBSCRIPTION = "subscription"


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


class BodyRegion(StrEnum):
    UPPER = "upper"
    LOWER = "lower"
    CORE = "core"
    FULL = "full"


class Equipment(StrEnum):
    BARBELL = "barbell"
    DUMBBELL = "dumbbell"
    MACHINE = "machine"
    CABLE = "cable"
    BODYWEIGHT = "bodyweight"
    KETTLEBELL = "kettlebell"
    BAND = "band"
    SMITH_MACHINE = "smith_machine"
    CARDIO_MACHINE = "cardio_machine"
    OTHER = "other"


class Difficulty(StrEnum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class Mechanic(StrEnum):
    COMPOUND = "compound"
    ISOLATION = "isolation"


class TrackingType(StrEnum):
    WEIGHT_REPS = "weight_reps"
    REPS = "reps"
    DURATION = "duration"
    DISTANCE_DURATION = "distance_duration"


class SetType(StrEnum):
    WARMUP = "warmup"
    WORKING = "working"
    DROP = "drop"
    FAILURE = "failure"


class SessionStatus(StrEnum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class PRType(StrEnum):
    MAX_WEIGHT = "max_weight"
    EST_1RM = "est_1rm"
    MAX_REPS = "max_reps"
    MAX_SET_VOLUME = "max_set_volume"
    MAX_SESSION_VOLUME = "max_session_volume"
    MAX_DURATION = "max_duration"
    MAX_DISTANCE = "max_distance"


class PhotoPose(StrEnum):
    FRONT = "front"
    SIDE = "side"
    BACK = "back"


class ScanStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CONFIRMED = "confirmed"
    DISCARDED = "discarded"


class AIRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class AIFeature(StrEnum):
    FOOD_SCAN = "food_scan"
    COACH = "coach"
    INSIGHT = "insight"


class BillingInterval(StrEnum):
    MONTH = "month"
    YEAR = "year"


class SubscriptionStatus(StrEnum):
    CREATED = "created"  # checkout started, nothing paid
    PENDING = "pending"  # checkout signature verified; waiting for the webhook
    ACTIVE = "active"
    HALTED = "halted"  # renewal failed after retries
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    EXPIRED = "expired"


class PaymentStatus(StrEnum):
    CREATED = "created"
    AUTHORIZED = "authorized"
    CAPTURED = "captured"
    FAILED = "failed"
    REFUNDED = "refunded"


class ReportType(StrEnum):
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class ReportFormat(StrEnum):
    PDF = "pdf"
    CSV = "csv"


class JobStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
