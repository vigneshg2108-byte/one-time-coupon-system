# Verification Report

Environment: Ubuntu 24.04, Python 3.12.3, MySQL 8.0.46 (installed locally and started in this workspace), SQLAlchemy 2.0.36, FastAPI 0.115.6.

## Result
`pytest` -> **75 passed, 0 failed, 0 skipped** (28 unit tests, 47 MySQL integration tests). Linter (`pyflakes`) clean.
A fresh copy (new venv from `requirements.txt`, config from `.env.example`) also gave 75 passed.

## Assessment requirement -> evidence (all PASSED against real MySQL)

| Requirement | Test(s) | Status |
|---|---|---|
| 1 Valid coupon | `test_validate_coupon.py::test_valid_coupon` | PASSED |
| 2 Invalid / non-existent coupon | `test_validate_coupon.py::test_nonexistent_coupon` | PASSED |
| 3 Inactive coupon | `test_validate_coupon.py::test_inactive_coupon` | PASSED |
| 4 Already-used coupon | `test_validate_coupon.py::test_already_used_coupon` | PASSED |
| 5 Correct 100% discount | `test_validate_coupon.py::test_valid_coupon, ::test_discount_is_100_percent_with_decimals; unit/test_discount_and_schemas.py` | PASSED |
| 6 Successful coupon application | `test_apply_coupon.py::test_successful_application` | PASSED |
| 7 Transaction failure | `test_transaction_failure.py::test_scenario_b_failure_rolls_everything_back` | PASSED |
| 8 Coupon unused after failure (+ retry) | `test_transaction_failure.py::test_coupon_remains_unused_after_failure, ::test_scenario_c_user_can_retry_after_failure` | PASSED |
| 9 Concurrent redemptions, same user + coupon | `test_concurrency.py::test_same_user_concurrent_requests_only_one_succeeds (4 variants), ::test_database_unique_key_alone_resolves_a_race_without_any_service_code` | PASSED |
| 10 Multiple users, same coupon | `test_concurrency.py::test_many_users_same_coupon_all_succeed (+ slow-overlap, mixed-load), test_apply_coupon.py::test_multiple_users_can_each_redeem_the_same_coupon` | PASSED |

## Concurrency evidence
- Same user, 10 simultaneous requests: exactly 1 x 201 and 9 x 409, exactly 1 redemption row and 1 transaction row. Run with the row lock on and off, with and without a 0.3 s in-transaction delay that forces every request to overlap.
- `test_concurrency.py` was executed 20 times in a row (15 + 5): 8/8 passed every time, no flakiness observed.
- Raw-thread test (no service code, barrier-synchronised INSERTs): 1 commit, 9 MySQL error 1062 duplicate-entry.
- **Mutation check:** after replacing `UNIQUE(user_id, coupon_id)` with a plain index in the test DB, the 3 unique-only concurrency tests FAILED, so they do exercise the constraint. (The 2 tests that also use the row lock still passed, which shows the lock alone also serialises same-user requests; the constraint is the backstop. The constraint was then restored.)
- Live server: `python scripts/concurrency_demo.py --requests 10 --reset` -> `1 succeeded, 9 rejected`; `--requests 20` -> `1 succeeded, 19 rejected`; DB held 1 redemption + 1 transaction row.

## Other verified items
- `/docs`, `/redoc`, `/openapi.json`, `/health` returned HTTP 200 on a running server.
- `scripts/init_database.sql` and `seed_data.sql` executed on MySQL; ORM metadata compared against the real schema (all columns match).
- Real curl runs: validate 200/404/400/422, simulated failure 500 then retry 201 then duplicate 409.

## Bug found and fixed during testing
The first integration run failed 2 tests: after a duplicate-key error the session was in a failed state and the error message read an expired ORM attribute (`PendingRollbackError`). Fixed in `redemption_service.py` by reading the values before the INSERT; all tests then passed.

## NOT verified / limitations
- The Postman collection was generated and its JSON is valid, but it was not run in Postman itself (same requests were exercised with curl and pytest).
- Tests drive the app in-process through `httpx.ASGITransport` (real MySQL, real threads); the separate live-server demo used real HTTP via uvicorn. Tests were not run against multiple uvicorn worker processes.
- The 'GitHub push' step needs your own repository and credentials; commands are in README section 20.

## Full list of passing tests

```
test_apply_coupon.py::test_successful_application
test_apply_coupon.py::test_second_apply_is_rejected_and_no_extra_rows
test_apply_coupon.py::test_multiple_users_can_each_redeem_the_same_coupon
test_apply_coupon.py::test_same_user_can_redeem_different_coupons
test_apply_coupon.py::test_rejections_create_no_rows[payload0-404-COUPON_NOT_FOUND]
test_apply_coupon.py::test_rejections_create_no_rows[payload1-400-COUPON_INACTIVE]
test_apply_coupon.py::test_rejections_create_no_rows[payload2-404-USER_NOT_FOUND]
test_apply_coupon.py::test_rejections_create_no_rows[payload3-400-USER_NOT_ELIGIBLE]
test_apply_coupon.py::test_rejections_create_no_rows[payload4-400-USER_NOT_ELIGIBLE]
test_apply_coupon.py::test_rejections_create_no_rows[payload5-422-INVALID_INPUT]
test_apply_coupon.py::test_database_unique_constraint_blocks_duplicates_even_without_app_checks
test_apply_coupon.py::test_money_is_stored_as_exact_decimal
test_concurrency.py::test_same_user_concurrent_requests_only_one_succeeds[lock+unique-fast]
test_concurrency.py::test_same_user_concurrent_requests_only_one_succeeds[lock+unique-slow-overlap]
test_concurrency.py::test_same_user_concurrent_requests_only_one_succeeds[unique-only-fast]
test_concurrency.py::test_same_user_concurrent_requests_only_one_succeeds[unique-only-slow-overlap]
test_concurrency.py::test_many_users_same_coupon_all_succeed
test_concurrency.py::test_many_users_same_coupon_with_slow_overlap
test_concurrency.py::test_mixed_load_one_duplicating_user_and_independent_users
test_concurrency.py::test_database_unique_key_alone_resolves_a_race_without_any_service_code
test_transaction_failure.py::test_scenario_a_success_records_both_rows
test_transaction_failure.py::test_scenario_b_failure_rolls_everything_back
test_transaction_failure.py::test_coupon_remains_unused_after_failure
test_transaction_failure.py::test_scenario_c_user_can_retry_after_failure
test_transaction_failure.py::test_failure_for_one_user_does_not_affect_another
test_transaction_failure.py::test_redemptions_and_transactions_stay_consistent
test_transaction_failure.py::test_failure_header_is_ignored_when_simulation_disabled
test_transaction_failure.py::test_failure_header_is_ignored_in_production
test_validate_coupon.py::test_valid_coupon
test_validate_coupon.py::test_discount_is_100_percent_with_decimals
test_validate_coupon.py::test_coupon_code_is_case_insensitive_and_trimmed
test_validate_coupon.py::test_nonexistent_coupon
test_validate_coupon.py::test_inactive_coupon
test_validate_coupon.py::test_already_used_coupon
test_validate_coupon.py::test_already_used_by_one_user_does_not_affect_another
test_validate_coupon.py::test_unknown_user
test_validate_coupon.py::test_inactive_user_is_not_eligible
test_validate_coupon.py::test_restricted_coupon_allowed_and_blocked_user
test_validate_coupon.py::test_validate_is_read_only
test_validate_coupon.py::test_invalid_input_returns_422[payload0]
test_validate_coupon.py::test_invalid_input_returns_422[payload1]
test_validate_coupon.py::test_invalid_input_returns_422[payload2]
test_validate_coupon.py::test_invalid_input_returns_422[payload3]
test_validate_coupon.py::test_invalid_input_returns_422[payload4]
test_validate_coupon.py::test_invalid_input_returns_422[payload5]
test_validate_coupon.py::test_invalid_input_returns_422[payload6]
test_validate_coupon.py::test_invalid_input_returns_422[payload7]
unit/test_discount_and_schemas.py::test_calculate_discount_uses_exact_decimals[1000-100-1000.00-0.00]
unit/test_discount_and_schemas.py::test_calculate_discount_uses_exact_decimals[0.01-100-0.01-0.00]
unit/test_discount_and_schemas.py::test_calculate_discount_uses_exact_decimals[99.99-100-99.99-0.00]
unit/test_discount_and_schemas.py::test_calculate_discount_uses_exact_decimals[1000-50-500.00-500.00]
unit/test_discount_and_schemas.py::test_calculate_discount_uses_exact_decimals[10.05-33.33-3.35-6.70]
unit/test_discount_and_schemas.py::test_calculate_discount_uses_exact_decimals[999999999.99-100-999999999.99-0.00]
unit/test_discount_and_schemas.py::test_request_is_trimmed_and_code_uppercased
unit/test_discount_and_schemas.py::test_bad_amounts_rejected[0]
unit/test_discount_and_schemas.py::test_bad_amounts_rejected[-1]
unit/test_discount_and_schemas.py::test_bad_amounts_rejected[1.234]
unit/test_discount_and_schemas.py::test_bad_amounts_rejected[abc]
unit/test_discount_and_schemas.py::test_bad_amounts_rejected[None]
unit/test_discount_and_schemas.py::test_bad_amounts_rejected[NaN]
unit/test_discount_and_schemas.py::test_bad_amounts_rejected[Infinity]
unit/test_discount_and_schemas.py::test_response_serialises_money_as_json_numbers
unit/test_services_unit.py::test_validate_success
unit/test_services_unit.py::test_validate_failures[kwargs0-CouponNotFoundError]
unit/test_services_unit.py::test_validate_failures[kwargs1-CouponInactiveError]
unit/test_services_unit.py::test_validate_failures[kwargs2-UserNotFoundError]
unit/test_services_unit.py::test_validate_failures[kwargs3-UserNotEligibleError]
unit/test_services_unit.py::test_validate_failures[kwargs4-UserNotEligibleError]
unit/test_services_unit.py::test_validate_failures[kwargs5-CouponAlreadyRedeemedError]
unit/test_services_unit.py::test_apply_commits_once_on_success
unit/test_services_unit.py::test_apply_rolls_back_and_never_commits_when_processing_fails
unit/test_services_unit.py::test_apply_translates_duplicate_key_to_already_redeemed
unit/test_services_unit.py::test_apply_translates_deadlock_to_conflict
unit/test_services_unit.py::test_apply_other_integrity_errors_become_500
unit/test_services_unit.py::test_apply_validation_failure_commits_nothing
```
