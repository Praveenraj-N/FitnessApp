# FitTrack AI — Database Design

PostgreSQL 17 · SQLAlchemy 2.0 ORM · Alembic migrations (every schema change goes through a migration; production is never modified by hand).

## 1. Conventions

| Convention | Rule |
|---|---|
| Primary keys | `uuid`, UUIDv7 generated in the app (time-ordered, so B-tree friendly). Exception: `audit_logs` and `ai_usage_events` use `bigint identity` because they are high-volume, append-only tables. |
| Timestamps | `timestamptz`, stored in UTC. Every table has `created_at` and `updated_at` (defaults `now()`; `updated_at` is maintained by the ORM). |
| Local dates | Diary, measurement and streak dates are `date` values in the **user's timezone**, computed at write time. |
| Units | kg, cm, g, ml, kcal, mg (sodium). Nutrients use `numeric(8,2)`, weights `numeric(6,2)`. |
| Money | `integer` minor units (paise) plus `char(3)` currency |
| Enums | Native Postgres enums, created and altered in migrations |
| Soft delete | Only on `users` (`deleted_at`) and user-owned content that must survive for billing and audit. Everything else is deleted outright. |
| Extensions | `citext` (case-insensitive email), `pg_trgm` (food and exercise search) |
| FKs | Always indexed. `ON DELETE CASCADE` for user-owned child rows, `RESTRICT` for reference data (foods and exercises referenced by logs). |
| Naming | `snake_case`, plural table names. Constraint names come from the SQLAlchemy naming convention so Alembic autogenerate is deterministic. |

### Deviations from the brief's entity list (with reasons)

| Brief entity | Design | Why |
|---|---|---|
| `admin_users` | `users.role` enum (`user`, `admin`, `super_admin`) | One identity and one auth path. A separate admin table duplicates credentials and sessions. |
| `nutrition_logs` | Not stored; daily totals are computed with `SUM` over `food_logs (user_id, log_date)` | Avoids drift between totals and entries. A cache table can be added later if profiling shows a need. |
| `meal_logs` | `saved_meals` + `saved_meal_items` (reusable meals); a diary "meal" is `food_logs.meal_type` | The brief's "saved meals" and "repeat breakfast" need templates, not another log table |
| `food_scan_results` | `food_scans` (one image) + `food_scan_items` (one detected food) | One image contains many foods |
| Food nutrient basis | `food_items` stores nutrients per 100 g only (no `base_unit`). Liquids use USDA gram weights. A `search_text` column (name + aliases, lower-cased) carries the trigram index. `meal_type` has no `custom` value; a `meal_label` names custom meals within the four types. | Simpler maths and one search index |
| Workout plans | `workout_plan_days.weekday` (0 = Monday) instead of `day_index`: plans are weekly. Templates store training days only; user plans store all 7. `workout_sessions` has `exercise_ids` (the logger's exercise order, including exercises with no sets yet). Sessions have no `discarded` status: discarding deletes the row. | Simpler "today's workout" and editing |
| Records and achievements | `personal_records` gains `previous_value` (null = first-time baseline, not celebrated). Achievements use a `metric` + `threshold` pair instead of JSON criteria. `user_streaks` isn't stored: streaks are computed from logged dates (food: days in a row; workouts: weeks in a row meeting the weekly target). | Fewer places for counts to drift |
| (new) | `user_sessions`, `auth_tokens`, `food_servings`, `workout_plan_days`, `plans`, `invoices`, `payment_events`, `user_achievements`, `user_streaks`, `notification_preferences`, `meal_plan_*`, `ai_usage_events`, `reports`, `user_favorite_foods` | Needed to meet the functional requirements |

## 2. ER diagrams

These are split by domain for readability. PK = primary key, FK = foreign key, UK = unique key.

### 2.1 Identity, profile, goals, notifications, audit

```mermaid
erDiagram
    users ||--|| user_profiles : has
    users ||--o{ user_sessions : "logs in via"
    users ||--o{ auth_tokens : "verifies/resets with"
    users ||--o{ goals : "sets (versioned)"
    users ||--o{ notifications : receives
    users ||--o{ notification_preferences : configures
    users ||--o{ audit_logs : "acts in"
    users ||--o{ user_achievements : unlocks
    achievements ||--o{ user_achievements : "awarded as"
    users ||--o{ user_streaks : maintains

    users {
        uuid id PK
        citext email UK
        text name
        text phone UK "nullable"
        text password_hash "argon2id"
        timestamptz email_verified_at
        timestamptz phone_verified_at
        user_role role
        account_status status
        timestamptz last_login_at
        timestamptz terms_accepted_at
        timestamptz health_data_consent_at
        timestamptz deleted_at
    }
    user_profiles {
        uuid user_id PK,FK
        date date_of_birth
        sex_for_calc sex_for_calculation
        text gender_identity "optional, display only"
        numeric height_cm
        numeric weight_kg "baseline; latest body_measurement wins"
        activity_level activity_level
        fitness_goal fitness_goal
        diet_preference diet_preference
        text_array allergies
        unit_system unit_system
        smallint workout_days_per_week
        text timezone "IANA"
        text avatar_key
        timestamptz onboarding_completed_at
    }
    user_sessions {
        uuid id PK
        uuid user_id FK
        uuid family_id "rotation chain"
        bytea refresh_token_hash UK
        text user_agent
        inet ip
        timestamptz expires_at
        timestamptz rotated_at
        timestamptz revoked_at
    }
    auth_tokens {
        uuid id PK
        uuid user_id FK
        token_purpose purpose
        bytea token_hash UK
        citext new_email "email_change only"
        timestamptz expires_at
        timestamptz used_at
    }
    goals {
        uuid id PK
        uuid user_id FK
        fitness_goal goal_type
        integer target_calories
        numeric protein_g
        numeric carbs_g
        numeric fat_g
        numeric fiber_g
        numeric target_weight_kg
        goal_source source "calculated|manual"
        date effective_from
    }
    achievements {
        uuid id PK
        text code UK
        text name
        text description
        text icon
        jsonb criteria
    }
    user_achievements {
        uuid user_id PK,FK
        uuid achievement_id PK,FK
        timestamptz unlocked_at
    }
    user_streaks {
        uuid user_id PK,FK
        streak_type type PK "workout|food_log"
        integer current_count
        integer longest_count
        date last_activity_date
    }
    notifications {
        uuid id PK
        uuid user_id FK
        notification_type type
        text title
        text body
        text link "app path"
        text dedupe_key "unique per user"
        timestamptz read_at
        timestamptz emailed_at
        timestamptz created_at
    }
    notification_preferences {
        uuid user_id PK,FK
        notification_type type PK
        boolean in_app
        boolean email "reminders only"
        time local_time "reminders only"
    }
    audit_logs {
        bigint id PK
        uuid actor_user_id FK
        text action
        text target_type
        text target_id
        inet ip
        text user_agent
        jsonb metadata
        timestamptz created_at
    }
```

### 2.2 Nutrition and AI food scan

```mermaid
erDiagram
    food_categories ||--o{ food_categories : parent
    food_categories ||--o{ food_items : groups
    food_items ||--o{ food_servings : "measured by"
    users ||--o{ food_items : "creates custom"
    users ||--o{ food_logs : records
    food_items ||--o{ food_logs : "logged as"
    food_servings ||--o{ food_logs : "serving used"
    users ||--o{ saved_meals : saves
    saved_meals ||--o{ saved_meal_items : contains
    food_items ||--o{ saved_meal_items : references
    users ||--o{ user_favorite_foods : favourites
    food_items ||--o{ user_favorite_foods : favourited
    users ||--o{ food_scans : uploads
    food_scans ||--o{ food_scan_items : detects
    food_items ||--o{ food_scan_items : "matched to"
    food_scan_items ||--o| food_logs : "confirmed as"

    food_categories {
        uuid id PK
        uuid parent_id FK
        text name
        text slug UK
    }
    food_items {
        uuid id PK
        text name
        text_array aliases "regional names: e.g. parotta/porotta"
        uuid category_id FK
        text cuisine
        diet_type diet_type "veg|egg|non_veg|vegan"
        base_unit base_unit "g|ml"
        numeric calories_per_100
        numeric protein_per_100
        numeric carbs_per_100
        numeric fat_per_100
        numeric fiber_per_100
        numeric sugar_per_100
        numeric sodium_mg_per_100
        food_source source "ifct|indb|usda|admin|user|ai"
        text source_ref
        boolean verified
        uuid created_by_user_id FK "null = global"
        boolean is_active
    }
    food_servings {
        uuid id PK
        uuid food_id FK
        text label "1 medium idli / 1 cup / 1 tbsp"
        serving_unit unit "g|ml|piece|cup|tbsp|tsp|bowl|custom"
        numeric quantity
        numeric grams_equivalent
        boolean is_default
    }
    food_logs {
        uuid id PK
        uuid user_id FK
        date log_date
        meal_type meal_type
        text meal_label "custom meals"
        uuid food_id FK "nullable (quick-add kcal)"
        uuid serving_id FK
        text food_name_snapshot
        numeric quantity
        numeric amount_g
        numeric calories
        numeric protein_g
        numeric carbs_g
        numeric fat_g
        numeric fiber_g
        numeric sugar_g
        numeric sodium_mg
        log_source source "manual|scan|saved_meal|repeat|meal_plan|quick_add"
        uuid scan_item_id FK
        timestamptz logged_at
    }
    saved_meals {
        uuid id PK
        uuid user_id FK
        text name
        meal_type default_meal_type
    }
    saved_meal_items {
        uuid id PK
        uuid saved_meal_id FK
        uuid food_id FK
        uuid serving_id FK
        numeric quantity
        smallint position
    }
    user_favorite_foods {
        uuid user_id PK,FK
        uuid food_id PK,FK
    }
    food_scans {
        uuid id PK
        uuid user_id FK
        text image_key
        scan_status status
        text provider
        text model
        jsonb raw_response
        text error_code
        integer latency_ms
        boolean is_food_image
        timestamptz completed_at
        timestamptz confirmed_at
    }
    food_scan_items {
        uuid id PK
        uuid scan_id FK
        smallint position
        text detected_label
        numeric confidence
        text household_measure
        text model_notes
        numeric estimated_grams "clamped 5 to 1500"
        uuid matched_food_id FK "what the matcher proposed"
        numeric match_score
        uuid_array candidate_food_ids "suggestions for unmatched items"
        uuid food_id FK "current choice (editable)"
        numeric grams "current portion (editable)"
        numeric calories "from food_items x grams"
        numeric protein_g
        numeric carbs_g
        numeric fat_g
        boolean user_added
        boolean user_edited
        uuid food_log_id FK "set on confirm"
    }
```

### 2.3 Workouts

```mermaid
erDiagram
    muscle_groups ||--o{ exercises : "primary for"
    exercises ||--o{ exercise_secondary_muscles : has
    muscle_groups ||--o{ exercise_secondary_muscles : "secondary for"
    users ||--o{ workout_plans : owns
    workout_plans ||--o{ workout_plan_days : schedules
    workout_plan_days ||--o{ workout_plan_exercises : prescribes
    exercises ||--o{ workout_plan_exercises : "used in"
    users ||--o{ workout_sessions : performs
    workout_plan_days ||--o{ workout_sessions : "instantiated as"
    workout_sessions ||--o{ exercise_sets : contains
    exercises ||--o{ exercise_sets : "performed as"
    users ||--o{ personal_records : achieves
    exercises ||--o{ personal_records : "records for"
    exercise_sets ||--o| personal_records : "set that set it"

    muscle_groups {
        uuid id PK
        text name
        text slug UK
        body_region region
    }
    exercises {
        uuid id PK
        text name
        text slug UK
        text description
        uuid primary_muscle_group_id FK
        equipment equipment
        difficulty difficulty
        mechanic mechanic "compound|isolation"
        tracking_type tracking_type "weight_reps|reps|duration|distance_duration"
        text_array instructions
        text safety_notes
        text video_url
        text image_url
        numeric default_increment_kg
        uuid created_by_user_id FK "null = global"
    }
    exercise_secondary_muscles {
        uuid exercise_id PK,FK
        uuid muscle_group_id PK,FK
    }
    workout_plans {
        uuid id PK
        uuid user_id FK "null = template"
        text name
        text description
        smallint days_per_week
        boolean is_template
        boolean is_active
        uuid source_template_id FK
    }
    workout_plan_days {
        uuid id PK
        uuid plan_id FK
        smallint day_index
        text name "Push / Upper / Rest"
        boolean is_rest_day
    }
    workout_plan_exercises {
        uuid id PK
        uuid plan_day_id FK
        uuid exercise_id FK
        smallint position
        smallint target_sets
        smallint target_reps_min
        smallint target_reps_max
        smallint rest_seconds
        text notes
    }
    workout_sessions {
        uuid id PK
        uuid user_id FK
        uuid plan_day_id FK
        uuid client_id UK "idempotency"
        text name
        date session_date
        timestamptz started_at
        timestamptz ended_at
        integer duration_seconds
        session_status status
        numeric total_volume_kg
        text notes
    }
    exercise_sets {
        uuid id PK "client-generated"
        uuid session_id FK
        uuid user_id FK "denormalised for history queries"
        uuid exercise_id FK
        smallint exercise_order
        smallint set_number
        set_type set_type "warmup|working|drop|failure"
        numeric weight_kg
        smallint reps
        integer duration_seconds
        numeric distance_m
        numeric rpe
        smallint rest_seconds
        text notes
        timestamptz completed_at
    }
    personal_records {
        uuid id PK
        uuid user_id FK
        uuid exercise_id FK
        pr_type record_type
        numeric value
        numeric weight_kg
        smallint reps
        uuid set_id FK
        uuid session_id FK
        timestamptz achieved_at
    }
```

### 2.4 Progress, AI, meal plans, billing, reports

```mermaid
erDiagram
    users ||--o{ body_measurements : records
    users ||--o{ progress_photos : uploads
    users ||--o{ ai_conversations : starts
    ai_conversations ||--o{ ai_messages : contains
    users ||--o{ ai_usage_events : consumes
    meal_plans ||--o{ meal_plan_days : spans
    meal_plan_days ||--o{ meal_plan_items : lists
    food_items ||--o{ meal_plan_items : uses
    users ||--o{ user_meal_plans : follows
    meal_plans ||--o{ user_meal_plans : "followed as"
    user_meal_plans ||--o{ user_meal_plan_substitutions : customises
    plans ||--o{ subscriptions : "priced by"
    users ||--o{ subscriptions : holds
    subscriptions ||--o{ payments : "charged by"
    payments ||--o| invoices : "billed in"
    users ||--o{ reports : generates

    body_measurements {
        uuid id PK
        uuid user_id FK
        date measured_on "UK with user_id"
        numeric weight_kg
        numeric body_fat_pct
        numeric waist_cm
        numeric chest_cm
        numeric arm_cm
        numeric thigh_cm
        numeric hip_cm
        numeric neck_cm
        text notes "300 chars max"
    }
    progress_photos {
        uuid id PK
        uuid user_id FK
        date taken_on
        photo_pose pose "front|side|back"
        text storage_key
        text thumbnail_key
        text content_type "always image/jpeg (re-encoded)"
        integer size_bytes
        integer width
        integer height
        timestamptz created_at
    }
    ai_conversations {
        uuid id PK
        uuid user_id FK
        text title
        timestamptz archived_at
    }
    ai_messages {
        uuid id PK
        uuid conversation_id FK
        ai_role role "user|assistant|tool"
        jsonb content "content blocks exactly as exchanged with the model"
        text display_text "what the person sees; null for tool turns"
        text_array tools_used
        text safety_category "set when the safety filter answered"
        text provider
        text model
        timestamptz created_at
    }
    ai_usage_events {
        bigint id PK
        uuid user_id FK
        ai_feature feature "food_scan|coach|insight"
        text provider
        text model
        integer input_tokens
        integer output_tokens
        integer cost_micro_usd
        integer latency_ms
        boolean success
        text error_code
        timestamptz created_at
    }
    meal_plans {
        uuid id PK
        text slug UK
        text name
        text description
        text_array tags "muscle_gain, indian, high_protein…"
        diet_type diet_type
        integer target_calories
        boolean is_premium
        boolean is_published
    }
    meal_plan_days {
        uuid id PK
        uuid meal_plan_id FK
        smallint day_index
    }
    meal_plan_items {
        uuid id PK
        uuid meal_plan_day_id FK
        meal_type meal_type
        uuid food_id FK
        uuid serving_id FK
        numeric quantity
        smallint position
    }
    user_meal_plans {
        uuid id PK
        uuid user_id FK
        uuid meal_plan_id FK
        date started_on
        boolean is_active
    }
    user_meal_plan_substitutions {
        uuid id PK
        uuid user_meal_plan_id FK
        uuid meal_plan_item_id FK
        uuid food_id FK
        uuid serving_id FK
        numeric quantity
    }
    plans {
        uuid id PK
        text code UK "premium_monthly, premium_yearly (free = no subscription)"
        text name
        integer price_minor
        char currency
        billing_interval interval
        text provider_plan_id
        text_array entitlements
        boolean is_active
    }
    subscriptions {
        uuid id PK
        uuid user_id FK
        uuid plan_id FK
        text provider
        text provider_subscription_id UK
        subscription_status status
        timestamptz current_period_start
        timestamptz current_period_end
        boolean cancel_at_period_end
        timestamptz cancelled_at
        timestamptz checkout_verified_at
        timestamptz last_event_at "newest applied provider event"
    }
    payments {
        uuid id PK
        uuid user_id FK
        uuid subscription_id FK
        text provider
        text provider_payment_id UK
        integer amount_minor
        char currency
        payment_status status
        text method
        text failure_reason
        timestamptz paid_at
    }
    payment_events {
        uuid id PK
        text provider
        text provider_event_id UK
        text event_type
        jsonb payload
        timestamptz received_at
        timestamptz processed_at
        text processing_error
    }
    invoices {
        uuid id PK
        uuid user_id FK
        uuid subscription_id FK
        uuid payment_id FK
        text invoice_number UK "FT-YYYYMM-XXXXXXXX"
        integer amount_minor
        integer tax_minor
        char currency
        text description
        text storage_key "receipt PDF"
        text billing_name "snapshot kept after account purge"
        timestamptz issued_at
    }
    announcements {
        uuid id PK
        text title
        text body
        text link_href "app path or https URL"
        text link_label
        date starts_on
        date ends_on
        boolean is_published
        uuid created_by_user_id FK
    }
    reports {
        uuid id PK
        uuid user_id FK
        report_type type "weekly|monthly"
        report_format format "pdf|csv"
        date period_start
        date period_end
        job_status status
        text storage_key
        text error
        timestamptz completed_at
    }
    jobs {
        uuid id PK
        text name
        jsonb payload
        text status "queued|running|done|failed"
        smallint attempts
        smallint max_attempts
        text dedupe_key "unique; cron:task:slot"
        timestamptz run_at
        timestamptz locked_at
        text locked_by
        text last_error
        timestamptz finished_at
    }
```

`subscriptions.user_id`, `payments.user_id` and `invoices.user_id` are nullable with `ON DELETE SET NULL` (since migration 0008), so billing records survive an account purge.

## 3. Enums

| Enum | Values |
|---|---|
| `user_role` | user, admin, super_admin |
| `account_status` | active, suspended, pending_deletion, deleted |
| `token_purpose` | email_verify, password_reset, email_change, account_restore |
| `sex_for_calc` | male, female, unspecified |
| `activity_level` | sedentary, light, moderate, very_active, extra_active |
| `fitness_goal` | weight_loss, maintenance, muscle_gain, general_fitness |
| `diet_preference` | vegetarian, non_vegetarian, vegan, eggetarian, custom |
| `diet_type` | veg, egg, non_veg, vegan |
| `unit_system` | metric, imperial |
| `goal_source` | calculated, manual |
| `meal_type` | breakfast, lunch, dinner, snack, custom |
| `serving_unit` | g, ml, piece, cup, tbsp, tsp, bowl, slice, custom |
| `food_source` | ifct, indb, usda, admin, user, ai |
| `log_source` | manual, scan, saved_meal, repeat, meal_plan, quick_add |
| `scan_status` | pending, processing, completed, failed, confirmed, discarded |
| `equipment` | barbell, dumbbell, machine, cable, bodyweight, kettlebell, band, smith_machine, other |
| `difficulty` | beginner, intermediate, advanced |
| `tracking_type` | weight_reps, reps, duration, distance_duration |
| `set_type` | warmup, working, drop, failure |
| `session_status` | in_progress, completed, discarded |
| `pr_type` | max_weight, max_reps_at_weight, est_1rm, max_set_volume, max_session_volume |
| `photo_pose` | front, side, back |
| `subscription_status` | created, pending, active, halted, cancelled, completed, expired |
| `payment_status` | created, authorized, captured, failed, refunded |
| `billing_interval` | month, year |
| `report_type` | weekly, monthly |
| `report_format` | pdf, csv |
| `job_status` | pending, running, completed, failed |
| `notification_type` | meal_reminder, workout_reminder, weigh_in_reminder, pr, achievement, subscription. (As built: water, streak and system types were dropped because nothing produces them; the app doesn't track water.) |
| `notification_channel` | Not built: channels are two booleans on `notification_preferences` (`in_app`, `email`). Push needs a service worker and is future work. |

## 4. Key constraints

* `users.email` is unique (citext). `users.phone` is unique where not null (partial index).
* `goals`: `UNIQUE (user_id, effective_from)`. The target for date D is the row with the greatest `effective_from ≤ D`.
* `body_measurements`: `UNIQUE (user_id, measured_on)`, so writes are upserts.
* `workout_sessions`: `UNIQUE (user_id, client_id)`. `exercise_sets.id` is client-generated, so upserts are idempotent.
* `payment_events`: `UNIQUE (provider, provider_event_id)` gives webhook idempotency.
* `subscriptions`: partial unique index `(user_id) WHERE status IN ('active','pending')`, so a user has at most one live subscription.
* Nutrient and measurement `CHECK` constraints enforce non-negative values and sane upper bounds: `reps ≤ 1000`, `weight_kg ≤ 1000`, `body_fat_pct BETWEEN 1 AND 75`, `height_cm BETWEEN 50 AND 280`.
* `food_items`: custom user foods (`created_by_user_id` set) are visible only to their creator. That is enforced by repository filters, not by the database.

## 5. Indexes

| Table | Index | Serves |
|---|---|---|
| users | `UNIQUE (email)`, `(created_at)`, `(status)` | login, admin lists |
| user_sessions | `UNIQUE (refresh_token_hash)`, `(user_id)`, `(family_id)` | refresh, revoke |
| auth_tokens | `UNIQUE (token_hash)`, `(user_id, purpose)` | verify/reset |
| goals | `UNIQUE (user_id, effective_from)` (its index serves the current-target lookup) | current target |
| food_items | `GIN (name gin_trgm_ops)`, `GIN (aliases)`, `(category_id)`, `(created_by_user_id)` partial | search/autocomplete |
| food_servings | `(food_id)` | |
| food_logs | `(user_id, log_date)`, `(user_id, food_id, logged_at DESC)` | diary, daily summary, recents/frequent |
| food_scans | `(user_id, created_at DESC)`, `(status)` partial where pending | history, worker |
| food_scan_items | `(scan_id)` | |
| exercises | `GIN (name gin_trgm_ops)`, `(primary_muscle_group_id)`, `(equipment)` | library filters |
| workout_sessions | `(user_id, session_date DESC)`, `UNIQUE (user_id, client_id)` | history, calendar |
| exercise_sets | `(session_id, exercise_order, set_number)`, `(user_id, exercise_id, completed_at DESC)` | session view, exercise history, progression |
| personal_records | `(user_id, exercise_id, record_type, achieved_at DESC)` | current PRs |
| body_measurements | `UNIQUE (user_id, measured_on)` | charts |
| progress_photos | `(user_id, taken_on DESC)` | gallery |
| notifications | `(user_id, created_at DESC)`, partial `(user_id) WHERE read_at IS NULL`, unique `(user_id, dedupe_key)` | bell count; a reminder or event is created once |
| jobs | partial `(run_at) WHERE status = 'queued'`, unique partial `(dedupe_key)`, `(status, finished_at)` | worker claim; one enqueue per schedule slot; cleanup |
| ai_messages | `(conversation_id, created_at)` | |
| ai_usage_events | `(user_id, feature, created_at)` | quotas |
| subscriptions | `(user_id)`, `(status)`, `UNIQUE (provider_subscription_id)` | entitlement check, admin |
| payments | `UNIQUE (provider_payment_id)`, `(user_id, created_at DESC)`, `(subscription_id)` | history |
| payment_events | `UNIQUE (provider, provider_event_id)`, `(received_at)` | |
| audit_logs | `(actor_user_id, created_at DESC)`, `(action, created_at DESC)`, `(target_type, target_id)` | admin audit view |

## 6. Seed data (Phase 3/4)

| Set | Source | Notes |
|---|---|---|
| Food categories | Hand-authored taxonomy | Grains, pulses, dairy, meat, eggs, vegetables, fruits, nuts, South Indian, North Indian, snacks, beverages… |
| Food items | CSVs in `apps/api/seeds/data/` with a `source` and `source_ref` column for **every** row | Only sources whose licence has been verified (see ARCHITECTURE risk R3). Dishes such as idli, dosa, sambar, biryani and chicken 65 need a composite-recipe source (e.g. INDB). Rows without a verifiable source are not seeded. |
| Food servings | Same CSVs | Household measures: "1 medium idli", "1 ladle sambar", "1 cup cooked rice" |
| Muscle groups and exercises | Hand-authored (non-numeric, descriptive content) | ~60 exercises covering every major pattern |
| Workout templates | Hand-authored | Full body 3-day, Upper/Lower 4-day, PPL-UL 5-day, PPL×2 6-day |
| Achievements | Hand-authored | first workout, 10/100 workouts, 50 meals logged, 7/30-day streaks, first PR |
| Plans | `seeds/plans.yaml` | free, premium_monthly, premium_yearly |
| Meal plans | Built from seeded foods only, so totals are computed and never typed in | Phase 7 |

Seeding is idempotent: rows are upserted by natural key (`slug` or `code`).

## 7. Data retention and account deletion

`DELETE /users/me` (password plus typing `DELETE`) sets the account to `pending_deletion`, signs it out everywhere, stops any Premium renewal at the provider, and emails a restore link valid until the purge. Logging in with the right password during the grace period is refused and emails a fresh link. The daily `purge_accounts` job then applies these rules:

| Data | On account deletion |
|---|---|
| Profile, logs, workouts, measurements, AI conversations, notifications, sessions, tokens | Hard-deleted by cascade after a 14-day grace period (`ACCOUNT_DELETION_GRACE_DAYS`). During the grace period the account is `pending_deletion`, cannot log in, and can be restored through the emailed link. |
| Progress photos, scan images, avatar, reports, receipt PDFs (object storage) | Objects are deleted by the purge job after the rows are gone. DB rows cascade. |
| Subscriptions, payments, invoices | Kept for statutory accounting retention (India: 8 years). `user_id` is set to NULL and the name is kept as `invoices.billing_name`. The receipt PDF (which shows the email) is deleted; the invoice row keeps the accounting facts. |
| AI usage events | Kept for cost reporting with `user_id` set to NULL. |
| Audit logs | Kept for 1 year. `actor_user_id` is set to NULL and `metadata.email` is removed from entries by or about the person. An `account.purged` entry records the former user id. |
| `users` row | **Deleted** (as built). The design anonymised the row instead; deleting it lets `ON DELETE CASCADE` remove every user-owned table, so no table can be missed, and it frees the email for a new signup. |

An open subscription is cancelled at the provider before the purge; if the provider can't be reached, that account waits for the next run. A super admin must hand over the role before deleting their own account.
