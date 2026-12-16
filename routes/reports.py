from flask import Blueprint, jsonify
from database.db import get_db
from routes.auth_utils import roles_required

reports_bp = Blueprint("reports", __name__)


@reports_bp.route("/api/reports", methods=["GET"])
@roles_required("ADMIN", "STAFF")
def get_reports():
    db = get_db()

    summary = db.execute(
        """
        SELECT
            COUNT(*) AS total_tokens_all_time,
            SUM(CASE WHEN token_date = date('now', 'localtime') THEN 1 ELSE 0 END) AS total_today,
            SUM(CASE WHEN status = 'COMPLETED' THEN 1 ELSE 0 END) AS total_completed,
            SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END) AS total_cancelled,
            SUM(CASE WHEN status = 'WAITING' THEN 1 ELSE 0 END) AS currently_waiting,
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
        """
    ).fetchone()

    satisfaction = db.execute(
        "SELECT ROUND(AVG(rating), 2) AS avg_rating, COUNT(*) AS total_reviews FROM feedback"
    ).fetchone()

    daily_stats = [
        dict(r)
        for r in db.execute(
            """
            SELECT token_date, total_tokens, completed_tokens, cancelled_tokens,
                   no_show_tokens, COALESCE(avg_wait_minutes, 0) AS avg_wait_minutes
            FROM daily_token_summary
            ORDER BY token_date ASC
            LIMIT 14
            """
        ).fetchall()
    ]

    weekly_stats = [
        dict(r)
        for r in db.execute(
            """
            SELECT
                strftime('%Y-W%W', token_date) AS week_label,
                COUNT(*) AS total_tokens,
                SUM(CASE WHEN status = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_tokens,
                SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_tokens
            FROM tokens
            GROUP BY strftime('%Y-W%W', token_date)
            ORDER BY week_label DESC
            LIMIT 8
            """
        ).fetchall()
    ]

    service_stats = [
        dict(r)
        for r in db.execute(
            """
            SELECT service_name, service_code, total_tokens, waiting_count,
                   completed_count, COALESCE(avg_wait_minutes, 0) AS avg_wait_minutes,
                   COALESCE(avg_rating, 0) AS avg_rating
            FROM service_usage_view
            ORDER BY total_tokens DESC
            """
        ).fetchall()
    ]

    counter_stats = [
        dict(r)
        for r in db.execute(
            """
            SELECT counter_name, COALESCE(assigned_staff_name, 'Unassigned') AS staff_name,
                   total_tokens_handled, completed_tokens,
                   COALESCE(avg_service_minutes, 0) AS avg_service_minutes
            FROM counter_performance_view
            ORDER BY completed_tokens DESC, counter_name ASC
            """
        ).fetchall()
    ]

    # Peak hours by weekday (0=Sun .. 6=Sat) and hour for heatmap grid
    peak_heatmap = [
        dict(r)
        for r in db.execute(
            """
            SELECT
                CAST(strftime('%w', created_at) AS INTEGER) AS weekday_num,
                CAST(strftime('%H', created_at) AS INTEGER) AS hour_num,
                COUNT(*) AS token_count
            FROM tokens
            GROUP BY weekday_num, hour_num
            ORDER BY weekday_num, hour_num
            """
        ).fetchall()
    ]

    return jsonify({
        "summary": {
            "total_tokens_all_time": summary["total_tokens_all_time"] or 0,
            "total_today": summary["total_today"] or 0,
            "total_completed": summary["total_completed"] or 0,
            "total_cancelled": summary["total_cancelled"] or 0,
            "currently_waiting": summary["currently_waiting"] or 0,
            "avg_wait_minutes": summary["avg_wait_minutes"] or 0,
            "avg_rating": satisfaction["avg_rating"] or 0,
            "total_reviews": satisfaction["total_reviews"] or 0,
        },
        "daily_stats": daily_stats,
        "weekly_stats": weekly_stats,
        "service_stats": service_stats,
        "counter_stats": counter_stats,
        "peak_heatmap": peak_heatmap,
    }), 200
