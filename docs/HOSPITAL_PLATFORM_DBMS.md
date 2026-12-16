# QueueLess — Operational Hospital & Clinic Platform DBMS Architecture

## 1. Dual-Database Isolation
QueueLess maintains two completely separate SQLite3 databases:
- `database/queueless.db` — **Demo Workspace** (pre-seeded sample data, preserved intact).
- `database/queueless_operational.db` — **Real-World Hospital & Clinic Platform** (initialized with schema only; zero pre-registered hospitals, doctors, services, or patients).

Every connection enables:
```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA busy_timeout = 15000;
```

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    HOSPITALS ||--o{ HOSPITAL_ADMINS : manages
    HOSPITALS ||--o{ CONSULTATION_SERVICES : offers
    HOSPITALS ||--o{ CONSULTATION_ROOMS : has
    HOSPITALS ||--o{ DOCTORS : employs
    HOSPITALS ||--o{ WALKIN_PATIENTS : registers
    HOSPITALS ||--o{ TOKENS : issues
    CONSULTATION_SERVICES ||--o{ DOCTORS : assigns
    CONSULTATION_SERVICES ||--o{ CONSULTATION_ROOMS : maps
    CONSULTATION_SERVICES ||--o{ TOKEN_SEQUENCES : sequences
    CONSULTATION_SERVICES ||--o{ TOKENS : categorizes
    CONSULTATION_ROOMS ||--o{ DOCTORS : hosts
    CONSULTATION_ROOMS ||--o{ TOKENS : serves_in
    DOCTORS ||--o{ TOKENS : assigned_to
    WALKIN_PATIENTS ||--o{ TOKENS : holds
    PATIENT_ACCOUNTS ||--o{ WALKIN_PATIENTS : links
    PATIENT_ACCOUNTS ||--o{ TOKENS : tracks
    TOKENS ||--o{ QUEUE_HISTORY : audits
```

## 3. Core Tables & Constraints
- **`hospitals`**: `hospital_id` (PK), `org_type` (`CHECK (org_type IN ('Hospital', 'Clinic'))`), `email` (`UNIQUE NOT NULL`), schedule & override columns.
- **`hospital_admins`**: `admin_id` (PK), `hospital_id` (FK `ON DELETE CASCADE`), `email` (`UNIQUE NOT NULL`), PBKDF2-SHA256 `password_hash`.
- **`patient_accounts`**: `patient_account_id` (PK), `email` (`UNIQUE NOT NULL`), PBKDF2-SHA256 `password_hash`.
- **`consultation_services`**: `service_id` (PK), `hospital_id` (FK), `expected_duration_mins` (`CHECK (BETWEEN 2 AND 180)`), `UNIQUE (hospital_id, service_name)`.
- **`consultation_rooms`**: `room_id` (PK), `hospital_id` (FK), `service_id` (FK `ON DELETE SET NULL`), `UNIQUE (hospital_id, room_name)`.
- **`doctors`**: `doctor_id` (PK), `hospital_id` (FK), `availability_status` (`CHECK (IN ('Available', 'In Consultation', 'On Break', 'Unavailable'))`).
- **`token_sequences`**: `UNIQUE (hospital_id, service_id, operating_date)` for atomic daily per-service sequence generation.
- **`tokens`**: `token_id` (PK), `tracking_code` (`UNIQUE NOT NULL`), `status` (`CHECK (IN ('Waiting', 'Called', 'In Consultation', 'Completed', 'Missed', 'Cancelled'))`), `UNIQUE (hospital_id, service_id, operating_date, token_number)`.
- **`queue_history`**: Append-only audit log populated automatically by SQL triggers.

## 4. Transactions & Concurrency Control
Walk-in token generation (`routes/hospital_admin.py`) executes inside `op_transaction(db, immediate=True)` (`BEGIN IMMEDIATE; ... COMMIT;`):
```sql
INSERT INTO token_sequences (hospital_id, service_id, operating_date, last_seq)
VALUES (?, ?, ?, 1)
ON CONFLICT(hospital_id, service_id, operating_date)
DO UPDATE SET last_seq = last_seq + 1;
```
This guarantees sequential tokens (`001`, `002`, `003`, ...) without duplicate numbers even under concurrent desk requests.

## 5. Views & Triggers
- **Views**:
  - `op_active_queue_view`: Joins `tokens`, `walkin_patients`, `consultation_services`, `doctors`, and `consultation_rooms` for active queue items.
  - `op_service_queue_summary_view`: Aggregates `waiting_count`, `in_consultation_count`, `completed_today_count`, `avg_actual_wait_mins`, and `avg_actual_consult_mins` per hospital and service.
- **Triggers**:
  - `trg_op_token_insert_audit`: Automatically records `'Waiting'` creation in `queue_history`.
  - `trg_op_token_status_audit`: Automatically logs every status transition in `queue_history`.
  - `trg_op_prevent_doctor_double_consult_upd` / `_ins`: Enforces at the database level that no doctor can be assigned two simultaneous `'In Consultation'` tokens.

## 6. Indexing & Verified Query Execution Plans
Verified with `EXPLAIN QUERY PLAN` on `queueless_operational.db`:
- Active queue lookup (`hospital_id`, `service_id`, `operating_date`, `status`):
  `SEARCH tokens USING INDEX idx_tokens_hosp_svc_date_status (hospital_id=? AND service_id=? AND operating_date=? AND status=?)`
- Private tracking code lookup (`tracking_code`):
  `SEARCH tokens USING INDEX sqlite_autoindex_tokens_1 (tracking_code=?)`
- Hospital locality search (`city`, `locality`):
  `SEARCH hospitals USING INDEX idx_hospitals_city_locality (city=? AND locality=?)`

## 7. Multi-Hospital Isolation & Security
- Every hospital admin query filters by `hospital_id = current_hospital_admin()["hospital_id"]` derived from the server-side Flask session.
- Patient public endpoints return only aggregate counts, doctor availability statuses, and calculated waiting-time estimates—never patient names, phone numbers, or administrator credentials.
- State-changing operational endpoints enforce session-bound `X-CSRF-Token` validation.
