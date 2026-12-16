# QueueLess – SQL Concepts Explained

All 26 queries in `database/queries.sql` run directly against `database/queueless.db`.

- **INNER JOIN vs LEFT JOIN**: `INNER JOIN` returns only matching rows (e.g., tokens with their customer and service). `LEFT JOIN` preserves unmatched rows from the left table—used in Query 8 (`LEFT JOIN tokens ... WHERE t.token_id IS NULL`) to find customers who have never generated a token.
- **GROUP BY & HAVING**: `GROUP BY` collapses rows into summary buckets (e.g., per customer or per service), while `HAVING` filters those aggregated groups (`HAVING COUNT(t.token_id) > 1`).
- **Subqueries & EXISTS**: Query 15 uses a correlated subquery to find tokens waiting longer than their service's `estimated_duration_mins`. Query 17 uses `EXISTS` and `NOT EXISTS` to find customers with completed tokens lacking feedback.
- **Views**: Virtual tables (`active_queue_view`, `daily_token_summary`, `counter_performance_view`, `service_usage_view`) encapsulate complex multi-table joins and `CASE` aggregations so Flask routes can query them with simple `SELECT` statements.
- **Indexes**: B-Tree indexes (`idx_tokens_status_date`, `idx_tokens_created_at`, etc.) allow SQLite to locate rows via `SEARCH ... USING INDEX` instead of scanning the entire table, verified with `EXPLAIN QUERY PLAN`.
- **Transactions (`BEGIN` / `COMMIT` / `ROLLBACK`)**: Wrap multi-step operations (such as generating a token and inserting its notification, or reassigning staff to a counter) so partial failures never leave inconsistent data. *Note: SQLite does not support stored procedures; QueueLess uses Python functions in `routes/` combined with SQLite transactions and triggers.*
