# QueueLess – Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    USERS ||--o{ TOKENS : "generates (customer_id)"
    USERS ||--o{ TOKENS : "serves (served_by_staff_id)"
    USERS ||--o{ APPOINTMENTS : "books (customer_id)"
    USERS ||--o{ STAFF_ASSIGNMENTS : "assigned_to (staff_id)"
    USERS ||--o{ NOTIFICATIONS : "receives (user_id)"
    USERS ||--o{ FEEDBACK : "submits (customer_id)"

    SERVICES ||--o{ TOKENS : "categorizes (service_id)"
    SERVICES ||--o{ COUNTERS : "specializes (service_id)"
    SERVICES ||--o{ APPOINTMENTS : "for_service (service_id)"
    SERVICES ||--o{ FEEDBACK : "rated_for (service_id)"

    COUNTERS ||--o{ STAFF_ASSIGNMENTS : "staffed_by (counter_id)"
    COUNTERS ||--o{ TOKENS : "processes (counter_id)"
    COUNTERS ||--o{ APPOINTMENTS : "reserved_at (counter_id)"

    TOKENS ||--o| FEEDBACK : "receives_one (token_id)"
    TOKENS ||--o{ QUEUE_HISTORY : "audited_by (token_id)"
    TOKENS ||--o{ NOTIFICATIONS : "triggers (related_token_id)"
    APPOINTMENTS ||--o{ NOTIFICATIONS : "triggers (related_appointment_id)"
```

## Cardinality Summary
- **One-to-One (`1:1`)**: `tokens` to `feedback` (`feedback.token_id` is `UNIQUE`, so each completed token can receive at most one feedback record).
- **One-to-Many (`1:N`)**: `users` to `tokens`, `services` to `tokens`, `counters` to `tokens`, `tokens` to `queue_history`, `users` to `notifications`.
- **Many-to-Many (`M:N` resolved via Junction Table)**: `users` (staff) and `counters` over time via `staff_assignments`, with partial unique indexes ensuring at most one *active* assignment per staff and per counter.
