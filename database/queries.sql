-- ============================================================================
-- QueueLess – Smart Token & Service Queue Management System
-- DBMS Laboratory SQL Query Collection (26 Meaningful Queries)
-- Covers: DDL, DML, Joins, Aggregations, Subqueries, EXISTS, IN, BETWEEN,
--         Views, Indexes, Triggers, and Transactions.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- Query 1: DDL – CREATE TABLE (Demonstrates constraints & foreign keys)
-- Purpose: Define the feedback table ensuring rating is 1..5 and one per token.
-- Explanation: Uses PRIMARY KEY AUTOINCREMENT, UNIQUE, NOT NULL, CHECK, and
--              FOREIGN KEY REFERENCES for referential integrity.
-- Expected Output: Creates the `feedback` table (no rows returned).
-- ----------------------------------------------------------------------------
-- (Executed in schema.sql)
-- CREATE TABLE feedback (
--     feedback_id INTEGER PRIMARY KEY AUTOINCREMENT,
--     token_id    INTEGER NOT NULL UNIQUE REFERENCES tokens(token_id) ON DELETE CASCADE,
--     customer_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
--     service_id  INTEGER NOT NULL REFERENCES services(service_id) ON DELETE RESTRICT,
--     rating      INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
--     comments    TEXT,
--     created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
-- );

-- ----------------------------------------------------------------------------
-- Query 2: DML – INSERT
-- Purpose: Insert a new service category into the services table.
-- Explanation: INSERT INTO specifies target columns and VALUES supplies data.
-- Expected Output: 1 row inserted into `services`.
-- ----------------------------------------------------------------------------
-- INSERT INTO services (service_name, service_code, description, estimated_duration_mins, is_active)
-- VALUES ('ID Card Reissue', 'IC', 'Replacement for lost or damaged ID cards.', 12, 1);

-- ----------------------------------------------------------------------------
-- Query 3: SELECT with WHERE and ORDER BY
-- Purpose: Find all currently waiting tokens in strict FIFO queue order.
-- Explanation: WHERE filters rows to status = 'WAITING'; ORDER BY sorts by
--              creation time ascending, using token_id as a deterministic tie-breaker.
-- Expected Output: List of waiting tokens (e.g., FP-002, CC-002, GC-003, AA-002).
-- ----------------------------------------------------------------------------
SELECT token_id, token_number, token_date, status, created_at
FROM tokens
WHERE status = 'WAITING'
ORDER BY created_at ASC, token_id ASC;

-- ----------------------------------------------------------------------------
-- Query 4: SELECT with LIMIT (Next Token to Call)
-- Purpose: Find the single next eligible token to be called for service.
-- Explanation: Combines WHERE, ORDER BY ASC, and LIMIT 1 to pick the oldest
--              waiting token.
-- Expected Output: Single row representing the next token (e.g., FP-002).
-- ----------------------------------------------------------------------------
SELECT token_id, token_number, customer_id, service_id, created_at
FROM tokens
WHERE status = 'WAITING'
ORDER BY created_at ASC, token_id ASC
LIMIT 1;

-- ----------------------------------------------------------------------------
-- Query 5: DML – UPDATE with WHERE
-- Purpose: Update a counter's location label.
-- Explanation: UPDATE modifies existing rows matching the WHERE predicate.
-- Expected Output: 1 row updated in `counters`.
-- ----------------------------------------------------------------------------
-- UPDATE counters
-- SET location_label = 'Ground Floor - Main Atrium'
-- WHERE counter_id = 1;

-- ----------------------------------------------------------------------------
-- Query 6: DML – DELETE with WHERE
-- Purpose: Remove cancelled notifications older than 30 days.
-- Explanation: DELETE removes rows matching the date comparison condition.
-- Expected Output: 0 or more expired notification rows deleted.
-- ----------------------------------------------------------------------------
-- DELETE FROM notifications
-- WHERE is_read = 1 AND created_at < datetime('now', 'localtime', '-30 days');

-- ----------------------------------------------------------------------------
-- Query 7: INNER JOIN
-- Purpose: Display all tokens with their customer name and service name.
-- Explanation: INNER JOIN combines rows from `tokens`, `users`, and `services`
--              where foreign keys match primary keys.
-- Expected Output: Token number, customer full_name, service_name, and status.
-- ----------------------------------------------------------------------------
SELECT t.token_number, u.full_name AS customer_name, s.service_name, t.status, t.token_date
FROM tokens t
INNER JOIN users u ON t.customer_id = u.user_id
INNER JOIN services s ON t.service_id = s.service_id
ORDER BY t.token_id DESC;

-- ----------------------------------------------------------------------------
-- Query 8: LEFT JOIN (Find Customers Who Have Never Generated a Token)
-- Purpose: Identify registered customers with zero token records.
-- Explanation: LEFT JOIN keeps all customers even when no matching row exists
--              in `tokens`; WHERE t.token_id IS NULL filters to non-matching rows.
-- Expected Output: Customers such as Shruti Hegde and Kabir Sengupta.
-- ----------------------------------------------------------------------------
SELECT u.user_id, u.full_name, u.email
FROM users u
LEFT JOIN tokens t ON u.user_id = t.customer_id
WHERE u.role = 'CUSTOMER' AND t.token_id IS NULL
ORDER BY u.full_name ASC;

-- ----------------------------------------------------------------------------
-- Query 9: Multiple-Table JOIN (4 Tables)
-- Purpose: List active staff assignments with staff name, counter, and service.
-- Explanation: Joins `staff_assignments`, `users`, `counters`, and `services`.
-- Expected Output: Staff member name, assigned counter, location, and service.
-- ----------------------------------------------------------------------------
SELECT sa.assignment_id, u.full_name AS staff_name, c.counter_name, c.location_label, s.service_name
FROM staff_assignments sa
INNER JOIN users u ON sa.staff_id = u.user_id
INNER JOIN counters c ON sa.counter_id = c.counter_id
LEFT JOIN services s ON c.service_id = s.service_id
WHERE sa.is_active = 1
ORDER BY c.counter_id ASC;

-- ----------------------------------------------------------------------------
-- Query 10: GROUP BY with COUNT and HAVING
-- Purpose: Find customers who have generated more than one token.
-- Explanation: GROUP BY aggregates tokens per customer; HAVING filters groups
--              after aggregation where COUNT(*) > 1.
-- Expected Output: Customers with 2 or more tokens (e.g., Ananya Sharma, Karthik Reddy).
-- ----------------------------------------------------------------------------
SELECT u.user_id, u.full_name, COUNT(t.token_id) AS total_tokens
FROM users u
INNER JOIN tokens t ON u.user_id = t.customer_id
GROUP BY u.user_id, u.full_name
HAVING COUNT(t.token_id) > 1
ORDER BY total_tokens DESC;

-- ----------------------------------------------------------------------------
-- Query 11: Aggregate Functions (COUNT, SUM, AVG, MIN, MAX)
-- Purpose: Calculate overall waiting time statistics (in minutes) for served tokens.
-- Explanation: julianday() difference * 1440 converts days into minutes;
--              AVG, MIN, MAX summarize wait durations across completed/serving tokens.
-- Expected Output: Single summary row with total_served, avg_wait, min_wait, max_wait.
-- ----------------------------------------------------------------------------
SELECT
    COUNT(*) AS total_served_or_called,
    ROUND(AVG((julianday(COALESCE(serving_started_at, called_at)) - julianday(created_at)) * 1440.0), 2) AS avg_wait_mins,
    ROUND(MIN((julianday(COALESCE(serving_started_at, called_at)) - julianday(created_at)) * 1440.0), 2) AS min_wait_mins,
    ROUND(MAX((julianday(COALESCE(serving_started_at, called_at)) - julianday(created_at)) * 1440.0), 2) AS max_wait_mins
FROM tokens
WHERE called_at IS NOT NULL OR serving_started_at IS NOT NULL;

-- ----------------------------------------------------------------------------
-- Query 12: Most Frequently Requested Service (GROUP BY + ORDER BY + LIMIT)
-- Purpose: Identify which service receives the highest number of token requests.
-- Explanation: Groups tokens by service_id, counts them, and returns the top row.
-- Expected Output: Top service name and its request count.
-- ----------------------------------------------------------------------------
SELECT s.service_name, s.service_code, COUNT(t.token_id) AS request_count
FROM services s
INNER JOIN tokens t ON s.service_id = t.service_id
GROUP BY s.service_id, s.service_name, s.service_code
ORDER BY request_count DESC
LIMIT 1;

-- ----------------------------------------------------------------------------
-- Query 13: Counters with Highest Number of Completed Tokens
-- Purpose: Rank counters by completed service volume.
-- Explanation: Uses conditional SUM(CASE WHEN ...) inside GROUP BY to count
--              only COMPLETED tokens per counter.
-- Expected Output: Ordered list of counters from highest to lowest completed count.
-- ----------------------------------------------------------------------------
SELECT c.counter_name,
       COUNT(t.token_id) AS total_assigned,
       SUM(CASE WHEN t.status = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_count
FROM counters c
LEFT JOIN tokens t ON c.counter_id = t.counter_id
GROUP BY c.counter_id, c.counter_name
ORDER BY completed_count DESC, c.counter_name ASC;

-- ----------------------------------------------------------------------------
-- Query 14: Services with More Than Specified Number of Bookings (HAVING)
-- Purpose: Find services that have at least 3 tokens generated.
-- Explanation: HAVING filters grouped service counts >= 3.
-- Expected Output: Services meeting the threshold (e.g., General Consultation, Document Verification).
-- ----------------------------------------------------------------------------
SELECT s.service_name, COUNT(t.token_id) AS token_count
FROM services s
INNER JOIN tokens t ON s.service_id = t.service_id
GROUP BY s.service_id, s.service_name
HAVING COUNT(t.token_id) >= 3
ORDER BY token_count DESC;

-- ----------------------------------------------------------------------------
-- Query 15: Subquery in WHERE (Tokens Waiting Beyond Expected Service Duration)
-- Purpose: Find currently WAITING tokens whose wait exceeds their service's
--          estimated_duration_mins.
-- Explanation: Correlated subquery fetches estimated_duration_mins for each
--              token's service_id and compares it to elapsed minutes.
-- Expected Output: Waiting tokens that have exceeded expected wait time.
-- ----------------------------------------------------------------------------
SELECT t.token_number, t.service_id, t.created_at,
       ROUND((julianday('now', 'localtime') - julianday(t.created_at)) * 1440.0, 1) AS elapsed_mins
FROM tokens t
WHERE t.status = 'WAITING'
  AND (julianday('now', 'localtime') - julianday(t.created_at)) * 1440.0 > (
      SELECT s.estimated_duration_mins
      FROM services s
      WHERE s.service_id = t.service_id
  );

-- ----------------------------------------------------------------------------
-- Query 16: Nested Subquery (Staff Who Processed More Than Average Tokens)
-- Purpose: Find staff members whose completed token count exceeds the average
--          completed count per staff member.
-- Explanation: Outer query groups by staff_id; HAVING compares against a nested
--              scalar subquery computing the average across staff.
-- Expected Output: Top-performing staff members.
-- ----------------------------------------------------------------------------
SELECT u.full_name AS staff_name, COUNT(t.token_id) AS completed_tokens
FROM users u
INNER JOIN tokens t ON u.user_id = t.served_by_staff_id
WHERE u.role = 'STAFF' AND t.status = 'COMPLETED'
GROUP BY u.user_id, u.full_name
HAVING COUNT(t.token_id) >= (
    SELECT AVG(staff_cnt)
    FROM (
        SELECT COUNT(*) AS staff_cnt
        FROM tokens
        WHERE served_by_staff_id IS NOT NULL AND status = 'COMPLETED'
        GROUP BY served_by_staff_id
    )
)
ORDER BY completed_tokens DESC;

-- ----------------------------------------------------------------------------
-- Query 17: EXISTS Operator
-- Purpose: Find customers who have at least one COMPLETED token without feedback.
-- Explanation: EXISTS checks for completed tokens owned by the customer, while
--              NOT EXISTS ensures no feedback row exists for that token.
-- Expected Output: Customers eligible to submit pending feedback.
-- ----------------------------------------------------------------------------
SELECT u.user_id, u.full_name, u.email
FROM users u
WHERE u.role = 'CUSTOMER'
  AND EXISTS (
      SELECT 1
      FROM tokens t
      WHERE t.customer_id = u.user_id
        AND t.status = 'COMPLETED'
        AND NOT EXISTS (
            SELECT 1 FROM feedback f WHERE f.token_id = t.token_id
        )
  );

-- ----------------------------------------------------------------------------
-- Query 18: IN Operator
-- Purpose: Find all tokens currently in terminal failure/exception states.
-- Explanation: IN matches status against a discrete list of values.
-- Expected Output: Tokens with status CANCELLED, NO_SHOW, or SKIPPED.
-- ----------------------------------------------------------------------------
SELECT token_number, token_date, status, created_at
FROM tokens
WHERE status IN ('CANCELLED', 'NO_SHOW', 'SKIPPED')
ORDER BY token_date DESC, token_id DESC;

-- ----------------------------------------------------------------------------
-- Query 19: BETWEEN Operator
-- Purpose: Find all tokens generated in the last 3 days (inclusive).
-- Explanation: BETWEEN filters token_date within an inclusive date range.
-- Expected Output: Tokens created between 3 days ago and today.
-- ----------------------------------------------------------------------------
SELECT token_number, token_date, status
FROM tokens
WHERE token_date BETWEEN date('now', 'localtime', '-3 days') AND date('now', 'localtime')
ORDER BY token_date DESC, token_id ASC;

-- ----------------------------------------------------------------------------
-- Query 20: Appointments for a Selected Date
-- Purpose: Retrieve all appointments scheduled for today with customer & counter.
-- Explanation: Joins appointments with users, services, and counters filtered
--              by appointment_date = date('now', 'localtime').
-- Expected Output: Today's appointments ordered by time_slot.
-- ----------------------------------------------------------------------------
SELECT a.appointment_id, u.full_name AS customer_name, s.service_name,
       c.counter_name, a.time_slot, a.status
FROM appointments a
INNER JOIN users u ON a.customer_id = u.user_id
INNER JOIN services s ON a.service_id = s.service_id
INNER JOIN counters c ON a.counter_id = c.counter_id
WHERE a.appointment_date = date('now', 'localtime')
ORDER BY a.time_slot ASC;

-- ----------------------------------------------------------------------------
-- Query 21: Daily Token Statistics (Querying a View)
-- Purpose: Retrieve daily totals, completions, cancellations, and avg wait.
-- Explanation: Queries the pre-defined `daily_token_summary` view, simplifying
--              complex conditional aggregation into a clean SELECT.
-- Expected Output: One row per day with token counts and avg_wait_minutes.
-- ----------------------------------------------------------------------------
SELECT token_date, total_tokens, completed_tokens, waiting_tokens,
       cancelled_tokens, no_show_tokens, avg_wait_minutes
FROM daily_token_summary
ORDER BY token_date DESC;

-- ----------------------------------------------------------------------------
-- Query 22: Average Customer Satisfaction per Service
-- Purpose: Calculate average rating and review count per service category.
-- Explanation: LEFT JOIN preserves services with 0 reviews; AVG and COUNT
--              compute satisfaction metrics.
-- Expected Output: Service name, review_count, and avg_rating (1.00 - 5.00).
-- ----------------------------------------------------------------------------
SELECT s.service_name,
       COUNT(f.feedback_id) AS review_count,
       ROUND(AVG(f.rating), 2) AS avg_rating
FROM services s
LEFT JOIN feedback f ON s.service_id = f.service_id
GROUP BY s.service_id, s.service_name
ORDER BY avg_rating DESC NULLS LAST;

-- ----------------------------------------------------------------------------
-- Query 23: Busiest Time Slots (Appointments + Peak Hours)
-- Purpose: Find the most frequently booked appointment time slots.
-- Explanation: Groups non-cancelled appointments by time_slot and orders by count.
-- Expected Output: Time slots ranked by booking frequency.
-- ----------------------------------------------------------------------------
SELECT time_slot, COUNT(*) AS booking_count
FROM appointments
WHERE status != 'CANCELLED'
GROUP BY time_slot
ORDER BY booking_count DESC, time_slot ASC;

-- ----------------------------------------------------------------------------
-- Query 24: INDEX Verification (EXPLAIN QUERY PLAN)
-- Purpose: Verify that SQLite uses `idx_tokens_status_date` when querying queue.
-- Explanation: EXPLAIN QUERY PLAN reveals whether SQLite performs an indexed
--              SEARCH rather than a full table SCAN.
-- Expected Output: SEARCH tokens USING INDEX idx_tokens_status_date.
-- ----------------------------------------------------------------------------
EXPLAIN QUERY PLAN
SELECT token_id, token_number
FROM tokens
WHERE token_date = date('now', 'localtime') AND status = 'WAITING';

-- ----------------------------------------------------------------------------
-- Query 25: TRIGGER Inspection (sqlite_master)
-- Purpose: List all triggers active in the QueueLess database.
-- Explanation: Queries SQLite's system catalog `sqlite_master` for type='trigger'.
-- Expected Output: 5 triggers (trg_tokens_after_insert, trg_tokens_prevent_reenter_active, etc.).
-- ----------------------------------------------------------------------------
SELECT name, tbl_name
FROM sqlite_master
WHERE type = 'trigger'
ORDER BY name;

-- ----------------------------------------------------------------------------
-- Query 26: TRANSACTION Example (Atomic Token Generation + Notification)
-- Purpose: Demonstrate ACID atomicity using BEGIN, COMMIT, and ROLLBACK.
-- Explanation: Both the INSERT into `tokens` (which fires `trg_tokens_after_insert`)
--              and the INSERT into `notifications` succeed together or fail together.
-- Expected Output: Atomic commit (no partial writes on error).
-- ----------------------------------------------------------------------------
-- BEGIN;
-- INSERT INTO tokens (token_number, token_date, daily_seq, customer_id, service_id, status)
-- VALUES ('GC-099', date('now', 'localtime'), 99, 6, 1, 'WAITING');
-- INSERT INTO notifications (user_id, title, message, notif_type, related_token_id)
-- VALUES (6, 'Token GC-099 Generated', 'Your token is ready.', 'TOKEN_GENERATED', last_insert_rowid());
-- COMMIT;
