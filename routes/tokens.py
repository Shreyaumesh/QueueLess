import sqlite3
from flask import Blueprint, jsonify, request
from database.db import get_db, transaction
from routes.auth_utils import create_notification, current_user, login_required
from services.optimization import estimate_queue_wait, recalculate_waiting_queue

tokens_bp = Blueprint("tokens", __name__)

VALID_TRANSITIONS = {
    "WAITING": {"CALLED", "CANCELLED"},
    "CALLED": {"SERVING", "SKIPPED", "NO_SHOW", "CANCELLED"},
    "SERVING": {"COMPLETED", "SKIPPED", "NO_SHOW"},
    "SKIPPED": {"CALLED", "CANCELLED", "NO_SHOW"},
    "COMPLETED": set(),
    "CANCELLED": set(),
    "NO_SHOW": set(),
}


def _compute_queue_position(db, token_row):
    """Return 1-based priority-aware queue position and capacity-simulated wait in minutes."""
    if token_row["status"] != "WAITING":
        return None, 0
    prio = int(token_row.get("priority_level") or 0)
    ahead = db.execute(
        """
        SELECT COUNT(*) AS cnt
        FROM tokens
        WHERE status = 'WAITING'
          AND token_date = ?
          AND (
              priority_level > ?
              OR (priority_level = ? AND (created_at < ? OR (created_at = ? AND token_id < ?)))
          )
        """,
        (
            token_row["token_date"],
            prio,
            prio,
            token_row["created_at"],
            token_row["created_at"],
            token_row["token_id"],
        ),
    ).fetchone()["cnt"]
    position = ahead + 1
    est = estimate_queue_wait(db, token_row["service_id"], target_token_id=token_row["token_id"])
    estimated_wait = est["predicted_wait_mins"] if est and est["predicted_wait_mins"] is not None else 0
    return position, estimated_wait


@tokens_bp.route("/api/tokens", methods=["GET"])
@login_required
def list_tokens():
    user = current_user()
    status = (request.args.get("status") or "").strip().upper()
    service_id = request.args.get("service_id")
    token_date = (request.args.get("date") or "").strip()
    search = (request.args.get("search") or "").strip()

    query = """
        SELECT
            t.token_id,
            t.token_number,
            t.token_date,
            t.daily_seq,
            t.customer_id,
            u.full_name AS customer_name,
            t.service_id,
            s.service_name,
            s.service_code,
            s.estimated_duration_mins,
            t.counter_id,
            c.counter_name,
            t.served_by_staff_id,
            st.full_name AS staff_name,
            t.status,
            t.notes,
            t.created_at,
            t.called_at,
            t.serving_started_at,
            t.completed_at,
            ROUND((julianday(COALESCE(t.serving_started_at, t.called_at, datetime('now', 'localtime'))) - julianday(t.created_at)) * 1440.0, 1) AS waiting_minutes
        FROM tokens t
        INNER JOIN users u ON t.customer_id = u.user_id
        INNER JOIN services s ON t.service_id = s.service_id
        LEFT JOIN counters c ON t.counter_id = c.counter_id
        LEFT JOIN users st ON t.served_by_staff_id = st.user_id
        WHERE 1 = 1
    """
    params = []

    if user["role"] == "CUSTOMER":
        query += " AND t.customer_id = ?"
        params.append(user["user_id"])

    if status and status != "ALL":
        query += " AND t.status = ?"
        params.append(status)

    if service_id:
        query += " AND t.service_id = ?"
        params.append(int(service_id))

    if token_date:
        query += " AND t.token_date = ?"
        params.append(token_date)

    if search:
        query += " AND (t.token_number LIKE ? OR u.full_name LIKE ? OR s.service_name LIKE ?)"
        like = f"%{search}%"
        params.extend([like, like, like])

    query += " ORDER BY t.token_date DESC, t.created_at DESC, t.token_id DESC"
    db = get_db()
    rows = db.execute(query, params).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        if d["status"] == "WAITING":
            pos, est = _compute_queue_position(db, d)
            d["queue_position"] = pos
            d["estimated_wait_mins"] = est
        else:
            d["queue_position"] = None
            d["estimated_wait_mins"] = 0
        result.append(d)

    return jsonify({"tokens": result}), 200


@tokens_bp.route("/api/tokens", methods=["POST"])
@login_required
def generate_token():
    user = current_user()
    data = request.get_json(silent=True) or {}
    service_id = data.get("service_id")
    notes = (data.get("notes") or "").strip() or None
    try:
        priority_level = int(data.get("priority_level") or 0)
    except (TypeError, ValueError):
        priority_level = 0
    if priority_level not in (0, 1, 2):
        priority_level = 0
    if user["role"] == "CUSTOMER" and priority_level == 2:
        priority_level = 1  # Only staff/admin can issue Urgent (2); customers may select Normal (0) or Senior (1)

    if not service_id:
        return jsonify({"error": "Please select a service."}), 400

    # Admin can optionally generate a token on behalf of a specific customer
    customer_id = user["user_id"]
    if user["role"] in ("ADMIN", "STAFF") and data.get("customer_id"):
        customer_id = int(data["customer_id"])

    db = get_db()
    service = db.execute(
        "SELECT * FROM services WHERE service_id = ? AND is_active = 1",
        (int(service_id),),
    ).fetchone()
    if not service:
        return jsonify({"error": "Selected service is not available."}), 404

    customer = db.execute(
        "SELECT user_id, full_name FROM users WHERE user_id = ? AND is_active = 1",
        (customer_id,),
    ).fetchone()
    if not customer:
        return jsonify({"error": "Customer account not found."}), 404

    # Prevent duplicate active token for the same customer and service today
    dup = db.execute(
        """
        SELECT token_number FROM tokens
        WHERE customer_id = ?
          AND service_id = ?
          AND token_date = date('now', 'localtime')
          AND status IN ('WAITING', 'CALLED', 'SERVING')
        """,
        (customer_id, int(service_id)),
    ).fetchone()
    if dup:
        return jsonify({
            "error": f"You already have an active token ({dup['token_number']}) for {service['service_name']}."
        }), 409

    # Enforce max active tokens setting
    max_row = db.execute(
        "SELECT setting_value FROM settings WHERE setting_key = 'max_active_tokens_user'"
    ).fetchone()
    max_tokens = int(max_row["setting_value"]) if max_row else 3
    active_cnt = db.execute(
        """
        SELECT COUNT(*) FROM tokens
        WHERE customer_id = ?
          AND token_date = date('now', 'localtime')
          AND status IN ('WAITING', 'CALLED', 'SERVING')
        """,
        (customer_id,),
    ).fetchone()[0]
    if active_cnt >= max_tokens:
        return jsonify({
            "error": f"Maximum limit of {max_tokens} active tokens reached for today."
        }), 400

    try:
        with transaction(db):
            # Compute next daily sequence for this date and service prefix
            seq_row = db.execute(
                """
                SELECT COALESCE(MAX(daily_seq), 0) AS max_seq
                FROM tokens
                WHERE token_date = date('now', 'localtime')
                """
            ).fetchone()
            daily_seq = seq_row["max_seq"] + 1

            svc_count_row = db.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM tokens
                WHERE token_date = date('now', 'localtime') AND service_id = ?
                """,
                (int(service_id),),
            ).fetchone()
            svc_seq = svc_count_row["cnt"] + 1
            token_number = f"{service['service_code']}-{svc_seq:03d}"

            est_new = estimate_queue_wait(db, int(service_id))
            est_wait_val = est_new["predicted_wait_mins"] if est_new and est_new["predicted_wait_mins"] is not None else service["estimated_duration_mins"]

            cursor = db.execute(
                """
                INSERT INTO tokens (
                    token_number, token_date, daily_seq, customer_id, service_id, status, priority_level, estimated_wait_mins, notes
                )
                VALUES (?, date('now', 'localtime'), ?, ?, ?, 'WAITING', ?, ?, ?)
                """,
                (token_number, daily_seq, customer_id, int(service_id), priority_level, est_wait_val, notes),
            )
            token_id = cursor.lastrowid

            create_notification(
                db,
                customer_id,
                f"Token {token_number} Generated",
                f"Your token {token_number} for {service['service_name']} is in the waiting queue (Est. wait: ~{est_wait_val} min).",
                "TOKEN_GENERATED",
                related_token_id=token_id,
            )
            recalculate_waiting_queue(db, int(service_id), notify_approaching=False)
    except sqlite3.IntegrityError as exc:
        return jsonify({"error": f"Could not generate token: {exc}"}), 409

    created = db.execute(
        """
        SELECT t.*, s.service_name, s.service_code, u.full_name AS customer_name
        FROM tokens t
        INNER JOIN services s ON t.service_id = s.service_id
        INNER JOIN users u ON t.customer_id = u.user_id
        WHERE t.token_id = ?
        """,
        (token_id,),
    ).fetchone()
    d = dict(created)
    pos, est = _compute_queue_position(db, d)
    d["queue_position"] = pos
    d["estimated_wait_mins"] = est

    return jsonify({"message": f"Token {token_number} generated.", "token": d}), 201


@tokens_bp.route("/api/tokens/<int:token_id>", methods=["GET"])
@login_required
def get_token_detail(token_id):
    user = current_user()
    db = get_db()
    row = db.execute(
        """
        SELECT t.*, s.service_name, s.service_code, u.full_name AS customer_name,
               c.counter_name, st.full_name AS staff_name
        FROM tokens t
        INNER JOIN services s ON t.service_id = s.service_id
        INNER JOIN users u ON t.customer_id = u.user_id
        LEFT JOIN counters c ON t.counter_id = c.counter_id
        LEFT JOIN users st ON t.served_by_staff_id = st.user_id
        WHERE t.token_id = ?
        """,
        (token_id,),
    ).fetchone()
    if not row:
        return jsonify({"error": "Token not found."}), 404
    if user["role"] == "CUSTOMER" and row["customer_id"] != user["user_id"]:
        return jsonify({"error": "Forbidden."}), 403

    history = [
        dict(h)
        for h in db.execute(
            """
            SELECT qh.*, u.full_name AS changed_by_name, c.counter_name
            FROM queue_history qh
            LEFT JOIN users u ON qh.changed_by_user_id = u.user_id
            LEFT JOIN counters c ON qh.counter_id = c.counter_id
            WHERE qh.token_id = ?
            ORDER BY qh.history_id ASC
            """,
            (token_id,),
        ).fetchall()
    ]
    d = dict(row)
    pos, est = _compute_queue_position(db, d)
    d["queue_position"] = pos
    d["estimated_wait_mins"] = est
    return jsonify({"token": d, "history": history}), 200


@tokens_bp.route("/api/tokens/<int:token_id>/status", methods=["PUT"])
@login_required
def update_token_status(token_id):
    user = current_user()
    data = request.get_json(silent=True) or {}
    new_status = (data.get("status") or "").strip().upper()
    counter_id = data.get("counter_id")

    if not new_status:
        return jsonify({"error": "Target status is required."}), 400

    db = get_db()
    token = db.execute(
        """
        SELECT t.*, s.service_name
        FROM tokens t
        INNER JOIN services s ON t.service_id = s.service_id
        WHERE t.token_id = ?
        """,
        (token_id,),
    ).fetchone()
    if not token:
        return jsonify({"error": "Token not found."}), 404

    old_status = token["status"]

    # Role-based access control
    if user["role"] == "CUSTOMER":
        if token["customer_id"] != user["user_id"]:
            return jsonify({"error": "Forbidden: you can only cancel your own tokens."}), 403
        if new_status != "CANCELLED":
            return jsonify({"error": "Forbidden: customers can only cancel tokens."}), 403
        if old_status not in ("WAITING", "CALLED"):
            return jsonify({"error": "Only waiting or called tokens can be cancelled."}), 400

    if new_status not in VALID_TRANSITIONS.get(old_status, set()):
        return jsonify({
            "error": f"Invalid status transition from {old_status} to {new_status}."
        }), 400

    # Determine counter_id and staff_id for operational transitions
    assigned_counter_id = token["counter_id"]
    staff_id = token["served_by_staff_id"]
    if user["role"] in ("STAFF", "ADMIN"):
        if counter_id:
            assigned_counter_id = int(counter_id)
        elif not assigned_counter_id and user["role"] == "STAFF":
            sa = db.execute(
                "SELECT counter_id FROM staff_assignments WHERE staff_id = ? AND is_active = 1",
                (user["user_id"],),
            ).fetchone()
            if sa:
                assigned_counter_id = sa["counter_id"]

        if new_status in ("CALLED", "SERVING"):
            if not assigned_counter_id:
                return jsonify({"error": "A counter must be assigned before calling or serving a token."}), 400
            staff_id = user["user_id"]

    try:
        with transaction(db):
            db.execute(
                """
                UPDATE tokens
                SET status = ?,
                    counter_id = ?,
                    served_by_staff_id = ?
                WHERE token_id = ?
                """,
                (new_status, assigned_counter_id, staff_id, token_id),
            )

            if new_status == "CALLED":
                c_row = db.execute("SELECT counter_name FROM counters WHERE counter_id = ?", (assigned_counter_id,)).fetchone()
                c_name = c_row["counter_name"] if c_row else "Assigned Counter"
                create_notification(
                    db,
                    token["customer_id"],
                    f"Token {token['token_number']} Called",
                    f"Please proceed to {c_name} for {token['service_name']}.",
                    "TOKEN_CALLED",
                    related_token_id=token_id,
                )
            elif new_status == "COMPLETED":
                create_notification(
                    db,
                    token["customer_id"],
                    f"Service Completed ({token['token_number']})",
                    f"Your {token['service_name']} service is complete. You can now submit feedback.",
                    "SERVICE_COMPLETED",
                    related_token_id=token_id,
                )
            if new_status in ("COMPLETED", "SKIPPED", "CANCELLED", "NO_SHOW"):
                recalculate_waiting_queue(db, token["service_id"], notify_approaching=True)
    except sqlite3.IntegrityError:
        return jsonify({
            "error": "Counter is already serving or calling another token. Complete or skip the current token first."
        }), 409

    return jsonify({"message": f"Token {token['token_number']} updated to {new_status}."}), 200
