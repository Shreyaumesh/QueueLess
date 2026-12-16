import sqlite3
from flask import Blueprint, jsonify, render_template, request
from database.db import get_db, transaction
from routes.auth_utils import create_notification, current_user, login_required, roles_required
from services.optimization import estimate_queue_wait, recalculate_waiting_queue

queue_bp = Blueprint("queue", __name__)


@queue_bp.route("/display")
def public_display_page():
    return render_template("display.html")


@queue_bp.route("/track")
def track_token_page():
    return render_template("track.html", active_page="track")


@queue_bp.route("/api/queue/display", methods=["GET"])
def public_display_data():
    """Anonymized public waiting-room display board data (no private customer info)."""
    db = get_db()
    counters = [
        dict(r)
        for r in db.execute(
            """
            SELECT c.counter_id, c.counter_name, s.service_name,
                   t.token_number AS active_token_number, t.status AS active_token_status
            FROM counters c
            LEFT JOIN services s ON c.service_id = s.service_id
            LEFT JOIN tokens t ON c.counter_id = t.counter_id AND t.status IN ('CALLED', 'SERVING')
            WHERE c.is_active = 1
            ORDER BY c.counter_id ASC
            """
        ).fetchall()
    ]
    waiting = [
        dict(r)
        for r in db.execute(
            """
            SELECT t.token_number, s.service_name, t.priority_level, t.estimated_wait_mins
            FROM tokens t
            INNER JOIN services s ON t.service_id = s.service_id
            WHERE t.token_date = date('now', 'localtime') AND t.status = 'WAITING'
            ORDER BY t.priority_level DESC, t.created_at ASC, t.token_id ASC
            LIMIT 12
            """
        ).fetchall()
    ]
    return jsonify({"counters": counters, "waiting": waiting}), 200


@queue_bp.route("/api/queue/track", methods=["GET"])
def api_track_token():
    """Live token tracking endpoint by ?token=GC-001 or current user's active token."""
    token_num = (request.args.get("token") or "").strip().upper()
    user = current_user()
    db = get_db()

    row = None
    if token_num:
        row = db.execute(
            """
            SELECT t.token_id, t.token_number, t.token_date, t.status, t.priority_level,
                   t.service_id, s.service_name, c.counter_name,
                   t.created_at, t.called_at, t.serving_started_at, t.completed_at
            FROM tokens t
            INNER JOIN services s ON t.service_id = s.service_id
            LEFT JOIN counters c ON t.counter_id = c.counter_id
            WHERE t.token_number = ? AND t.token_date = date('now', 'localtime')
            LIMIT 1
            """,
            (token_num,),
        ).fetchone()
    elif user:
        row = db.execute(
            """
            SELECT t.token_id, t.token_number, t.token_date, t.status, t.priority_level,
                   t.service_id, s.service_name, c.counter_name,
                   t.created_at, t.called_at, t.serving_started_at, t.completed_at
            FROM tokens t
            INNER JOIN services s ON t.service_id = s.service_id
            LEFT JOIN counters c ON t.counter_id = c.counter_id
            WHERE t.customer_id = ? AND t.status IN ('WAITING', 'CALLED', 'SERVING')
            ORDER BY t.created_at DESC
            LIMIT 1
            """,
            (user["user_id"],),
        ).fetchone()

    if not row:
        return jsonify({"token": None}), 200

    td = dict(row)
    est = estimate_queue_wait(db, td["service_id"], target_token_id=td["token_id"]) if td["status"] == "WAITING" else None
    serving_now = [
        dict(r)
        for r in db.execute(
            """
            SELECT t.token_number, c.counter_name, t.status
            FROM tokens t
            LEFT JOIN counters c ON t.counter_id = c.counter_id
            WHERE t.status IN ('CALLED', 'SERVING') AND t.token_date = date('now', 'localtime')
            ORDER BY t.called_at DESC
            """
        ).fetchall()
    ]
    return jsonify({"token": td, "estimate": est, "currently_serving": serving_now}), 200


@queue_bp.route("/api/queue", methods=["GET"])
@login_required
def get_live_queue():
    user = current_user()
    db = get_db()

    queue_rows = [
        dict(r)
        for r in db.execute(
            """
            SELECT *
            FROM active_queue_view
            ORDER BY
                CASE status WHEN 'SERVING' THEN 1 WHEN 'CALLED' THEN 2 ELSE 3 END,
                priority_level DESC,
                created_at ASC,
                token_id ASC
            """
        ).fetchall()
    ]

    counters = [
        dict(r)
        for r in db.execute(
            """
            SELECT
                c.counter_id,
                c.counter_name,
                c.location_label,
                c.service_id,
                s.service_name AS primary_service,
                c.is_active,
                u.user_id AS assigned_staff_id,
                u.full_name AS assigned_staff_name,
                t.token_id AS active_token_id,
                t.token_number AS active_token_number,
                t.status AS active_token_status,
                cu.full_name AS active_customer_name
            FROM counters c
            LEFT JOIN services s ON c.service_id = s.service_id
            LEFT JOIN staff_assignments sa ON c.counter_id = sa.counter_id AND sa.is_active = 1
            LEFT JOIN users u ON sa.staff_id = u.user_id
            LEFT JOIN tokens t ON c.counter_id = t.counter_id AND t.status IN ('CALLED', 'SERVING')
            LEFT JOIN users cu ON t.customer_id = cu.user_id
            WHERE c.is_active = 1
            ORDER BY c.counter_id ASC
            """
        ).fetchall()
    ]

    my_counter = None
    if user["role"] == "STAFF":
        sa = db.execute(
            """
            SELECT c.counter_id, c.counter_name, c.service_id
            FROM staff_assignments sa
            INNER JOIN counters c ON sa.counter_id = c.counter_id
            WHERE sa.staff_id = ? AND sa.is_active = 1
            """,
            (user["user_id"],),
        ).fetchone()
        if sa:
            my_counter = dict(sa)

    return jsonify({
        "queue": queue_rows,
        "counters": counters,
        "my_counter": my_counter,
    }), 200


@queue_bp.route("/api/queue/call-next", methods=["POST"])
@roles_required("ADMIN", "STAFF")
def call_next_token():
    user = current_user()
    data = request.get_json(silent=True) or {}
    counter_id = data.get("counter_id")
    db = get_db()

    if not counter_id and user["role"] == "STAFF":
        sa = db.execute(
            "SELECT counter_id FROM staff_assignments WHERE staff_id = ? AND is_active = 1",
            (user["user_id"],),
        ).fetchone()
        if sa:
            counter_id = sa["counter_id"]

    if not counter_id:
        return jsonify({"error": "No active counter selected or assigned to you."}), 400

    counter = db.execute(
        "SELECT * FROM counters WHERE counter_id = ? AND is_active = 1",
        (int(counter_id),),
    ).fetchone()
    if not counter:
        return jsonify({"error": "Active counter not found."}), 404

    busy = db.execute(
        "SELECT token_number FROM tokens WHERE counter_id = ? AND status IN ('CALLED', 'SERVING')",
        (counter["counter_id"],),
    ).fetchone()
    if busy:
        return jsonify({
            "error": f"{counter['counter_name']} is currently handling token {busy['token_number']}."
        }), 409

    # Priority-aware selection: Urgent (2) > Senior (1) > Normal (0), then FIFO
    next_token = None
    if counter["service_id"]:
        next_token = db.execute(
            """
            SELECT t.*, s.service_name
            FROM tokens t
            INNER JOIN services s ON t.service_id = s.service_id
            WHERE t.status = 'WAITING' AND t.service_id = ?
            ORDER BY t.priority_level DESC, t.created_at ASC, t.token_id ASC
            LIMIT 1
            """,
            (counter["service_id"],),
        ).fetchone()

    if not next_token:
        next_token = db.execute(
            """
            SELECT t.*, s.service_name
            FROM tokens t
            INNER JOIN services s ON t.service_id = s.service_id
            WHERE t.status = 'WAITING'
            ORDER BY t.priority_level DESC, t.created_at ASC, t.token_id ASC
            LIMIT 1
            """
        ).fetchone()

    if not next_token:
        return jsonify({"error": "No waiting tokens in the queue."}), 404

    try:
        with transaction(db, immediate=True):
            db.execute(
                """
                UPDATE tokens
                SET status = 'CALLED',
                    counter_id = ?,
                    served_by_staff_id = ?
                WHERE token_id = ?
                """,
                (counter["counter_id"], user["user_id"], next_token["token_id"]),
            )
            create_notification(
                db,
                next_token["customer_id"],
                f"Token {next_token['token_number']} Called",
                f"Please proceed to {counter['counter_name']} for {next_token['service_name']}.",
                "TOKEN_CALLED",
                related_token_id=next_token["token_id"],
            )
            recalculate_waiting_queue(db, next_token["service_id"], notify_approaching=True)
    except sqlite3.IntegrityError:
        return jsonify({"error": "Counter already became busy. Please refresh."}), 409

    return jsonify({
        "message": f"Called token {next_token['token_number']} to {counter['counter_name']}.",
        "token_id": next_token["token_id"],
        "token_number": next_token["token_number"],
        "counter_name": counter["counter_name"],
    }), 200
