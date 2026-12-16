# QueueLess – Module Walkthroughs & DBMS Viva Q&A

## Module Walkthroughs (End-to-End Data Flow)

### 1. Authentication & Role-Based Access Control (RBAC)
1. **What & Why**: Verifies user identity and restricts admin/staff actions on the backend.
2. **Files**: `templates/login.html`, `templates/register.html` -> `routes/auth.py`, `routes/auth_utils.py` -> `users` table.
3. **Flow**: User submits email/password -> Flask fetches user by `email` (`SELECT ... WHERE email = ?`) -> Werkzeug's `check_password_hash()` verifies PBKDF2 hash -> `session["user_id"]` is set -> `@roles_required("ADMIN")` checks role before executing protected endpoints.

### 2. Token Generation
1. **What & Why**: Issues a unique daily token (e.g., `GC-001`) and computes queue position.
2. **Files**: `templates/tokens.html`, `static/js/tokens.js` -> `routes/tokens.py` -> `tokens`, `services`, `settings`, `notifications`, `queue_history`.
3. **Flow**:
   Customer selects service & clicks **Generate Token**
   -> `tokens.js` sends `POST /api/tokens`
   -> `routes/tokens.py` checks duplicate active token & `max_active_tokens_user`
   -> Inside `BEGIN ... COMMIT`, computes next `daily_seq` and service sequence, runs `INSERT INTO tokens (...) VALUES (...)`
   -> Trigger `trg_tokens_after_insert` automatically inserts `'WAITING'` into `queue_history`
   -> Python inserts a `'TOKEN_GENERATED'` row into `notifications`
   -> Flask returns JSON with `token_number`, `queue_position`, and `estimated_wait_mins`
   -> `tokens.js` displays the confirmation banner and refreshes the table.

### 3. Live Queue & Staff Dispatch
1. **What & Why**: Processes walk-in tokens in strict FIFO order (`ORDER BY created_at ASC, token_id ASC`) without page reloads.
2. **Files**: `templates/live_queue.html`, `static/js/queue.js` -> `routes/queue.py`, `routes/tokens.py` -> `active_queue_view`, `tokens`, `counters`, `queue_history`, `notifications`.
3. **Flow**: `queue.js` polls `GET /api/queue` every 5 seconds. Staff clicks **Call Next Token** -> `POST /api/queue/call-next` verifies counter is idle, selects `LIMIT 1` oldest `WAITING` token, updates `status = 'CALLED'`, which fires `trg_tokens_after_status_update` (logging `queue_history` and setting `called_at`) and notifies the customer.

### 4. Appointments (Logically Separate from Walk-In Tokens)
1. **What & Why**: Reserves future counter/time slots without conflict.
2. **Files**: `templates/appointments.html`, `static/js/appointments.js` -> `routes/appointments.py` -> `appointments`, `counters`, `services`, `notifications`.
3. **Flow**: Selecting counter + date calls `GET /api/appointments/slots` to grey out booked slots. Submitting calls `POST /api/appointments`, which checks availability inside a transaction and is further protected by partial unique index `idx_unique_counter_slot`.

### 5. Reports, Analytics & Customer Feedback
- `routes/reports.py` queries `daily_token_summary`, `service_usage_view`, `counter_performance_view`, and `strftime` aggregations for Chart.js.
- `routes/feedback.py` permits ratings (1–5) only for `COMPLETED` tokens, enforced in both Python and SQLite trigger `trg_feedback_only_completed`.

---

## Top DBMS Viva Questions & Answers

1. **Why did you set `PRAGMA foreign_keys = ON` in `get_db_connection()`?**
   SQLite disables foreign key enforcement by default on new connections. Enabling it on every connection ensures referential integrity (e.g., preventing a token from referencing a nonexistent `customer_id`).
2. **How do you prevent SQL Injection without an ORM?**
   Every SQL query uses parameterized `?` placeholders (e.g., `db.execute("SELECT * FROM users WHERE email = ?", (email,))`), so SQLite treats user input strictly as literal values, never SQL syntax.
3. **How does the database guarantee a counter never serves two tokens at once?**
   Via partial unique index `idx_one_active_token_per_counter ON tokens(counter_id) WHERE counter_id IS NOT NULL AND status IN ('CALLED', 'SERVING')`, backed by application checks in `routes/queue.py`.
4. **What is the difference between a View and a Table in your project?**
   A table (like `tokens`) stores physical rows on disk; a view (like `active_queue_view`) stores only a saved `SELECT` query that dynamically computes results from underlying tables when queried.
5. **Why does QueueLess use Python functions + SQLite transactions instead of stored procedures?**
   SQLite is an embedded database engine and does not support stored procedures. Multi-step atomic operations are implemented as Python transaction blocks (`BEGIN`, `COMMIT`, `ROLLBACK`) paired with SQLite triggers for automatic auditing and constraint enforcement.
