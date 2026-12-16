import os
import random
import sqlite3
import statistics
import tempfile
import time


def run_sql_benchmarks(sizes=(1000, 10000, 100000)):
    """Measure median SQLite query execution time on isolated 1k/10k/100k DBs before vs after indexing."""
    results = []
    query_sql = """
        SELECT token_id, token_number, customer_id, created_at
        FROM tokens
        WHERE token_date = '2026-12-15' AND status = 'WAITING' AND service_id = 1
        ORDER BY priority_level DESC, created_at ASC, token_id ASC
        LIMIT 25;
    """

    for n_rows in sizes:
        fd, tmp_path = tempfile.mkstemp(suffix=f"_ql_bench_{n_rows}.db")
        os.close(fd)
        try:
            conn = sqlite3.connect(tmp_path)
            conn.execute(
                """
                CREATE TABLE tokens (
                    token_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    service_id INTEGER NOT NULL,
                    customer_id INTEGER NOT NULL,
                    token_date TEXT NOT NULL,
                    token_number TEXT NOT NULL,
                    status TEXT NOT NULL,
                    priority_level INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                """
            )
            rng = random.Random(42)
            statuses = ["COMPLETED", "COMPLETED", "COMPLETED", "WAITING", "CANCELLED"]
            batch = []
            for i in range(1, n_rows + 1):
                s_id = (i % 6) + 1
                t_date = "2026-12-15" if i % 20 == 0 else f"2026-11-{(i % 28) + 1:02d}"
                batch.append((s_id, 6 + (i % 50), t_date, f"T-{i:05d}", rng.choice(statuses), 1 if i % 10 == 0 else 0, f"{t_date} 10:{i % 60:02d}:00"))
            conn.executemany(
                "INSERT INTO tokens (service_id, customer_id, token_date, token_number, status, priority_level, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                batch,
            )
            conn.commit()

            plan_before = [r[3] for r in conn.execute("EXPLAIN QUERY PLAN " + query_sql).fetchall()]
            t_before = []
            for _ in range(7):
                t0 = time.perf_counter()
                conn.execute(query_sql).fetchall()
                t_before.append((time.perf_counter() - t0) * 1000.0)

            conn.execute("CREATE INDEX idx_bench_date_status_svc ON tokens(token_date, status, service_id, priority_level, created_at, token_id);")
            conn.commit()

            plan_after = [r[3] for r in conn.execute("EXPLAIN QUERY PLAN " + query_sql).fetchall()]
            t_after = []
            for _ in range(7):
                t0 = time.perf_counter()
                conn.execute(query_sql).fetchall()
                t_after.append((time.perf_counter() - t0) * 1000.0)

            med_b = round(statistics.median(t_before), 3)
            med_a = round(statistics.median(t_after), 3)
            results.append({
                "record_count": n_rows,
                "median_before_ms": med_b,
                "median_after_ms": med_a,
                "speedup_factor": round(med_b / max(0.001, med_a), 1),
                "plan_before": " | ".join(plan_before),
                "plan_after": " | ".join(plan_after),
            })
            conn.close()
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
    return results
