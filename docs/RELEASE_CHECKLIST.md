# FitTrack AI — Release checklist (v0.1, Phase 9)

Each acceptance criterion from the brief (§94), with the evidence that it works. "API" tests are in `apps/api/tests/`, "E2E" tests in `apps/web/e2e/` (Playwright against a production build, with an axe accessibility check on each flow). Results are from the Phase 9 run on 2026-09-29.

**Totals:** 269 API tests, 34 unit tests (Vitest) and 33 E2E tests pass. Ruff, mypy (144 files), ESLint, Prettier and TypeScript are clean. `alembic check` reports no drift. The production build succeeds.

## Accounts

| Criterion | Evidence |
|---|---|
| Register | API `test_auth.py::test_register_creates_unverified_user_and_sends_verification`, `…_rejects_weak_and_common_passwords`, `…_requires_consent`; E2E `journey.spec.ts` "register, onboard, verify email, log out and back in" |
| Verify email | API `test_verify_email_is_single_use`, `test_resend_verification_invalidates_previous_link`; E2E `journey.spec.ts` (link read from Mailpit) |
| Log in | API `test_login_sets_httponly_cookies_and_returns_user`, `test_login_is_rate_limited`, `test_refresh_reuse_after_grace_revokes_session`; E2E `auth.spec.ts` (redirects, silent refresh) |
| Reset password | API `test_password_reset_flow`, `test_new_reset_request_invalidates_older_link`; E2E `auth.spec.ts` "forgot and reset password", "…same answer for unknown emails" |

## Profile and targets

| Criterion | Evidence |
|---|---|
| Create a profile | API `test_users.py::test_onboarding_profile_metrics_goal`, `test_profile_validation`; E2E `journey.spec.ts` (onboarding) |
| BMI, BMR and TDEE | API `test_calculations.py::test_bmi`, `test_tdee_activity_factors` and the rest of that file (formulas checked against worked examples) |
| Calorie targets | API `test_weight_loss_targets`, `test_macro_calories_add_up_to_target`, `test_manual_target_warnings` |

## Nutrition

| Criterion | Evidence |
|---|---|
| Search foods | API `test_nutrition.py::test_search_matches_names_aliases_and_typos` (Indian names and spellings), `…_filters_by_diet_and_category` |
| Log meals | API `test_log_food_by_serving_and_grams`, `test_saved_meal_from_diary_and_log_it`; E2E `nutrition.spec.ts` "search, log, edit and total a South Indian breakfast" |
| Daily calories and macros | API `test_diary_groups_meals_and_totals_against_targets`; E2E `nutrition.spec.ts` |

## AI food scan

| Criterion | Evidence |
|---|---|
| Scan food | API `test_food_scan.py::test_scan_review_and_confirm_to_diary`, `test_scan_needs_verified_email_and_a_real_image`, `test_failed_scans_explain_themselves` |
| Edit AI results | E2E `ai.spec.ts` "scan a meal, fix what the scan got wrong, save it to the diary" |
| Save AI results | Same tests: nothing reaches the diary until confirmed; nutrition always comes from the food database |

⚠️ Verified with the **mock** vision provider (labelled "demo" in the UI). The Anthropic adapter is contract-tested against recorded API-shaped responses, but no live call has been made: that needs `ANTHROPIC_API_KEY`.

## Workouts

| Criterion | Evidence |
|---|---|
| Create a workout plan | E2E `workouts.spec.ts` "choose a template plan and see it in today's workout"; API `test_workouts.py` plan tests |
| Perform a workout; record sets, reps, weight | API `test_full_session_volume_records_and_achievements`, `test_sets_are_idempotent_and_validated`; E2E "log a leg day…", "a set logged without connection saves when the connection returns" |
| History saved | API `test_sessions_and_custom_exercises_are_private`, `test_deleting_a_session_removes_its_records` |
| Comparison with previous workouts | API `test_full_session_volume_records_and_achievements` (the `previous` block shows last session's sets) |
| Training volume | API `test_training_math.py::test_leg_press_volume_from_the_brief`, `test_warmups_do_not_count_toward_volume` |
| Personal records | API `test_new_records_only_when_beaten`; E2E "…then beat a record next time" |

## Progress and coach

| Criterion | Evidence |
|---|---|
| Progress charts | API `test_progress.py::test_weight_trend_and_summary`, `test_workout_analytics`, `test_nutrition.py::test_analytics`; E2E `progress.spec.ts` "log weigh-ins and measurements, see the trend", `nutrition.spec.ts` "…see trends" |
| Body measurements | API `test_measurements_upsert_by_date_and_sync_profile_weight`, `test_measurement_validation`; E2E `progress.spec.ts` |
| AI Coach | API `test_coach.py` (answers from the person's own data, other users' data unreachable, crisis messages skip the model, provider failures); E2E `ai.spec.ts` "FitCoach answers from the person's own data and handles a crisis message safely" |

⚠️ Coach verified with the mock LLM provider, as above.

## Premium, payments, admin

| Criterion | Evidence |
|---|---|
| Premium enforced on the server | API `test_billing.py::test_free_accounts_are_refused_premium_features` (every Premium route returns 403 without a subscription), `test_mock_purchase_grants_premium_only_after_the_webhook` |
| Payment webhooks verified | API `test_webhooks_are_verified_idempotent_and_ordered`, `test_empty_or_garbage_signatures_fail`, `test_razorpay_requests_and_signatures`, `test_verify_after_the_webhook_never_undoes_activation`; E2E `premium.spec.ts` |
| Admin protected | API `test_admin.py::test_every_admin_route_requires_the_admin_role` (walks every admin operation: 401 signed out, 403 for members), `test_role_changes_need_a_super_admin_and_their_password`; E2E `admin.spec.ts` |

⚠️ Payments verified against the Razorpay **simulator**, which signs checkout results and webhooks with the same HMAC scheme. A test-mode purchase against Razorpay itself still needs the owner's test keys and plan IDs (DEPLOYMENT.md §2).

## Engineering

| Criterion | Evidence |
|---|---|
| Tests pass | 269 API, 34 unit, 33 E2E, all passing on 2026-09-29 |
| Production build succeeds | `pnpm build` (standalone output) succeeds; CI also builds both Docker images. Docker isn't available on the development machine, so the image builds are verified only by CI. |
| No secrets committed | Pattern scan of the working tree and all git history: no keys. Only `.env.example` and `.env.stack.example` (placeholders) are tracked. CI runs gitleaks. |
| No obvious security vulnerabilities | SECURITY.md §14 review; `pip-audit` and `pnpm audit --prod` report no known vulnerabilities; nonce-based CSP checked by E2E; production refuses unsafe settings (`tests/test_config.py`) |

## Added in Phase 9

| Feature | Evidence |
|---|---|
| Account deletion with a 14-day grace period, restore link, purge | API `test_account_deletion.py` (7 tests); E2E `account-deletion.spec.ts` |
| Notifications: reminders, records, achievements, Premium changes; bell; preferences | API `test_notifications.py` (7 tests), `test_billing.py::test_failed_renewal_halts_premium`; E2E `notifications.spec.ts` |
| Postgres job queue and worker with schedule | API `test_worker.py` (5 tests) |

## Before going live (owner actions)

- [ ] Real plan prices in `seeds/plans.yaml` (placeholders are ₹199/month and ₹1,499/year) and a GST decision (receipts aren't tax invoices)
- [ ] Razorpay test keys and plan IDs → one real test-mode purchase → then live keys
- [ ] `ANTHROPIC_API_KEY` → one real scan and one coach conversation, then set a spend limit
- [ ] Email domain verified with the provider (SPF, DKIM)
- [ ] R2 bucket and scoped token
- [ ] Permission for the INDB dataset before adding it (only USDA-derived foods are seeded)
- [ ] Privacy policy and terms reviewed by a lawyer for the DPDP Act
- [ ] Deploy with `render.yaml`, run the smoke test in DEPLOYMENT.md §5, set up the alerts in §6

## Known gaps

* Changing the account email isn't built (`/auth/change-email`).
* No push notifications; reminders are in-app and email.
* Web front-end errors aren't sent to Sentry (API and worker are).
* `style-src 'unsafe-inline'` in the CSP.
