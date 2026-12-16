from flask import Blueprint, jsonify, redirect, render_template, request, url_for
from database.db import get_db, transaction
from routes.auth_utils import current_user, login_required, roles_required

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
def index():
    return render_template("landing.html")


@dashboard_bp.route("/demo")
def demo_workspace():
    if current_user():
        return redirect(url_for("dashboard.dashboard_page"))
    return redirect(url_for("auth.login_page"))


@dashboard_bp.route("/dashboard")
@login_required
def dashboard_page():
    return render_template("dashboard.html", active_page="dashboard")


@dashboard_bp.route("/live-queue")
@login_required
def live_queue_page():
    return render_template("live_queue.html", active_page="live_queue")


@dashboard_bp.route("/tokens")
@login_required
def tokens_page():
    return render_template("tokens.html", active_page="tokens")


@dashboard_bp.route("/appointments")
@login_required
def appointments_page():
    return render_template("appointments.html", active_page="appointments")


@dashboard_bp.route("/counters")
@login_required
def counters_page():
    return render_template("counters.html", active_page="counters")


@dashboard_bp.route("/services")
@login_required
def services_page():
    return render_template("services.html", active_page="services")


@dashboard_bp.route("/reports")
@login_required
@roles_required("ADMIN", "STAFF")
def reports_page():
    return render_template("reports.html", active_page="reports")


@dashboard_bp.route("/notifications")
@login_required
def notifications_page():
    return render_template("notifications.html", active_page="notifications")


@dashboard_bp.route("/feedback")
@login_required
def feedback_page():
    return render_template("feedback.html", active_page="feedback")


@dashboard_bp.route("/settings")
@login_required
def settings_page():
    return render_template("settings.html", active_page="settings")


@dashboard_bp.route("/users")
@login_required
@roles_required("ADMIN")
def users_page():
    return render_template("users.html", active_page="users")


@dashboard_bp.route("/api/dashboard", methods=["GET"])
@login_required
def get_dashboard_data():
    db = get_db()
    user = current_user()

    selected_date = (request.args.get("date") or "").strip()
    service_id_raw = (request.args.get("service_id") or "").strip()
    service_id = int(service_id_raw) if service_id_raw.isdigit() else None

    date_expr = "?" if selected_date else "date('now', 'localtime')"
    day_params = [selected_date] if selected_date else []
    svc_filter_sql = " AND t.service_id = ?" if service_id else ""
    svc_params = [service_id] if service_id else []

    # 1. Real-Time Queue & Day KPIs
    day_row = db.execute(
        f"""
        SELECT
            COUNT(*) AS total_today,
            SUM(CASE WHEN t.status = 'COMPLETED' THEN 1 ELSE 0 END) AS served_today,
            SUM(CASE WHEN t.status = 'WAITING' THEN 1 ELSE 0 END) AS waiting_now,
            SUM(CASE WHEN t.status IN ('CALLED', 'SERVING') THEN 1 ELSE 0 END) AS serving_now,
            SUM(CASE WHEN t.status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_today,
            SUM(CASE WHEN t.status IN ('CANCELLED', 'NO_SHOW', 'SKIPPED') THEN 1 ELSE 0 END) AS missed_today,
            ROUND(AVG(
                CASE
                    WHEN t.serving_started_at IS NOT NULL
                    THEN (julianday(t.serving_started_at) - julianday(t.created_at)) * 1440.0
                    WHEN t.called_at IS NOT NULL
                    THEN (julianday(t.called_at) - julianday(t.created_at)) * 1440.0
                    ELSE NULL
                END
            ), 1) AS avg_wait_mins
        FROM tokens t
        WHERE t.token_date = {date_expr} {svc_filter_sql}
        """,
        day_params + svc_params,
    ).fetchone()

    # Longest waiting customer (from active_queue_view)
    longest_wait_sql = """
        SELECT token_id, token_number, customer_name, service_name, waiting_minutes
        FROM active_queue_view
        WHERE status = 'WAITING'
    """
    longest_params = []
    if service_id:
        longest_wait_sql += " AND service_id = ?"
        longest_params.append(service_id)
    longest_wait_sql += " ORDER BY waiting_minutes DESC, created_at ASC LIMIT 1"
    longest_row = db.execute(longest_wait_sql, longest_params).fetchone()

    # Counter counts & Counter Intelligence
    counter_rows = [
        dict(r)
        for r in db.execute(
            """
            SELECT
                cpv.*,
                c.service_id,
                (
                    SELECT t.token_number
                    FROM tokens t
                    WHERE t.counter_id = cpv.counter_id
                      AND t.status IN ('CALLED', 'SERVING')
                    LIMIT 1
                ) AS current_token_number,
                (
                    SELECT t.status
                    FROM tokens t
                    WHERE t.counter_id = cpv.counter_id
                      AND t.status IN ('CALLED', 'SERVING')
                    LIMIT 1
                ) AS current_token_status
            FROM counter_performance_view cpv
            INNER JOIN counters c ON cpv.counter_id = c.counter_id
            ORDER BY cpv.counter_id ASC
            """
        ).fetchall()
    ]

    active_counters_list = [c for c in counter_rows if c["is_active"] == 1]
    busy_counters_cnt = sum(1 for c in active_counters_list if c["current_token_number"])
    idle_counters_cnt = len(active_counters_list) - busy_counters_cnt

    total_handled_all = sum(c["total_tokens_handled"] or 0 for c in active_counters_list) or 1
    for c in counter_rows:
        handled = c["total_tokens_handled"] or 0
        c["utilization_pct"] = round((handled / total_handled_all) * 100, 1) if c["is_active"] == 1 else 0.0
        c["operational_state"] = (
            "INACTIVE" if c["is_active"] != 1 else ("ACTIVE" if c["current_token_number"] else "IDLE")
        )

    # Workload imbalance detection & actionable recommendations
    recommendations = []
    workload_imbalance = False
    if active_counters_list:
        loads = [c["total_tokens_handled"] or 0 for c in active_counters_list]
        max_load = max(loads)
        min_load = min(loads)
        if max_load - min_load >= 3:
            workload_imbalance = True
            heaviest = max(active_counters_list, key=lambda x: x["total_tokens_handled"] or 0)
            lightest = min(active_counters_list, key=lambda x: x["total_tokens_handled"] or 0)
            recommendations.append(
                f"Workload imbalance detected: {heaviest['counter_name']} handled {heaviest['total_tokens_handled']} tokens vs {lightest['counter_name']} ({lightest['total_tokens_handled']}). Consider balancing queue routing."
            )
        unassigned_active = [c["counter_name"] for c in active_counters_list if not c["assigned_staff_id"]]
        if unassigned_active and (day_row["waiting_now"] or 0) > 0:
            recommendations.append(
                f"{', '.join(unassigned_active)} active with no staff assigned while {day_row['waiting_now']} customer(s) are waiting."
            )

    # 2. Staff Performance & Dynamic Leaderboard
    staff_rows = [
        dict(r)
        for r in db.execute(
            """
            SELECT
                u.user_id AS staff_id,
                u.full_name,
                c.counter_name AS assigned_counter,
                COUNT(DISTINCT CASE WHEN t.status = 'COMPLETED' THEN t.token_id END) AS customers_served,
                ROUND(AVG(
                    CASE
                        WHEN t.status = 'COMPLETED' AND t.serving_started_at IS NOT NULL AND t.completed_at IS NOT NULL
                        THEN (julianday(t.completed_at) - julianday(t.serving_started_at)) * 1440.0
                        ELSE NULL
                    END
                ), 1) AS avg_service_duration,
                ROUND(AVG(f.rating), 2) AS avg_rating,
                SUM(CASE WHEN t.status IN ('CALLED', 'SERVING') THEN 1 ELSE 0 END) AS active_now
            FROM users u
            LEFT JOIN staff_assignments sa ON u.user_id = sa.staff_id AND sa.is_active = 1
            LEFT JOIN counters c ON sa.counter_id = c.counter_id
            LEFT JOIN tokens t ON u.user_id = t.served_by_staff_id
            LEFT JOIN feedback f ON t.token_id = f.token_id
            WHERE u.role = 'STAFF' AND u.is_active = 1
            GROUP BY u.user_id, u.full_name, c.counter_name
            ORDER BY customers_served DESC, COALESCE(avg_rating, 0) DESC, u.full_name ASC
            """
        ).fetchall()
    ]
    for idx, s in enumerate(staff_rows, start=1):
        s["rank"] = idx
        if s["active_now"] and s["active_now"] > 0:
            s["availability"] = "SERVING"
        elif s["assigned_counter"]:
            s["availability"] = "AVAILABLE"
        else:
            s["availability"] = "UNASSIGNED"

    # 3. Satisfaction & Appointments
    satisfaction_row = db.execute(
        f"""
        SELECT ROUND(AVG(f.rating), 2) AS avg_rating, COUNT(*) AS feedback_count
        FROM feedback f
        WHERE 1 = 1 {'AND f.service_id = ?' if service_id else ''}
        """,
        svc_params,
    ).fetchone()

    appointments_row = db.execute(
        f"""
        SELECT
            COUNT(*) AS total_appointments,
            SUM(CASE WHEN status IN ('PENDING', 'CONFIRMED') THEN 1 ELSE 0 END) AS active_appointments,
            SUM(CASE WHEN appointment_date = {date_expr} AND status IN ('PENDING', 'CONFIRMED') THEN 1 ELSE 0 END) AS today_upcoming
        FROM appointments
        WHERE 1 = 1 {'AND service_id = ?' if service_id else ''}
        """,
        day_params + svc_params,
    ).fetchone()

    # 4. Daily Trend (last 7 days)
    daily_trends = [
        dict(r)
        for r in db.execute(
            """
            SELECT token_date, total_tokens, completed_tokens, cancelled_tokens
            FROM daily_token_summary
            ORDER BY token_date ASC
            LIMIT 7
            """
        ).fetchall()
    ]

    # 5. Service Distribution (from service_usage_view + actual avg duration)
    by_service = [
        dict(r)
        for r in db.execute(
            """
            SELECT
                suv.service_id,
                suv.service_name,
                suv.service_code,
                suv.estimated_duration_mins,
                suv.total_tokens,
                suv.waiting_count,
                suv.completed_count,
                COALESCE(suv.avg_wait_minutes, 0) AS avg_wait_minutes,
                COALESCE(suv.avg_rating, 0) AS avg_rating
            FROM service_usage_view suv
            WHERE suv.is_active = 1
            ORDER BY suv.total_tokens DESC
            """
        ).fetchall()
    ]
    most_requested = by_service[0]["service_name"] if by_service and by_service[0]["total_tokens"] > 0 else "None"

    # 6. Hourly Traffic & Avg Waiting Time by Hour
    hourly_where = []
    hourly_params = []
    if selected_date:
        hourly_where.append("t.token_date = ?")
        hourly_params.append(selected_date)
    if service_id:
        hourly_where.append("t.service_id = ?")
        hourly_params.append(service_id)
    hourly_where_sql = ("WHERE " + " AND ".join(hourly_where)) if hourly_where else ""

    peak_hours = [
        dict(r)
        for r in db.execute(
            f"""
            SELECT
                strftime('%H:00', t.created_at) AS hour_label,
                COUNT(*) AS token_count,
                ROUND(COALESCE(AVG(
                    CASE
                        WHEN t.serving_started_at IS NOT NULL
                        THEN (julianday(t.serving_started_at) - julianday(t.created_at)) * 1440.0
                        WHEN t.called_at IS NOT NULL
                        THEN (julianday(t.called_at) - julianday(t.created_at)) * 1440.0
                        ELSE NULL
                    END
                ), 0), 1) AS avg_wait_minutes
            FROM tokens t
            {hourly_where_sql}
            GROUP BY strftime('%H', t.created_at)
            ORDER BY strftime('%H', t.created_at) ASC
            """,
            hourly_params,
        ).fetchall()
    ]
    peak_hour_label = (
        max(peak_hours, key=lambda h: h["token_count"])["hour_label"] if peak_hours else "N/A"
    )

    # 7. Live Queue Snapshot with Queue Position
    live_sql = """
        SELECT token_id, token_number, customer_name, service_id, service_name,
               counter_name, status, created_at, waiting_minutes
        FROM active_queue_view
    """
    live_params = []
    if service_id:
        live_sql += " WHERE service_id = ?"
        live_params.append(service_id)
    live_sql += " ORDER BY CASE status WHEN 'SERVING' THEN 1 WHEN 'CALLED' THEN 2 ELSE 3 END, created_at ASC, token_id ASC LIMIT 12"
    live_queue = [dict(r) for r in db.execute(live_sql, live_params).fetchall()]

    waiting_pos = 1
    for item in live_queue:
        if item["status"] == "WAITING":
            item["queue_position"] = waiting_pos
            waiting_pos += 1
        else:
            item["queue_position"] = None

    my_active_tokens = []
    if user["role"] == "CUSTOMER":
        my_active_tokens = [
            dict(r)
            for r in db.execute(
                """
                SELECT token_id, token_number, service_name, counter_name, status, created_at, waiting_minutes
                FROM active_queue_view
                WHERE customer_id = ?
                """,
                (user["user_id"],),
            ).fetchall()
        ]

    return jsonify({
        "kpis": {
            "total_tokens_today": day_row["total_today"] or 0,
            "served_tokens_today": day_row["served_today"] or 0,
            "currently_waiting": day_row["waiting_now"] or 0,
            "currently_serving": day_row["serving_now"] or 0,
            "cancelled_today": day_row["cancelled_today"] or 0,
            "missed_tokens_today": day_row["missed_today"] or 0,
            "avg_waiting_time": day_row["avg_wait_mins"] if day_row["avg_wait_mins"] is not None else 0,
            "active_counters": len(active_counters_list),
            "busy_counters": busy_counters_cnt,
            "idle_counters": idle_counters_cnt,
            "longest_waiting": dict(longest_row) if longest_row else None,
            "most_requested_service": most_requested,
            "peak_hour": peak_hour_label,
            "avg_satisfaction": satisfaction_row["avg_rating"] if satisfaction_row["avg_rating"] is not None else 0,
            "feedback_count": satisfaction_row["feedback_count"] or 0,
            "total_appointments": appointments_row["total_appointments"] or 0,
            "active_appointments": appointments_row["active_appointments"] or 0,
            "today_upcoming_appointments": appointments_row["today_upcoming"] or 0,
        },
        "charts": {
            "daily_trends": daily_trends,
            "by_service": by_service,
            "peak_hours": peak_hours,
        },
        "live_queue": live_queue,
        "staff_performance": staff_rows,
        "counter_intelligence": {
            "counters": counter_rows,
            "workload_imbalance": workload_imbalance,
            "recommendations": recommendations,
        },
        "my_active_tokens": my_active_tokens,
    }), 200


@dashboard_bp.route("/api/settings", methods=["GET"])
@login_required
def get_settings():
    db = get_db()
    rows = db.execute(
        "SELECT setting_key, setting_value, description, updated_at FROM settings ORDER BY setting_key ASC"
    ).fetchall()
    return jsonify({"settings": [dict(r) for r in rows]}), 200


@dashboard_bp.route("/api/settings", methods=["PUT"])
@roles_required("ADMIN")
def update_settings():
    data = request.get_json(silent=True) or {}
    updates = data.get("settings")
    if not isinstance(updates, dict) or not updates:
        return jsonify({"error": "Invalid settings payload."}), 400

    db = get_db()
    with transaction(db):
        for key, value in updates.items():
            db.execute(
                """
                UPDATE settings
                SET setting_value = ?, updated_at = datetime('now', 'localtime')
                WHERE setting_key = ?
                """,
                (str(value).strip(), key),
            )
    return jsonify({"message": "Settings updated successfully."}), 200
