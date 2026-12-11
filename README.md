# One-Time Coupon System

A FastAPI + MySQL backend where a coupon gives a **100% discount** and can be redeemed **only once per user**, even when many requests arrive at the same moment.

---

## 1. Project overview
Two APIs:

| API | Purpose |
|---|---|
| `POST /validate-coupon` | Read-only check: does the coupon exist, is it active, is the user eligible, has the user already used it? Returns the discounted amount. |
| `POST /apply-coupon` | Re-validates, creates a transaction and a redemption record in **one database transaction**, and returns the transaction details. |

## 2. Features
- 100% discount maths with `Decimal` (never `float`)
- Read-only validation (verified by tests that count table rows)
- Atomic apply: transaction + redemption are committed together or not at all
- Database-enforced "once per user" rule (`UNIQUE(user_id, coupon_id)`)
- Safe under concurrency (real MySQL tests, 10 simultaneous requests)
- Different users never block or reject each other
- Failure simulation for rollback tests (disabled in production)
- Swagger (`/docs`) and ReDoc (`/redoc`), Postman collection, concurrency demo script

## 3. Technology stack
Python 3.12, FastAPI, MySQL 8 (InnoDB), SQLAlchemy 2.x, PyMySQL, Pydantic, Pytest, HTTPX, python-dotenv, Uvicorn.
(`cryptography` is also listed in `requirements.txt` only because PyMySQL needs it to log in to MySQL 8 users that use the default `caching_sha2_password` authentication.)

## 4. Folder structure
```
one_time_coupon_system/
├── app/
│   ├── main.py                  # app factory, /health, exception handlers
│   ├── api/
│   │   ├── dependencies.py      # per-request wiring (session -> repos -> services)
│   │   └── routes/coupon_routes.py
│   ├── core/                    # config.py, exceptions.py, logging_config.py
│   ├── database/                # base.py, connection.py (engine + session)
│   ├── models/                  # user, coupon, coupon_allowed_user, transaction, redemption
│   ├── schemas/                 # Pydantic request/response models
│   ├── repositories/            # all SQL lives here
│   ├── services/                # business logic (coupon, transaction, redemption)
│   └── utils/                   # response_handler.py, db_errors.py
├── tests/
│   ├── conftest.py              # test DB setup + fixtures
│   ├── unit/                    # no database needed
│   └── test_validate_coupon.py, test_apply_coupon.py,
│       test_transaction_failure.py, test_concurrency.py   # MySQL integration
├── scripts/                     # init_database.sql, seed_data.sql, concurrency_demo.py
├── postman/one_time_coupon.postman_collection.json
├── .env.example  .gitignore  pytest.ini  requirements.txt  run.py  README.md
```

## 5. Prerequisites
- Python 3.12+
- MySQL 8+ running locally (or reachable over the network)
- Git

## 6–8. Installation, virtual environment, dependencies
```bash
cd one_time_coupon_system
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## 9. MySQL database setup
1. Create the database and tables, then (optionally) load sample data:
   ```bash
   mysql -u root -p < scripts/init_database.sql
   mysql -u root -p coupon_db < scripts/seed_data.sql
   ```
2. Create an application user (change the password!):
   ```sql
   CREATE USER 'coupon_user'@'%' IDENTIFIED BY 'a-strong-password';
   GRANT ALL PRIVILEGES ON coupon_db.*      TO 'coupon_user'@'%';
   GRANT ALL PRIVILEGES ON coupon_test_db.* TO 'coupon_user'@'%';   -- tests use this database
   GRANT CREATE ON *.* TO 'coupon_user'@'%';                        -- lets the tests create coupon_test_db
   ```

Seed data: users `user-123`, `user-456`, `user-789`; coupons `WELCOME100` (active, open to all), `EXPIRED100` (inactive), `VIP100` (active, only `user-123`).

## 10. Environment configuration
```bash
cp .env.example .env     # then edit DB_USER / DB_PASSWORD / DB_NAME
```
`.env` is git-ignored. No password is hard-coded anywhere. Main variables:

| Variable | Meaning |
|---|---|
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` | MySQL connection |
| `TEST_DB_NAME` | Database used **only** by tests (wiped between tests) |
| `ENABLE_USER_ROW_LOCK` | `true` (default) adds a row lock on top of the UNIQUE constraint |
| `ENABLE_FAILURE_SIMULATION` | `true` allows the `X-Simulate-Transaction-Failure` header. Ignored when `ENVIRONMENT=production` |

## 11. Run the project
```bash
python run.py                       # http://localhost:8000
# or: uvicorn app.main:app --port 8000
```

## 12. API documentation
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- Postman: import `postman/one_time_coupon.postman_collection.json`
- Health: `GET /health`

## 13. Request / response examples
Request body (both endpoints):
```json
{"user_id": "user-123", "coupon_code": "WELCOME100", "amount": 1000}
```
`coupon_code` is trimmed and case-insensitive. `amount` must be > 0 with at most 2 decimals.

**Validate → 200**
```json
{"valid": true, "original_amount": 1000, "discount": 1000, "final_amount": 0}
```
**Apply → 201**
```json
{"success": true, "message": "Coupon applied successfully",
 "transaction": {"transaction_id": 2, "user_id": "user-456", "coupon_code": "WELCOME100",
                 "original_amount": 500, "discount": 500, "final_amount": 0, "status": "SUCCESS",
                 "created_at": "2026-12-11T10:30:50", "redeemed_at": "2026-12-11T10:30:50"}}
```
**Errors** (`/validate-coupon` uses `"valid": false`, `/apply-coupon` uses `"success": false`):

| HTTP | `error_code` | When |
|---|---|---|
| 400 | `COUPON_INACTIVE` | coupon exists but is inactive |
| 400 | `USER_NOT_ELIGIBLE` | user inactive, or coupon restricted and user not on its list |
| 404 | `COUPON_NOT_FOUND` / `USER_NOT_FOUND` | unknown coupon / unknown user |
| 409 | `COUPON_ALREADY_REDEEMED` | already used, or lost a concurrent race |
| 409 | `CONCURRENT_REQUEST_CONFLICT` | MySQL aborted the request (deadlock / lock timeout); safe to retry |
| 422 | `INVALID_INPUT` | bad body (response lists the offending fields in `details`) |
| 500 | `TRANSACTION_FAILED` | processing failed; everything was rolled back |

```json
{"success": false, "error_code": "COUPON_ALREADY_REDEEMED",
 "message": "User 'user-456' has already redeemed coupon 'WELCOME100'"}
```
Simulate a failed transaction (needs `ENABLE_FAILURE_SIMULATION=true`):
```bash
curl -X POST localhost:8000/apply-coupon -H 'Content-Type: application/json' \
  -H 'X-Simulate-Transaction-Failure: true' \
  -d '{"user_id":"user-789","coupon_code":"WELCOME100","amount":500}'
```

## 14. Database schema
| Table | Key columns |
|---|---|
| `users` | `id` PK, `user_id` UNIQUE (public id like `user-123`), `username`, `is_active`, `created_at` |
| `coupons` | `id` PK, `coupon_code` UNIQUE, `discount_percentage` DECIMAL(5,2) default 100, `is_active`, `created_at` |
| `coupon_allowed_users` | optional allow-list: `coupon_id`, `user_id`, UNIQUE(`coupon_id`,`user_id`) |
| `transactions` | `id` PK, `user_id` FK, `coupon_id` FK, `original_amount`, `discount_amount`, `final_amount` (all DECIMAL(12,2)), `status`, `created_at` |
| `coupon_redemptions` | `id` PK, `user_id` FK, `coupon_id` FK, `transaction_id` FK UNIQUE, `redeemed_at`, **UNIQUE(`user_id`,`coupon_id`)** |

All tables are InnoDB / utf8mb4. API `user_id` strings map to `users.user_id`; other tables reference the internal `users.id`.
A coupon counts as **used** when a row exists in `coupon_redemptions` for that user and coupon.

**Eligibility assumptions** (the assessment does not define them):
1. The user must exist and be active.
2. If the coupon has rows in `coupon_allowed_users`, only those users may use it; with no rows it is open to every active user.
No other business rules were added.

## 15. How duplicate redemption is prevented
Two layers:
1. **Application check** (`CouponService.validate`) gives friendly, fast errors.
2. **Database constraint** `UNIQUE(user_id, coupon_id)` on `coupon_redemptions` is the *source of truth*. Even if two requests both pass the application check, MySQL lets only one `INSERT` succeed. The other gets error 1062 (duplicate entry), which the service translates into `409 COUPON_ALREADY_REDEEMED`.

## 16. How concurrent requests are handled
1. **One session and one DB transaction per request** (`get_db` dependency, explicit commit/rollback).
2. **Row lock (optimisation):** `apply` starts with `SELECT … FROM users WHERE user_id = ? FOR UPDATE`. Requests from the *same* user queue up on that row; when the winner commits, each waiting request re-checks and fails fast with 409 without creating any rows. Requests from *different* users lock different rows, so they never wait on each other. The coupon row is only read, never locked.
3. **UNIQUE constraint (guarantee):** if the lock is disabled (`ENABLE_USER_ROW_LOCK=false`) or bypassed, the unique key alone still allows exactly one winner. The loser's `IntegrityError` is caught, its transaction is rolled back (so its transaction row disappears too), and it returns 409.
4. **READ COMMITTED isolation** so each statement sees the latest committed data.
5. A deadlock or lock-wait timeout (MySQL errors 1213/1205) is rolled back and returned as `409 CONCURRENT_REQUEST_CONFLICT` (retryable).

> The UNIQUE constraint guarantees correctness; the row lock only makes losers fail faster and cleaner.

## 17. How failed transactions are rolled back
`apply_coupon` runs: validate → INSERT transaction (`PENDING`) → process → mark `SUCCESS` → INSERT redemption → **single `commit()`**. Any exception (processing failure, duplicate key, database error) triggers `session.rollback()`, which removes the transaction row too. Nothing is committed, the coupon stays unused, and the same user can retry. No `FAILED` rows are stored. (MySQL auto-increment ids are not reused after a rollback, so gaps in `transactions.id` are normal.)

`TransactionService` accepts an injectable `PaymentProcessor`. Tests use `FailingPaymentProcessor` (via the `X-Simulate-Transaction-Failure` header, only when `ENABLE_FAILURE_SIMULATION=true` and `ENVIRONMENT != production`).

## 18. Running the tests
```bash
pytest -m unit              # no database needed
pytest -m integration       # needs MySQL; uses TEST_DB_NAME (auto-created, wiped between tests)
pytest                      # everything
pytest tests/test_concurrency.py -v
```
If MySQL is not reachable, the integration tests are **skipped** (not passed) and pytest says why.
Live concurrency demo against a running server:
```bash
python scripts/concurrency_demo.py --requests 10 --user-id user-123 --coupon WELCOME100 --reset
```
Expected: `1 succeeded, 9 rejected`, and the database holds exactly 1 redemption row.

Test map: valid / invalid / inactive / already-used coupon, discount maths, successful apply → `test_validate_coupon.py`, `test_apply_coupon.py`; transaction failure, unused-after-failure, retry → `test_transaction_failure.py`; same-user concurrency and many-users-same-coupon → `test_concurrency.py`.
(`fastapi.testclient.TestClient` is a thin wrapper over HTTPX; the concurrency tests use `httpx.AsyncClient` directly.)

## 19. Design decisions, assumptions and trade-offs
- **Layering:** routes → services → repositories → models. Validation logic exists once (`CouponService.validate`) and is reused by both endpoints.
- **Redemption row = "used" flag** instead of a counter on `coupons`: it needs no update of a shared hot row, so different users never contend.
- **Lock + constraint:** the lock avoids wasted work; the constraint is what is actually trusted. Tests run both modes.
- **No FAILED rows:** simpler and consistent (every redemption has exactly one SUCCESS transaction). The trade-off is no audit trail of failed attempts; that is logged instead.
- **Money:** `Decimal` in Python, `DECIMAL(12,2)` in MySQL; only the final JSON rendering becomes a number.
- **Coupon row is not locked** during apply: a coupon deactivated in the middle of a request may still be redeemed by that in-flight request. Acceptable here; lock the coupon row `FOR SHARE` if strict behaviour is needed.
- **Sync SQLAlchemy** in FastAPI `def` routes (run in a thread pool, one connection per request) keeps transaction handling simple and explicit.
- **Pool size** (default 20+20) bounds how many requests can hit MySQL at once.

## 20. GitHub submission
```bash
git init
git add .
git status                   # confirm .env and .venv are NOT listed
git commit -m "One-time coupon system"
git branch -M main
git remote add origin https://github.com/<your-username>/one_time_coupon_system.git
git push -u origin main
```
Then reply to the interviewer with the repository link.
