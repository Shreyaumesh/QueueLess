# QueueLess – Testing & Verification Report

## 1. Automated Unit & Integration Tests (`unittest`)
Command executed:
```bash
python3 -m unittest discover -s tests -v
```
Result: **12/12 tests passed (`OK`)**:
- `test_register_and_login_customer`: Verified registration, PBKDF2 password hashing, and login session creation.
- `test_sql_injection_blocked_on_login`: Verified parameterized queries reject `' OR '1'='1` with `401`.
- `test_rbac_blocks_customer_from_admin_and_staff_routes`: Verified `401` when unauthenticated and `403` when Customer accesses Admin/Staff routes.
- `test_staff_blocked_from_admin_users_route`: Verified Staff receives `403` on `/api/users` and `200` on `/api/reports`.
- `test_foreign_key_constraint_enforced`: Verified `PRAGMA foreign_keys = ON` raises `IntegrityError` for invalid `customer_id`.
- `test_trigger_logs_queue_history_and_blocks_reentry`: Verified `trg_tokens_after_insert` logs `'WAITING'` and `trg_tokens_prevent_reenter_active` aborts re-entering active queue from `'COMPLETED'`.
- `test_trigger_blocks_feedback_on_non_completed_token`: Verified `trg_feedback_only_completed` blocks feedback on `'WAITING'` tokens.
- `test_transaction_rollback_on_error`: Verified `transaction()` rolls back partial writes on exception.
- `test_generate_token_and_prevent_duplicate_active`: Verified daily token numbering, queue position calculation, duplicate active token `409` rejection, and customer cancellation.
- `test_call_next_serve_complete_and_busy_counter`: Verified busy counter `409` rejection, FIFO `call-next`, `CALLED -> SERVING -> COMPLETED` transitions, and terminal state enforcement.
- `test_appointment_booking_and_conflict_prevention`: Verified slot booking and `409` conflict prevention on duplicate counter/date/slot.
- `test_reports_endpoint_returns_real_metrics`: Verified `/api/reports` computes metrics directly from SQLite tables and views.

## 2. SQL Query Suite Verification (`database/queries.sql`)
- All 21 executable SQL statements in `database/queries.sql` were executed against `database/queueless.db` via Python `sqlite3` and completed with 0 errors.

## 3. Web Route Rendering Verification
- All 11 sidebar routes (`/dashboard`, `/live-queue`, `/tokens`, `/appointments`, `/counters`, `/services`, `/reports`, `/notifications`, `/feedback`, `/settings`, `/users`) returned HTTP `200`.
