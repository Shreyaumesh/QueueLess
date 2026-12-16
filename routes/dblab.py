import csv
import io
import json
from flask import Blueprint, Response, jsonify, render_template, request
from database.benchmark import run_sql_benchmarks
from database.db import get_db, transaction
from routes.auth_utils import current_user, login_required, roles_required
from services.simulation import run_queue_simulation

dblab_bp = Blueprint("dblab", __name__)

SAFE_DEMO_QUERIES = {
    "waiting_by_service": {
        "title": "INNER JOIN + GROUP BY: Waiting Tokens per Service",
        "description": "Counts currently waiting tokens per service by joining services and tokens.",
        "sql": """
            SELECT s.service_name, s.service_code, COUNT(t.token_id) AS waiting_tokens
            FROM services s
            LEFT JOIN tokens t ON s.service_id = t.service_id
                AND t.token_date = date('now', 'localtime')
                AND t.status = 'WAITING'
            GROUP BY s.service_id, s.service_name, s.service_code
            ORDER BY waiting_tokens DESC, s.service_name ASC
        """,
    },
    "high_demand_services": {
        "title": "GROUP BY + HAVING: Services With 3+ Total Tokens",
        "description": "Finds services with at least 3 historical tokens using GROUP BY and HAVING.",
        "sql": """
            SELECT s.service_name, COUNT(t.token_id) AS total_tokens,
                   ROUND(AVG(CASE WHEN t.serving_started_at IS NOT NULL
                       THEN (julianday(t.serving_started_at) - julianday(t.created_at)) * 1440.0 END), 1) AS avg_wait_mins
            FROM services s
            INNER JOIN tokens t ON s.service_id = t.service_id
            GROUP BY s.service_id, s.service_name
            HAVING COUNT(t.token_id) >= 3
            ORDER BY total_tokens DESC
        """,
    },
    "customers_no_tokens": {
        "title": "NOT EXISTS: Customers Who Have Never Generated a Token",
        "description": "Uses NOT EXISTS to find registered customers with zero token records.",
        "sql": """
            SELECT u.user_id, u.full_name, u.email
            FROM users u
            WHERE u.role = 'CUSTOMER'
              AND NOT EXISTS (SELECT 1 FROM tokens t WHERE t.customer_id = u.user_id)
            ORDER BY u.full_name ASC
        """,
    },
    "explain_queue_index": {
        "title": "EXPLAIN QUERY PLAN: Index Lookup on Active Queue",
        "description": "Verifies SQLite uses idx_tokens_status_date instead of scanning the entire tokens table.",
        "sql": """
            EXPLAIN QUERY PLAN
            SELECT token_id, token_number, created_at
            FROM tokens
            WHERE token_date = date('now', 'localtime') AND status = 'WAITING'
        """,
    },
}


@dblab_bp.route("/simulation")
@login_required
@roles_required("ADMIN")
def simulation_page():
    return render_template("simulation.html", active_page="simulation")


@dblab_bp.route("/database-lab")
@login_required
@roles_required("ADMIN")
def database_lab_page():
    return render_template("database_lab.html", active_page="database_lab")


@dblab_bp.route("/api/simulation/run", methods=["POST"])
@roles_required("ADMIN")
def api_run_simulation():
    user = current_user()
    data = request.get_json(silent=True) or {}
    num_patients = max(10, min(500, int(data.get("num_patients") or 120)))
    num_counters = max(1, min(12, int(data.get("num_counters") or 4)))
    avg_mins = max(3.0, min(45.0, float(data.get("avg_service_mins") or 12.0)))
    rate = max(2.0, min(80.0, float(data.get("arrival_rate_per_hr") or 22.0)))
    prio_pct = max(0.0, min(100.0, float(data.get("priority_pct") or 25.0)))
    duration = max(60, min(600, int(data.get("sim_duration_mins") or 360)))
    seed = int(data.get("random_seed") or 42)

    out = run_queue_simulation(
        num_patients=num_patients,
        num_counters=num_counters,
        avg_service_mins=avg_mins,
        arrival_rate_per_hr=rate,
        priority_pct=prio_pct,
        sim_duration_mins=duration,
        random_seed=seed,
    )

    db = get_db()
    with transaction(db, immediate=True):
        cur = db.execute(
            """
            INSERT INTO simulation_runs (
                run_by_user_id, num_patients, num_counters, avg_service_mins,
                arrival_rate_per_hr, priority_pct, sim_duration_mins, random_seed
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user["user_id"], num_patients, num_counters, avg_mins, rate, prio_pct, duration, seed),
        )
        run_id = cur.lastrowid
        for key in ("baseline", "optimized"):
            r = out[key]
            db.execute(
                """
                INSERT INTO simulation_results (
                    run_id, strategy, avg_wait_mins, median_wait_mins, p95_wait_mins,
                    max_wait_mins, avg_queue_length, tokens_completed,
                    tokens_remaining, counter_utilization_pct, details_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id, r["strategy"], r["avg_wait_mins"], r["median_wait_mins"],
                    r["p95_wait_mins"], r["max_wait_mins"], r["avg_queue_length"],
                    r["tokens_completed"], r["tokens_remaining"],
                    r["counter_utilization_pct"], json.dumps(r["details"]),
                ),
            )
    out["run_id"] = run_id
    return jsonify(out), 201


@dblab_bp.route("/api/simulation/history", methods=["GET"])
@roles_required("ADMIN")
def api_simulation_history():
    db = get_db()
    rows = [
        dict(r)
        for r in db.execute(
            """
            SELECT sr.run_id, sr.num_patients, sr.num_counters, sr.avg_service_mins,
                   sr.arrival_rate_per_hr, sr.random_seed, sr.created_at,
                   MAX(CASE WHEN res.strategy = 'BASELINE_FIFO' THEN res.avg_wait_mins END) AS baseline_avg_wait,
                   MAX(CASE WHEN res.strategy = 'OPTIMIZED_LEAST_WORKLOAD' THEN res.avg_wait_mins END) AS optimized_avg_wait
            FROM simulation_runs sr
            LEFT JOIN simulation_results res ON sr.run_id = res.run_id
            GROUP BY sr.run_id
            ORDER BY sr.run_id DESC
            LIMIT 10
            """
        ).fetchall()
    ]
    return jsonify({"history": rows}), 200


@dblab_bp.route("/api/dblab/overview", methods=["GET"])
@roles_required("ADMIN")
def api_dblab_overview():
    db = get_db()
    tables = [
        r["name"]
        for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
    ]
    counts = [{"table_name": t, "row_count": db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]} for t in tables]
    views = [r["name"] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'view' ORDER BY name").fetchall()]
    triggers = [{"name": r["name"], "table_name": r["tbl_name"]} for r in db.execute("SELECT name, tbl_name FROM sqlite_master WHERE type = 'trigger' ORDER BY name").fetchall()]
    indexes = [{"name": r["name"], "table_name": r["tbl_name"]} for r in db.execute("SELECT name, tbl_name FROM sqlite_master WHERE type = 'index' AND name NOT LIKE 'sqlite_%' ORDER BY tbl_name, name").fetchall()]
    demos = [{"key": k, "title": v["title"], "description": v["description"], "sql": v["sql"].strip()} for k, v in SAFE_DEMO_QUERIES.items()]
    return jsonify({"table_counts": counts, "views": views, "triggers": triggers, "indexes": indexes, "demo_queries": demos}), 200


@dblab_bp.route("/api/dblab/run-demo", methods=["POST"])
@roles_required("ADMIN")
def api_dblab_run_demo():
    data = request.get_json(silent=True) or {}
    key = (data.get("query_key") or "").strip()
    if key not in SAFE_DEMO_QUERIES:
        return jsonify({"error": "Invalid query key."}), 400
    spec = SAFE_DEMO_QUERIES[key]
    db = get_db()
    cur = db.execute(spec["sql"])
    cols = [d[0] for d in cur.description] if cur.description else []
    rows = [list(r) for r in cur.fetchall()]
    return jsonify({"title": spec["title"], "description": spec["description"], "sql": spec["sql"].strip(), "columns": cols, "rows": rows}), 200


@dblab_bp.route("/api/dblab/benchmark", methods=["POST"])
@roles_required("ADMIN")
def api_dblab_benchmark():
    return jsonify({"benchmarks": run_sql_benchmarks(sizes=(1000, 10000, 100000))}), 200


@dblab_bp.route("/api/reports/export.csv", methods=["GET"])
@roles_required("ADMIN", "STAFF")
def api_export_reports_csv():
    db = get_db()
    rows = db.execute(
        """
        SELECT t.token_date, t.token_number, s.service_name, COALESCE(c.counter_name, 'Unassigned') AS counter_name,
               t.status, t.priority_level,
               ROUND((julianday(COALESCE(t.serving_started_at, t.called_at)) - julianday(t.created_at)) * 1440.0, 1) AS wait_mins
        FROM tokens t
        INNER JOIN services s ON t.service_id = s.service_id
        LEFT JOIN counters c ON t.counter_id = c.counter_id
        ORDER BY t.token_date DESC, t.token_id DESC
        LIMIT 500
        """
    ).fetchall()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Date", "Token", "Service", "Counter", "Status", "Priority", "Wait (mins)"])
    for r in rows:
        w.writerow([r["token_date"], r["token_number"], r["service_name"], r["counter_name"], r["status"], r["priority_level"], r["wait_mins"] or ""])
    return Response(buf.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=queueless_report.csv"})
