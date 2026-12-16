-- ============================================================================
-- QueueLess – Smart Token & Service Queue Management System
-- Relational Database Schema (SQLite 3, 3NF Normalized)
-- ============================================================================

PRAGMA foreign_keys = ON;

-- Drop views if recreating
DROP VIEW IF EXISTS active_queue_view;
DROP VIEW IF EXISTS daily_token_summary;
DROP VIEW IF EXISTS counter_performance_view;
DROP VIEW IF EXISTS service_usage_view;

-- Drop tables in reverse dependency order
DROP TABLE IF EXISTS queue_history;
DROP TABLE IF EXISTS feedback;
DROP TABLE IF EXISTS notifications;
DROP TABLE IF EXISTS appointments;
DROP TABLE IF EXISTS tokens;
DROP TABLE IF EXISTS staff_assignments;
DROP TABLE IF EXISTS counters;
DROP TABLE IF EXISTS services;
DROP TABLE IF EXISTS settings;
DROP TABLE IF EXISTS users;

-- ============================================================================
-- 1. USERS TABLE
-- Stores Administrators, Staff members, and Customers.
-- ============================================================================
CREATE TABLE users (
    user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name     TEXT    NOT NULL CHECK (length(trim(full_name)) >= 2),
    email         TEXT    NOT NULL UNIQUE,
    phone         TEXT,
    password_hash TEXT    NOT NULL,
    role          TEXT    NOT NULL DEFAULT 'CUSTOMER'
                  CHECK (role IN ('ADMIN', 'STAFF', 'CUSTOMER')),
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ============================================================================
-- 2. SERVICES TABLE
-- Stores service categories offered by the service centre.
-- ============================================================================
CREATE TABLE services (
    service_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    service_name            TEXT    NOT NULL UNIQUE,
    service_code            TEXT    NOT NULL UNIQUE CHECK (length(trim(service_code)) BETWEEN 2 AND 5),
    description             TEXT,
    estimated_duration_mins INTEGER NOT NULL DEFAULT 10 CHECK (estimated_duration_mins > 0),
    is_active               INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at              TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ============================================================================
-- 3. COUNTERS TABLE
-- Physical or virtual service counters in the single-location service centre.
-- ============================================================================
CREATE TABLE counters (
    counter_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    counter_name   TEXT    NOT NULL UNIQUE,
    location_label TEXT    DEFAULT 'Main Hall',
    service_id     INTEGER REFERENCES services(service_id) ON DELETE SET NULL,
    is_active      INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at     TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ============================================================================
-- 4. STAFF_ASSIGNMENTS TABLE
-- Maps staff users to counters. Supports historical assignments while
-- enforcing at most one active counter per staff & one active staff per counter.
-- ============================================================================
CREATE TABLE staff_assignments (
    assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    staff_id      INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    counter_id    INTEGER NOT NULL REFERENCES counters(counter_id) ON DELETE CASCADE,
    assigned_date TEXT    NOT NULL DEFAULT (date('now', 'localtime')),
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ============================================================================
-- 5. TOKENS TABLE
-- Core transactional table for walk-in service queue tokens.
-- ============================================================================
CREATE TABLE tokens (
    token_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    token_number       TEXT    NOT NULL,
    token_date         TEXT    NOT NULL DEFAULT (date('now', 'localtime')),
    daily_seq          INTEGER NOT NULL CHECK (daily_seq > 0),
    customer_id        INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    service_id         INTEGER NOT NULL REFERENCES services(service_id) ON DELETE RESTRICT,
    counter_id         INTEGER REFERENCES counters(counter_id) ON DELETE SET NULL,
    served_by_staff_id INTEGER REFERENCES users(user_id) ON DELETE SET NULL,
    status             TEXT    NOT NULL DEFAULT 'WAITING'
                       CHECK (status IN ('WAITING', 'CALLED', 'SERVING', 'COMPLETED', 'SKIPPED', 'CANCELLED', 'NO_SHOW')),
    priority_level     INTEGER NOT NULL DEFAULT 0 CHECK (priority_level IN (0, 1, 2)),
    estimated_wait_mins REAL   DEFAULT 0,
    notes              TEXT,
    created_at         TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    called_at          TEXT,
    serving_started_at TEXT,
    completed_at       TEXT,
    updated_at         TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (token_date, token_number)
);

-- ============================================================================
-- 6. APPOINTMENTS TABLE
-- Pre-booked scheduled visits, logically separate from walk-in tokens.
-- ============================================================================
CREATE TABLE appointments (
    appointment_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id      INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    service_id       INTEGER NOT NULL REFERENCES services(service_id) ON DELETE RESTRICT,
    counter_id       INTEGER NOT NULL REFERENCES counters(counter_id) ON DELETE RESTRICT,
    appointment_date TEXT    NOT NULL,
    time_slot        TEXT    NOT NULL,
    status           TEXT    NOT NULL DEFAULT 'PENDING'
                     CHECK (status IN ('PENDING', 'CONFIRMED', 'COMPLETED', 'CANCELLED')),
    notes            TEXT,
    created_at       TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at       TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ============================================================================
-- 7. NOTIFICATIONS TABLE
-- Database-backed in-app notifications for customers and staff.
-- ============================================================================
CREATE TABLE notifications (
    notification_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id                INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    title                  TEXT    NOT NULL,
    message                TEXT    NOT NULL,
    notif_type             TEXT    NOT NULL DEFAULT 'SYSTEM'
                           CHECK (notif_type IN ('TOKEN_GENERATED', 'TOKEN_CALLED', 'SERVICE_COMPLETED', 'APPOINTMENT_CONFIRMED', 'APPOINTMENT_CANCELLED', 'SYSTEM')),
    is_read                INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
    related_token_id       INTEGER REFERENCES tokens(token_id) ON DELETE SET NULL,
    related_appointment_id INTEGER REFERENCES appointments(appointment_id) ON DELETE SET NULL,
    created_at             TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ============================================================================
-- 8. FEEDBACK TABLE
-- Post-service customer ratings and comments (one feedback per completed token).
-- ============================================================================
CREATE TABLE feedback (
    feedback_id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_id    INTEGER NOT NULL UNIQUE REFERENCES tokens(token_id) ON DELETE CASCADE,
    customer_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    service_id  INTEGER NOT NULL REFERENCES services(service_id) ON DELETE RESTRICT,
    rating      INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comments    TEXT,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ============================================================================
-- 9. QUEUE_HISTORY TABLE
-- Audit log of every token status transition, populated automatically by triggers.
-- ============================================================================
CREATE TABLE queue_history (
    history_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    token_id           INTEGER NOT NULL REFERENCES tokens(token_id) ON DELETE CASCADE,
    old_status         TEXT,
    new_status         TEXT    NOT NULL
                       CHECK (new_status IN ('WAITING', 'CALLED', 'SERVING', 'COMPLETED', 'SKIPPED', 'CANCELLED', 'NO_SHOW')),
    changed_by_user_id INTEGER REFERENCES users(user_id) ON DELETE SET NULL,
    counter_id         INTEGER REFERENCES counters(counter_id) ON DELETE SET NULL,
    remarks            TEXT,
    changed_at         TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ============================================================================
-- 10. SETTINGS TABLE
-- Key-value configuration for the service centre and queue behaviour.
-- ============================================================================
CREATE TABLE settings (
    setting_key   TEXT PRIMARY KEY,
    setting_value TEXT NOT NULL,
    description   TEXT,
    updated_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ============================================================================
-- INDEXES (Performance & Integrity Constraints)
-- ============================================================================
CREATE INDEX idx_users_role ON users(role);
CREATE INDEX idx_tokens_status_date ON tokens(token_date, status);
CREATE INDEX idx_tokens_customer ON tokens(customer_id);
CREATE INDEX idx_tokens_service ON tokens(service_id);
CREATE INDEX idx_tokens_counter ON tokens(counter_id);
CREATE INDEX idx_tokens_created_at ON tokens(created_at, token_id);
CREATE INDEX idx_appointments_date_status ON appointments(appointment_date, status);
CREATE INDEX idx_appointments_customer ON appointments(customer_id);
CREATE INDEX idx_notifications_user_read ON notifications(user_id, is_read);
CREATE INDEX idx_queue_history_token ON queue_history(token_id);

-- Partial unique index: a counter can hold at most ONE active (CALLED or SERVING) token at a time
CREATE UNIQUE INDEX idx_one_active_token_per_counter
    ON tokens(counter_id)
    WHERE counter_id IS NOT NULL AND status IN ('CALLED', 'SERVING');

-- Partial unique index: each staff member has at most one active counter assignment
CREATE UNIQUE INDEX idx_unique_active_staff
    ON staff_assignments(staff_id)
    WHERE is_active = 1;

-- Partial unique index: each counter has at most one active staff assignment
CREATE UNIQUE INDEX idx_unique_active_counter_staff
    ON staff_assignments(counter_id)
    WHERE is_active = 1;

-- Partial unique index: prevent double-booking the same counter, date, and time slot
CREATE UNIQUE INDEX idx_unique_counter_slot
    ON appointments(counter_id, appointment_date, time_slot)
    WHERE status IN ('PENDING', 'CONFIRMED', 'COMPLETED');

-- ============================================================================
-- TRIGGERS
-- ============================================================================

-- 1. Automatically log initial WAITING state in queue_history when a token is created
CREATE TRIGGER trg_tokens_after_insert
AFTER INSERT ON tokens
FOR EACH ROW
BEGIN
    INSERT INTO queue_history (token_id, old_status, new_status, changed_by_user_id, counter_id, remarks, changed_at)
    VALUES (NEW.token_id, NULL, NEW.status, NEW.customer_id, NEW.counter_id, 'Token generated', NEW.created_at);
END;

-- 2. Prevent COMPLETED or CANCELLED tokens from re-entering the active queue
CREATE TRIGGER trg_tokens_prevent_reenter_active
BEFORE UPDATE OF status ON tokens
FOR EACH ROW
WHEN OLD.status IN ('COMPLETED', 'CANCELLED') AND NEW.status IN ('WAITING', 'CALLED', 'SERVING')
BEGIN
    SELECT RAISE(ABORT, 'Completed or cancelled tokens cannot re-enter the active queue');
END;

-- 3. Record every token status transition in queue_history and set status timestamps
CREATE TRIGGER trg_tokens_after_status_update
AFTER UPDATE OF status ON tokens
FOR EACH ROW
WHEN OLD.status != NEW.status
BEGIN
    INSERT INTO queue_history (token_id, old_status, new_status, changed_by_user_id, counter_id, remarks, changed_at)
    VALUES (
        NEW.token_id,
        OLD.status,
        NEW.status,
        COALESCE(NEW.served_by_staff_id, NEW.customer_id),
        NEW.counter_id,
        'Status changed from ' || OLD.status || ' to ' || NEW.status,
        datetime('now', 'localtime')
    );

    UPDATE tokens
    SET
        called_at = CASE
            WHEN NEW.status = 'CALLED' AND called_at IS NULL THEN datetime('now', 'localtime')
            ELSE called_at
        END,
        serving_started_at = CASE
            WHEN NEW.status = 'SERVING' AND serving_started_at IS NULL THEN datetime('now', 'localtime')
            ELSE serving_started_at
        END,
        completed_at = CASE
            WHEN NEW.status IN ('COMPLETED', 'CANCELLED', 'NO_SHOW') AND completed_at IS NULL THEN datetime('now', 'localtime')
            ELSE completed_at
        END,
        updated_at = datetime('now', 'localtime')
    WHERE token_id = NEW.token_id;
END;

-- 4. Update updated_at timestamp on general token edits
CREATE TRIGGER trg_tokens_update_timestamp
AFTER UPDATE ON tokens
FOR EACH ROW
WHEN NEW.updated_at = OLD.updated_at
BEGIN
    UPDATE tokens
    SET updated_at = datetime('now', 'localtime')
    WHERE token_id = NEW.token_id;
END;

-- 5. Enforce that feedback can only be submitted for COMPLETED tokens
CREATE TRIGGER trg_feedback_only_completed
BEFORE INSERT ON feedback
FOR EACH ROW
WHEN (SELECT status FROM tokens WHERE token_id = NEW.token_id) != 'COMPLETED'
BEGIN
    SELECT RAISE(ABORT, 'Feedback can only be submitted for COMPLETED tokens');
END;

-- ============================================================================
-- VIEWS
-- ============================================================================

-- 1. active_queue_view: Current active queue (WAITING, CALLED, SERVING) with joined details
CREATE VIEW active_queue_view AS
SELECT
    t.token_id,
    t.token_number,
    t.token_date,
    t.daily_seq,
    t.status,
    t.priority_level,
    t.estimated_wait_mins,
    t.customer_id,
    u.full_name AS customer_name,
    u.phone AS customer_phone,
    t.service_id,
    s.service_name,
    s.service_code,
    s.estimated_duration_mins,
    t.counter_id,
    c.counter_name,
    t.served_by_staff_id,
    st.full_name AS staff_name,
    t.created_at,
    t.called_at,
    t.serving_started_at,
    ROUND((julianday('now', 'localtime') - julianday(t.created_at)) * 1440.0, 1) AS waiting_minutes
FROM tokens t
INNER JOIN users u ON t.customer_id = u.user_id
INNER JOIN services s ON t.service_id = s.service_id
LEFT JOIN counters c ON t.counter_id = c.counter_id
LEFT JOIN users st ON t.served_by_staff_id = st.user_id
WHERE t.status IN ('WAITING', 'CALLED', 'SERVING')
ORDER BY t.priority_level DESC, t.created_at ASC, t.token_id ASC;

-- 2. daily_token_summary: Aggregated token counts and wait times per day
CREATE VIEW daily_token_summary AS
SELECT
    token_date,
    COUNT(*) AS total_tokens,
    SUM(CASE WHEN status = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_tokens,
    SUM(CASE WHEN status = 'WAITING' THEN 1 ELSE 0 END) AS waiting_tokens,
    SUM(CASE WHEN status IN ('CALLED', 'SERVING') THEN 1 ELSE 0 END) AS active_tokens,
    SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_tokens,
    SUM(CASE WHEN status = 'NO_SHOW' THEN 1 ELSE 0 END) AS no_show_tokens,
    SUM(CASE WHEN status = 'SKIPPED' THEN 1 ELSE 0 END) AS skipped_tokens,
    ROUND(AVG(
        CASE
            WHEN serving_started_at IS NOT NULL
            THEN (julianday(serving_started_at) - julianday(created_at)) * 1440.0
            WHEN called_at IS NOT NULL
            THEN (julianday(called_at) - julianday(created_at)) * 1440.0
            ELSE NULL
        END
    ), 1) AS avg_wait_minutes
FROM tokens
GROUP BY token_date
ORDER BY token_date DESC;

-- 3. counter_performance_view: Counter utilization, assigned staff, and completed counts
CREATE VIEW counter_performance_view AS
SELECT
    c.counter_id,
    c.counter_name,
    c.location_label,
    c.is_active,
    s.service_name AS primary_service,
    u.user_id AS assigned_staff_id,
    u.full_name AS assigned_staff_name,
    COUNT(t.token_id) AS total_tokens_handled,
    SUM(CASE WHEN t.status = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_tokens,
    SUM(CASE WHEN t.status IN ('CALLED', 'SERVING') THEN 1 ELSE 0 END) AS active_tokens,
    ROUND(AVG(
        CASE
            WHEN t.status = 'COMPLETED' AND t.serving_started_at IS NOT NULL AND t.completed_at IS NOT NULL
            THEN (julianday(t.completed_at) - julianday(t.serving_started_at)) * 1440.0
            ELSE NULL
        END
    ), 1) AS avg_service_minutes
FROM counters c
LEFT JOIN services s ON c.service_id = s.service_id
LEFT JOIN staff_assignments sa ON c.counter_id = sa.counter_id AND sa.is_active = 1
LEFT JOIN users u ON sa.staff_id = u.user_id
LEFT JOIN tokens t ON c.counter_id = t.counter_id
GROUP BY c.counter_id, c.counter_name, c.location_label, c.is_active, s.service_name, u.user_id, u.full_name;

-- 4. service_usage_view: Service demand, average wait, and satisfaction rating
CREATE VIEW service_usage_view AS
SELECT
    s.service_id,
    s.service_name,
    s.service_code,
    s.estimated_duration_mins,
    s.is_active,
    COUNT(DISTINCT t.token_id) AS total_tokens,
    COUNT(DISTINCT CASE WHEN t.status = 'WAITING' THEN t.token_id END) AS waiting_count,
    COUNT(DISTINCT CASE WHEN t.status = 'COMPLETED' THEN t.token_id END) AS completed_count,
    ROUND(AVG(
        CASE
            WHEN t.serving_started_at IS NOT NULL
            THEN (julianday(t.serving_started_at) - julianday(t.created_at)) * 1440.0
            ELSE NULL
        END
    ), 1) AS avg_wait_minutes,
    ROUND(AVG(f.rating), 2) AS avg_rating,
    COUNT(DISTINCT f.feedback_id) AS feedback_count
FROM services s
LEFT JOIN tokens t ON s.service_id = t.service_id
LEFT JOIN feedback f ON s.service_id = f.service_id
GROUP BY s.service_id, s.service_name, s.service_code, s.estimated_duration_mins, s.is_active;


-- ============================================================================
-- 11. SIMULATION RUNS & RESULTS (Reduce Waiting Time Simulator)
-- ============================================================================
CREATE TABLE IF NOT EXISTS simulation_runs (
    run_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_by_user_id      INTEGER REFERENCES users(user_id) ON DELETE SET NULL,
    num_patients        INTEGER NOT NULL,
    num_counters        INTEGER NOT NULL,
    avg_service_mins    REAL    NOT NULL,
    arrival_rate_per_hr REAL    NOT NULL,
    priority_pct        REAL    NOT NULL DEFAULT 20,
    sim_duration_mins   INTEGER NOT NULL,
    random_seed         INTEGER NOT NULL,
    created_at          TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS simulation_results (
    result_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id                 INTEGER NOT NULL REFERENCES simulation_runs(run_id) ON DELETE CASCADE,
    strategy               TEXT    NOT NULL CHECK (strategy IN ('BASELINE_FIFO', 'OPTIMIZED_LEAST_WORKLOAD')),
    avg_wait_mins          REAL    NOT NULL,
    median_wait_mins       REAL    NOT NULL,
    p95_wait_mins          REAL    NOT NULL,
    max_wait_mins          REAL    NOT NULL,
    avg_queue_length       REAL    NOT NULL,
    tokens_completed       INTEGER NOT NULL,
    tokens_remaining       INTEGER NOT NULL,
    counter_utilization_pct REAL   NOT NULL,
    details_json           TEXT
);
