# QueueLess – Relational Database Design (3NF)

## 1. Tables Overview
1. `users`: `user_id (PK)`, `full_name`, `email (UNIQUE)`, `phone`, `password_hash`, `role (CHECK: ADMIN/STAFF/CUSTOMER)`, `is_active`, `created_at`, `updated_at`.
2. `services`: `service_id (PK)`, `service_name (UNIQUE)`, `service_code (UNIQUE)`, `description`, `estimated_duration_mins (CHECK > 0)`, `is_active`, `created_at`.
3. `counters`: `counter_id (PK)`, `counter_name (UNIQUE)`, `location_label`, `service_id (FK -> services)`, `is_active`, `created_at`.
4. `staff_assignments`: `assignment_id (PK)`, `staff_id (FK -> users)`, `counter_id (FK -> counters)`, `assigned_date`, `is_active`, `created_at`.
5. `tokens`: `token_id (PK)`, `token_number`, `token_date`, `daily_seq`, `customer_id (FK -> users)`, `service_id (FK -> services)`, `counter_id (FK -> counters)`, `served_by_staff_id (FK -> users)`, `status (CHECK)`, `notes`, `created_at`, `called_at`, `serving_started_at`, `completed_at`, `updated_at`. `UNIQUE(token_date, token_number)`.
6. `appointments`: `appointment_id (PK)`, `customer_id (FK -> users)`, `service_id (FK -> services)`, `counter_id (FK -> counters)`, `appointment_date`, `time_slot`, `status (CHECK)`, `notes`, `created_at`, `updated_at`.
7. `notifications`: `notification_id (PK)`, `user_id (FK -> users)`, `title`, `message`, `notif_type (CHECK)`, `is_read`, `related_token_id (FK -> tokens)`, `related_appointment_id (FK -> appointments)`, `created_at`.
8. `feedback`: `feedback_id (PK)`, `token_id (FK -> tokens, UNIQUE)`, `customer_id (FK -> users)`, `service_id (FK -> services)`, `rating (CHECK 1..5)`, `comments`, `created_at`.
9. `queue_history`: `history_id (PK)`, `token_id (FK -> tokens)`, `old_status`, `new_status (CHECK)`, `changed_by_user_id (FK -> users)`, `counter_id (FK -> counters)`, `remarks`, `changed_at`.
10. `settings`: `setting_key (PK)`, `setting_value`, `description`, `updated_at`.

## 2. Normalization (Up to 3NF)
- **1NF**: Every column holds atomic values; no repeating groups (e.g., status transitions are stored in `queue_history` rather than comma-separated strings).
- **2NF**: All tables use single-column surrogate primary keys (`INTEGER PRIMARY KEY AUTOINCREMENT`) or single-column `setting_key`, eliminating partial key dependencies.
- **3NF**: Non-key attributes depend only on the primary key. Service names/durations live in `services`, customer names/emails live in `users`, and `tokens` stores only foreign keys (`customer_id`, `service_id`, `counter_id`).
- *Deliberate minor denormalization*: `feedback.service_id` is stored alongside `feedback.token_id` to allow fast service-level rating aggregation in `service_usage_view` without an extra join on `tokens` when reading feedback summaries, while `tokens.token_number` stores the formatted daily code (e.g. `GC-001`) alongside `daily_seq` for human readability.

## 3. Triggers, Views & Partial Unique Indexes
- **Triggers**:
  - `trg_tokens_after_insert`: Fires `AFTER INSERT ON tokens` to insert the initial `'WAITING'` audit row in `queue_history`.
  - `trg_tokens_prevent_reenter_active`: Fires `BEFORE UPDATE OF status ON tokens` and calls `RAISE(ABORT, ...)` if a `COMPLETED` or `CANCELLED` token attempts to re-enter `WAITING`, `CALLED`, or `SERVING`.
  - `trg_tokens_after_status_update`: Fires `AFTER UPDATE OF status ON tokens` when `OLD.status != NEW.status`, logging the transition to `queue_history` and setting `called_at`, `serving_started_at`, or `completed_at`.
  - `trg_tokens_update_timestamp`: Keeps `updated_at` current on general updates.
  - `trg_feedback_only_completed`: Fires `BEFORE INSERT ON feedback` and aborts if the token is not `COMPLETED`.
- **Views**: `active_queue_view`, `daily_token_summary`, `counter_performance_view`, `service_usage_view`.
- **Partial Unique Indexes**:
  - `idx_one_active_token_per_counter`: Guarantees a counter cannot have two tokens in `CALLED` or `SERVING` simultaneously.
  - `idx_unique_counter_slot`: Prevents double-booking a counter/date/time_slot for active appointments.
  - `idx_unique_active_staff` & `idx_unique_active_counter_staff`: Ensure 1-to-1 active staff-to-counter mapping.
