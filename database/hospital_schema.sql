-- ============================================================================
-- QueueLess Operational Hospital & Clinic Platform Schema (SQLite3)
-- Completely isolated from the Demo Workspace database (queueless.db).
-- Starts with ZERO pre-registered hospitals, doctors, services, or patients.
-- ============================================================================

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS hospitals (
    hospital_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT    NOT NULL,
    org_type         TEXT    NOT NULL CHECK (org_type IN ('Hospital', 'Clinic')),
    email            TEXT    NOT NULL UNIQUE,
    phone            TEXT    NOT NULL,
    city             TEXT    NOT NULL,
    locality         TEXT    NOT NULL,
    address          TEXT    NOT NULL,
    opening_time     TEXT    NOT NULL DEFAULT '09:00',
    closing_time     TEXT    NOT NULL DEFAULT '18:00',
    working_days     TEXT    NOT NULL DEFAULT 'Mon,Tue,Wed,Thu,Fri,Sat',
    is_open_override INTEGER CHECK (is_open_override IN (0, 1)),
    created_at       TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at       TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS hospital_admins (
    admin_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id   INTEGER NOT NULL REFERENCES hospitals(hospital_id) ON DELETE CASCADE,
    full_name     TEXT    NOT NULL,
    email         TEXT    NOT NULL UNIQUE,
    phone         TEXT,
    password_hash TEXT    NOT NULL,
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS patient_accounts (
    patient_account_id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name          TEXT    NOT NULL,
    email              TEXT    NOT NULL UNIQUE,
    password_hash      TEXT    NOT NULL,
    city               TEXT,
    locality           TEXT,
    phone              TEXT,
    is_active          INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at         TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS consultation_services (
    service_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id            INTEGER NOT NULL REFERENCES hospitals(hospital_id) ON DELETE CASCADE,
    service_name           TEXT    NOT NULL,
    description            TEXT,
    expected_duration_mins INTEGER NOT NULL DEFAULT 10 CHECK (expected_duration_mins BETWEEN 2 AND 180),
    working_hours          TEXT    NOT NULL DEFAULT '09:00 - 18:00',
    is_active              INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at             TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (hospital_id, service_name)
);

CREATE TABLE IF NOT EXISTS consultation_rooms (
    room_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id  INTEGER NOT NULL REFERENCES hospitals(hospital_id) ON DELETE CASCADE,
    room_name    TEXT    NOT NULL,
    service_id   INTEGER REFERENCES consultation_services(service_id) ON DELETE SET NULL,
    is_available INTEGER NOT NULL DEFAULT 1 CHECK (is_available IN (0, 1)),
    created_at   TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (hospital_id, room_name)
);

CREATE TABLE IF NOT EXISTS doctors (
    doctor_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id            INTEGER NOT NULL REFERENCES hospitals(hospital_id) ON DELETE CASCADE,
    doctor_name            TEXT    NOT NULL,
    specialization         TEXT    NOT NULL,
    service_id             INTEGER REFERENCES consultation_services(service_id) ON DELETE SET NULL,
    room_id                INTEGER REFERENCES consultation_rooms(room_id) ON DELETE SET NULL,
    working_hours          TEXT    NOT NULL DEFAULT '09:00 - 18:00',
    expected_duration_mins INTEGER NOT NULL DEFAULT 10 CHECK (expected_duration_mins BETWEEN 2 AND 180),
    availability_status    TEXT    NOT NULL DEFAULT 'Available'
                           CHECK (availability_status IN ('Available', 'In Consultation', 'On Break', 'Unavailable')),
    created_at             TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS walkin_patients (
    patient_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id        INTEGER NOT NULL REFERENCES hospitals(hospital_id) ON DELETE CASCADE,
    patient_account_id INTEGER REFERENCES patient_accounts(patient_account_id) ON DELETE SET NULL,
    full_name          TEXT    NOT NULL,
    phone              TEXT,
    notes              TEXT,
    created_at         TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS token_sequences (
    seq_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id    INTEGER NOT NULL REFERENCES hospitals(hospital_id) ON DELETE CASCADE,
    service_id     INTEGER NOT NULL REFERENCES consultation_services(service_id) ON DELETE CASCADE,
    operating_date TEXT    NOT NULL,
    last_seq       INTEGER NOT NULL DEFAULT 0 CHECK (last_seq >= 0),
    UNIQUE (hospital_id, service_id, operating_date)
);

CREATE TABLE IF NOT EXISTS tokens (
    token_id                INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id             INTEGER NOT NULL REFERENCES hospitals(hospital_id) ON DELETE CASCADE,
    service_id              INTEGER NOT NULL REFERENCES consultation_services(service_id) ON DELETE RESTRICT,
    patient_id              INTEGER NOT NULL REFERENCES walkin_patients(patient_id) ON DELETE CASCADE,
    patient_account_id      INTEGER REFERENCES patient_accounts(patient_account_id) ON DELETE SET NULL,
    preferred_doctor_id     INTEGER REFERENCES doctors(doctor_id) ON DELETE SET NULL,
    assigned_doctor_id      INTEGER REFERENCES doctors(doctor_id) ON DELETE SET NULL,
    room_id                 INTEGER REFERENCES consultation_rooms(room_id) ON DELETE SET NULL,
    token_number            TEXT    NOT NULL,
    daily_seq               INTEGER NOT NULL CHECK (daily_seq >= 1),
    operating_date          TEXT    NOT NULL,
    tracking_code           TEXT    NOT NULL UNIQUE,
    status                  TEXT    NOT NULL DEFAULT 'Waiting'
                            CHECK (status IN ('Waiting', 'Called', 'In Consultation', 'Completed', 'Missed', 'Cancelled')),
    estimated_wait_mins     REAL    NOT NULL DEFAULT 0,
    notes                   TEXT,
    arrival_time            TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    called_at               TEXT,
    consultation_started_at TEXT,
    completed_at            TEXT,
    UNIQUE (hospital_id, service_id, operating_date, token_number)
);

CREATE TABLE IF NOT EXISTS queue_history (
    history_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    token_id    INTEGER NOT NULL REFERENCES tokens(token_id) ON DELETE CASCADE,
    hospital_id INTEGER NOT NULL REFERENCES hospitals(hospital_id) ON DELETE CASCADE,
    old_status  TEXT,
    new_status  TEXT    NOT NULL,
    changed_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    note        TEXT
);

CREATE TABLE IF NOT EXISTS notifications (
    notification_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id        INTEGER REFERENCES hospitals(hospital_id) ON DELETE CASCADE,
    patient_account_id INTEGER REFERENCES patient_accounts(patient_account_id) ON DELETE CASCADE,
    target_role        TEXT    NOT NULL CHECK (target_role IN ('HOSPITAL_ADMIN', 'PATIENT')),
    title              TEXT    NOT NULL,
    message            TEXT    NOT NULL,
    is_read            INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
    created_at         TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ============================================================================
-- Composite & Lookup Indexes
-- ============================================================================
CREATE INDEX IF NOT EXISTS idx_hospitals_city_locality
    ON hospitals(city, locality, org_type);

CREATE INDEX IF NOT EXISTS idx_services_hosp_active
    ON consultation_services(hospital_id, is_active);

CREATE INDEX IF NOT EXISTS idx_doctors_hosp_svc_avail
    ON doctors(hospital_id, service_id, availability_status);

CREATE INDEX IF NOT EXISTS idx_tokens_hosp_svc_date_status
    ON tokens(hospital_id, service_id, operating_date, status);

CREATE INDEX IF NOT EXISTS idx_tokens_hosp_date_status
    ON tokens(hospital_id, operating_date, status);

CREATE INDEX IF NOT EXISTS idx_tokens_tracking_code
    ON tokens(tracking_code);

CREATE INDEX IF NOT EXISTS idx_tokens_patient_account
    ON tokens(patient_account_id);

CREATE INDEX IF NOT EXISTS idx_queue_history_token
    ON queue_history(token_id, changed_at);

-- ============================================================================
-- Views
-- ============================================================================
CREATE VIEW IF NOT EXISTS op_active_queue_view AS
SELECT
    t.token_id,
    t.hospital_id,
    t.service_id,
    s.service_name,
    s.expected_duration_mins,
    t.token_number,
    t.daily_seq,
    t.operating_date,
    t.tracking_code,
    t.status,
    t.estimated_wait_mins,
    t.notes,
    t.arrival_time,
    t.called_at,
    t.consultation_started_at,
    wp.patient_id,
    wp.full_name AS patient_name,
    wp.phone AS patient_phone,
    t.preferred_doctor_id,
    pd.doctor_name AS preferred_doctor_name,
    t.assigned_doctor_id,
    ad.doctor_name AS assigned_doctor_name,
    t.room_id,
    r.room_name,
    ROUND((julianday('now', 'localtime') - julianday(t.arrival_time)) * 1440.0, 1) AS waiting_minutes
FROM tokens t
INNER JOIN walkin_patients wp ON t.patient_id = wp.patient_id
INNER JOIN consultation_services s ON t.service_id = s.service_id
LEFT JOIN doctors pd ON t.preferred_doctor_id = pd.doctor_id
LEFT JOIN doctors ad ON t.assigned_doctor_id = ad.doctor_id
LEFT JOIN consultation_rooms r ON t.room_id = r.room_id
WHERE t.status IN ('Waiting', 'Called', 'In Consultation')
ORDER BY t.daily_seq ASC, t.token_id ASC;

CREATE VIEW IF NOT EXISTS op_service_queue_summary_view AS
SELECT
    s.hospital_id,
    s.service_id,
    s.service_name,
    s.expected_duration_mins,
    s.working_hours,
    s.is_active,
    COUNT(CASE WHEN t.operating_date = date('now', 'localtime') AND t.status = 'Waiting' THEN 1 END) AS waiting_count,
    COUNT(CASE WHEN t.operating_date = date('now', 'localtime') AND t.status = 'Called' THEN 1 END) AS called_count,
    COUNT(CASE WHEN t.operating_date = date('now', 'localtime') AND t.status = 'In Consultation' THEN 1 END) AS in_consultation_count,
    COUNT(CASE WHEN t.operating_date = date('now', 'localtime') AND t.status = 'Completed' THEN 1 END) AS completed_today_count,
    ROUND(AVG(
        CASE
            WHEN t.status = 'Completed' AND t.consultation_started_at IS NOT NULL
            THEN (julianday(t.consultation_started_at) - julianday(t.arrival_time)) * 1440.0
            ELSE NULL
        END
    ), 1) AS avg_actual_wait_mins,
    ROUND(AVG(
        CASE
            WHEN t.status = 'Completed' AND t.consultation_started_at IS NOT NULL AND t.completed_at IS NOT NULL
            THEN (julianday(t.completed_at) - julianday(t.consultation_started_at)) * 1440.0
            ELSE NULL
        END
    ), 1) AS avg_actual_consult_mins
FROM consultation_services s
LEFT JOIN tokens t ON s.service_id = t.service_id
GROUP BY s.hospital_id, s.service_id, s.service_name, s.expected_duration_mins, s.working_hours, s.is_active;

-- ============================================================================
-- Triggers (Audit Logging & Referential Business Rules)
-- ============================================================================
CREATE TRIGGER IF NOT EXISTS trg_op_token_insert_audit
AFTER INSERT ON tokens
BEGIN
    INSERT INTO queue_history (token_id, hospital_id, old_status, new_status, note)
    VALUES (NEW.token_id, NEW.hospital_id, NULL, NEW.status, 'Token generated');
END;

CREATE TRIGGER IF NOT EXISTS trg_op_token_status_audit
AFTER UPDATE OF status ON tokens
WHEN OLD.status != NEW.status
BEGIN
    INSERT INTO queue_history (token_id, hospital_id, old_status, new_status, note)
    VALUES (NEW.token_id, NEW.hospital_id, OLD.status, NEW.status, 'Status updated');
END;

CREATE TRIGGER IF NOT EXISTS trg_op_prevent_doctor_double_consult_upd
BEFORE UPDATE OF status, assigned_doctor_id ON tokens
WHEN NEW.status = 'In Consultation' AND NEW.assigned_doctor_id IS NOT NULL
BEGIN
    SELECT CASE
        WHEN EXISTS (
            SELECT 1 FROM tokens
            WHERE assigned_doctor_id = NEW.assigned_doctor_id
              AND status = 'In Consultation'
              AND token_id != NEW.token_id
        )
        THEN RAISE(ABORT, 'Doctor is already in an active consultation.')
    END;
END;

CREATE TRIGGER IF NOT EXISTS trg_op_prevent_doctor_double_consult_ins
BEFORE INSERT ON tokens
WHEN NEW.status = 'In Consultation' AND NEW.assigned_doctor_id IS NOT NULL
BEGIN
    SELECT CASE
        WHEN EXISTS (
            SELECT 1 FROM tokens
            WHERE assigned_doctor_id = NEW.assigned_doctor_id
              AND status = 'In Consultation'
        )
        THEN RAISE(ABORT, 'Doctor is already in an active consultation.')
    END;
END;
