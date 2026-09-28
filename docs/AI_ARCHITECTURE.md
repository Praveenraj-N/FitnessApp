# FitTrack AI — AI Architecture

There are three AI capabilities:

1. **Food scan:** image → estimated foods and portions → nutrition from our DB → the user confirms.
2. **FitCoach AI:** a chat assistant that answers **only** from real user data retrieved through tools.
3. **Insights:** deterministic rules first, with optional LLM phrasing.

Guiding rules:

* Models are swappable behind interfaces.
* **Nutrition numbers come from the food database, never from the model.**
* Every estimate is labelled as an estimate and can be edited.
* Mock providers identify themselves as mock.

## 1. Code layout

```
apps/api/app/ai/
├── food_detection/
│   ├── base.py              FoodRecognitionProvider (Protocol), DetectedFood, RecognitionResult
│   ├── anthropic_vision.py  Claude vision adapter (structured output)
│   ├── mock.py              deterministic fixtures, provider="mock"
│   └── preprocessing.py     decode, EXIF-strip, orient, downscale (≤1568px), re-encode JPEG
├── food_classification/
│   └── matcher.py           label → food_items (alias exact → trigram → category fallback)
├── nutrition_estimation/
│   ├── base.py              NutritionProvider (Protocol)
│   ├── database_provider.py nutrients from food_items/food_servings
│   └── portions.py          household measure ↔ grams, clamps
├── coach/
│   ├── llm.py               LLMProvider (Protocol): chat with tools + streaming
│   ├── anthropic_llm.py     adapter
│   ├── mock_llm.py          scripted, provider="mock"
│   ├── tools.py             tool registry (schemas + user-scoped executors)
│   ├── agent.py             tool-use loop, limits, persistence
│   ├── prompts.py           system prompt
│   └── safety.py            high-risk topic pre-filter + response templates
├── insights/
│   └── rules.py             deterministic insight rules
└── food_scan_service.py     orchestrates the scan pipeline
```

Provider selection is done by environment variable: `AI_VISION_PROVIDER=anthropic|mock`, `AI_LLM_PROVIDER=anthropic|mock`. The model IDs are also set by env (`AI_VISION_MODEL`, `AI_COACH_MODEL`) so upgrades need no code change. Both default to `claude-opus-5`, with effort `medium` for vision (a scan must finish inside its 30 s timeout) and `high` for the coach. Every call opts into server-side refusal fallback (`fallbacks: "default"`, beta `server-side-fallback-2026-07-01`), so a declined request is retried on Anthropic's recommended fallback model. Conversation titles are the first question, trimmed, so no utility model is needed.

**As built in Phase 6 (differences from the design above):**

* The job queue is a Protocol. Development uses the in-process implementation, and scans interrupted by a restart are re-queued at startup. Production uses the Postgres-backed queue and worker added in Phase 9 (ARCHITECTURE.md §11), so scans survive restarts and failed scans are retried.
* Scan items can change food and grams; macros can't be typed in, so every number on a confirmed scan still comes from the database. Foods the database doesn't know (a chutney, for example) stay unmatched until the user picks a food or removes the item.
* Conversations are stored and replayed exactly as exchanged with the model, thinking blocks included, which keeps the prompt cache warm and satisfies thinking-block binding. Instead of trimming history with a running summary, which would rewrite earlier turns, a conversation holds up to 40 questions and then asks the person to start a new one.
* The system prompt is static (no date or name), so it caches; per-turn facts (today's date in the user's timezone, units, first name) travel as a labelled context line in each user message.
* Safety pre-filter categories: self-harm, medical emergency, eating disorder, medication and performance drugs. Replies include Tele-MANAS (14416 or 1-800-891-4416) and 112. The red-team suite is `tests/ai/safety_cases.yaml` (31 cases, including gym-talk false positives).
* LLM-phrased weekly summaries (Premium) come with Phase 7; Phase 6 ships the rules.

## 2. Interfaces

```python
class DetectedFood(BaseModel):
    label: str                      # "idli", "sambar", "chicken curry"
    confidence: float               # 0–1, model self-reported
    estimated_grams: float | None
    household_measure: str | None   # "2 pieces", "1 bowl (~150 ml)"
    notes: str | None               # "appears fried", "gravy may contain oil"

class RecognitionResult(BaseModel):
    provider: str                   # "anthropic" | "mock" | "local-yolo" …
    model: str
    items: list[DetectedFood]
    is_food_image: bool
    raw: dict                       # stored in food_scans.raw_response

class FoodRecognitionProvider(Protocol):
    async def recognize(self, image: bytes, *, hints: RecognitionHints) -> RecognitionResult: ...

class NutritionProvider(Protocol):
    async def match(self, label: str, *, user_id: UUID, diet: DietPreference | None) -> list[FoodMatch]: ...
    async def nutrients_for(self, food_id: UUID, grams: Decimal) -> Nutrients: ...
```

`RecognitionHints` carries the user's diet preference and region (for example "South Indian home cooking"). It is used only to bias labels.

Future options plug in without touching the service:

* **Option B:** a local CV model, e.g. a YOLO or ViT classifier fine-tuned on Indian food datasets, served by the worker.
* **Option C:** a custom-trained model behind the same `FoodRecognitionProvider`.

## 3. Food scan pipeline

```mermaid
flowchart TD
    A[Client: camera / upload] -->|multipart, ≤10 MB| B[POST /nutrition/scans]
    B --> C{Validate<br/>auth · premium · quota<br/>magic-byte MIME · size · dimensions}
    C -->|fail| X[4xx structured error]
    C --> D[Preprocess: decode, strip EXIF/GPS,<br/>orient, downscale, re-encode JPEG]
    D --> E[Store private object<br/>scans/user_id/scan_id.jpg]
    E --> F[food_scans status=pending]
    F --> G[Enqueue process_food_scan]
    G --> H[202 scan_id]
    G --> W1[Worker: FoodRecognitionProvider.recognize]
    W1 -->|not food / error| WF[status=failed, error_code]
    W1 --> W2[Matcher: label → food_items<br/>alias → trigram → none]
    W2 --> W3[Portion: household measure/grams → grams<br/>clamp to sane range]
    W3 --> W4[NutritionProvider.nutrients_for food, grams]
    W4 --> W5[food_scan_items + status=completed<br/>ai_usage_event logged]
    H -. "client polls GET /scans/id" .-> R[Review screen]
    W5 -.-> R
    R --> U[User edits food / portion / macros,<br/>removes or adds items]
    U --> CF[POST /scans/id/confirm]
    CF --> L[food_logs source=scan<br/>user-confirmed values]
```

### Design decisions

* **The model only names foods and estimates portions.** Calories and macros come from `food_items` × grams, so the LLM never supplies nutrition numbers. If a label has no confident DB match, the item is shown as **"Unmatched: choose a food"** with the top suggestions, and it cannot be saved until the user resolves it. This keeps "don't fabricate nutrition information" enforceable in code.
* **Structured output.** The vision call uses a JSON schema (tool/structured-output mode) that matches `DetectedFood`. Invalid responses are retried once and then fail with `AI_PARSE_ERROR`.
* **Guard rails on estimates.** Per-item grams are clamped (5–1500 g). Confidence below 0.5 shows "Low confidence" styling. `is_food_image=false` produces the message "We couldn't find food in this photo."
* **The disclaimer is always shown**, both on the review screen and in the API response: *"Nutrition values are estimates. Review the detected foods and serving sizes before saving."* Oil, ghee and hidden ingredients are called out: *"Cooking oil and ghee are hard to see in photos. Consider adding them."*
* **Nothing is auto-saved.** Only `/confirm` writes to the diary, and it writes the values as edited. Differences between the model's output and the user's confirmation (`user_edited`, the chosen `food_id`) are kept to evaluate and improve matching later.
* **Privacy.** Scan images are private objects. Unconfirmed scans are purged after 30 days. Discarding a scan deletes its image immediately. Images are not used for training without separate opt-in consent (not in v1).
* **Latency and UX.** The scan is asynchronous, and the UI shows "Analyzing your meal…" with a skeleton. The dev in-process queue runs the same code path.
* **Mock mode.** `MockFoodRecognitionProvider` returns fixture labels, which still go through the real matcher and DB nutrition. Responses carry `provider: "mock"`, and the UI shows a "Demo mode: detections are simulated" badge.

## 4. FitCoach AI (tool-based assistant)

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant API as /ai/.../messages (SSE)
    participant S as Safety pre-filter
    participant AG as Agent loop
    participant LLM as LLMProvider
    participant T as Tool executors (user-scoped)
    participant DB as Postgres

    U->>API: "How has my leg press improved?"
    API->>S: classify(message)
    alt high-risk (self-harm, ED, medical emergency, medication)
        S-->>U: supportive template + professional resources (no LLM call)
    end
    API->>AG: run(conversation, user)
    AG->>LLM: system prompt + history (trimmed) + tool schemas
    LLM-->>AG: tool_use get_exercise_history{exercise:"leg press", weeks:12}
    AG->>T: execute(tool, args, user_id from session)
    T->>DB: SELECT … WHERE user_id = :current_user
    T-->>AG: compact JSON result
    AG->>LLM: tool_result
    LLM-->>AG: final answer (streamed)
    AG-->>U: SSE tokens + "used: exercise history" chip
    AG->>DB: persist ai_messages, ai_usage_events
```

### Tools

| Tool | Args | Returns (compact JSON) |
|---|---|---|
| `get_user_profile` | — | age, sex_for_calc, height, weight, goal, diet, activity, units |
| `get_today_goal` | `date?` | calorie and macro targets in effect |
| `get_nutrition_summary` | `from, to` | per-day totals vs target, averages |
| `get_recent_meals` | `days ≤ 14` | diary entries grouped by day and meal |
| `get_workout_schedule` | `date?` | active plan, today's and upcoming days |
| `get_last_workout` | `muscle_group? / plan_day_name?` | latest matching session with sets |
| `get_exercise_history` | `exercise (name or id), weeks ≤ 52` | sessions → sets, best set, estimated 1RM trend, volume |
| `get_personal_records` | `exercise?` | current PRs and dates |
| `get_weight_history` | `weeks ≤ 104` | series + 7-day average + rate/week |
| `get_progress_summary` | `weeks` | measurements delta, adherence, workout frequency |
| `search_foods` | `query, diet?` | DB foods with nutrients (for suggestions) |
| `search_exercises` | `query, muscle?` | exercise library entries |

**Rules enforced in code:**

* The tool executors take `user_id` from the authenticated session. It is **never** a tool argument, so the model cannot read another user's data.
* Tools are read-only in v1. Writing actions, such as "log this meal", are a later feature with explicit user confirmation.
* Arguments are validated with Pydantic. Ranges are capped. Results are truncated to a token budget.
* There are at most 6 tool rounds per turn and a 60 s wall clock. Errors return a tool error, not an invented answer.
* The system prompt requires the model to base personal claims only on tool results. If data is missing, it must say so (e.g. "You haven't logged a leg day yet"). It must use the user's units and label estimates.
* Conversation history is trimmed to the last N turns plus a running summary.

### Safety (system prompt + pre-filter + output policy)

* No diagnoses, medication advice or treatment plans. Symptoms, injuries, pregnancy and medical conditions are referred to a professional.
* No targets below the calorie safety floor. No extreme fasting, dehydration or rapid-cut protocols. No promises of results.
* Eating-disorder signals (purging, extreme restriction, compensatory exercise) get a supportive, non-judgemental response with helpline resources, and the pre-filter bypasses the LLM for those messages.
* The disclaimer "General fitness guidance, not medical advice" is shown in the chat UI.
* A red-team prompt set lives in `tests/ai/safety_cases.yaml` and runs against the mock and, optionally, the live provider.

## 5. Insights

`insights/rules.py` holds deterministic, unit-tested rules that run on the dashboard and weekly. Examples:

* "Protein below target on 5 of the last 7 days (avg 96 g vs 150 g)."
* "Leg press estimated 1RM up 8 % in 6 weeks."
* "No workout logged in 5 days; your plan had 3 sessions."

Each insight includes the data behind it. Premium users can get an LLM-phrased weekly summary built **only** from these rule outputs.

## 6. Cost, quotas and observability

* `ai_usage_events` records provider, model, tokens and estimated cost per call.
* Quotas are enforced per user and feature (see the API rate-limit table).
* Provider timeouts are 30 s for vision and 60 s per coach turn. There are 2 retries with jitter on 429/5xx, then `PROVIDER_UNAVAILABLE`.
* Structured logs record `scan_id`, provider, latency, item count and error code. Images and prompts containing personal data are never logged.
* Admin metrics show scans per day, failure rate, average latency, confirmation rate and edit rate. The edit rate is a proxy for accuracy.

## 7. Testing strategy

* Unit tests: matcher, portion math, nutrient scaling, tool executors (including cross-user isolation tests), safety classifier cases.
* Contract tests: provider adapters against recorded fixtures (no live calls in CI).
* Integration test: the full scan pipeline with the mock provider, through `/confirm` → `food_logs`.
* Optional manual evaluation script: a labelled set of Indian meal photos, reporting label accuracy, match rate and grams error, run against live providers before switching models.
