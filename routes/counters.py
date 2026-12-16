import sqlite3
from flask import Blueprint, jsonify, request
from database.db import get_db, transaction
from routes.auth_utils import login_required, roles_required

counters_bp = Blueprint("counters", __name__)


@counters_bp.route("/api/counters", methods=["GET"])
@login_required
def list_counters():
    db = get_db()
    rows = db.execute(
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

    staff_list = [
        dict(r)
        for r in db.execute(
            """
            SELECT u.user_id, u.full_name, u.email, sa.counter_id AS assigned_counter_id
            FROM users u
            LEFT JOIN staff_assignments sa ON u.user_id = sa.staff_id AND sa.is_active = 1
            WHERE u.role = 'STAFF' AND u.is_active = 1
            ORDER BY u.full_name ASC
            """
        ).fetchall()
    ]
    return jsonify({"counters": [dict(r) for r in rows], "staff": staff_list}), 200


@counters_bp.route("/api/counters", methods=["POST"])
@roles_required("ADMIN")
def create_counter():
    data = request.get_json(silent=True) or {}
    name = (data.get("counter_name") or "").strip()
    location = (data.get("location_label") or "Main Hall").strip()
    service_id = data.get("service_id") or None

    if len(name) < 2:
        return jsonify({"error": "Counter name is required."}), 400

    db = get_db()
    try:
        with transaction(db):
            cur = db.execute(
                """
                INSERT INTO counters (counter_name, location_label, service_id, is_active)
                VALUES (?, ?, ?, 1)
                """,
                (name, location, int(service_id) if service_id else None),
            )
            counter_id = cur.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"error": "Counter name already exists or invalid service."}), 409

    row = db.execute("SELECT * FROM counters WHERE counter_id = ?", (counter_id,)).fetchone()
    return jsonify({"message": "Counter created.", "counter": dict(row)}), 201


@counters_bp.route("/api/counters/<int:counter_id>", methods=["PUT"])
@roles_required("ADMIN")
def update_counter(counter_id):
    db = get_db()
    existing = db.execute("SELECT * FROM counters WHERE counter_id = ?", (counter_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Counter not found."}), 404

    data = request.get_json(silent=True) or {}
    name = (data.get("counter_name") or existing["counter_name"]).strip()
    location = (data.get("location_label") if "location_label" in data else existing["location_label"])
    service_id = data.get("service_id", existing["service_id"])
    is_active = int(data.get("is_active", existing["is_active"]))

    if is_active not in (0, 1):
        return jsonify({"error": "is_active must be 0 or 1."}), 400

    try:
        with transaction(db):
            db.execute(
                """
                UPDATE counters
                SET counter_name = ?, location_label = ?, service_id = ?, is_active = ?
                WHERE counter_id = ?
                """,
                (name, location, int(service_id) if service_id else None, is_active, counter_id),
            )
            if is_active == 0:
                db.execute(
                    "UPDATE staff_assignments SET is_active = 0 WHERE counter_id = ? AND is_active = 1",
                    (counter_id,),
                )
    except sqlite3.IntegrityError:
        return jsonify({"error": "Counter name already exists."}), 409

    return jsonify({"message": "Counter updated."}), 200


@counters_bp.route("/api/counters/<int:counter_id>/assign", methods=["POST"])
@roles_required("ADMIN")
def assign_staff(counter_id):
    data = request.get_json(silent=True) or {}
    staff_id = data.get("staff_id")
    if not staff_id:
        return jsonify({"error": "staff_id is required."}), 400

    db = get_db()
    counter = db.execute("SELECT * FROM counters WHERE counter_id = ? AND is_active = 1", (counter_id,)).fetchone()
    if not counter:
        return jsonify({"error": "Active counter not found."}), 404

    staff = db.execute(
        "SELECT * FROM users WHERE user_id = ? AND role = 'STAFF' AND is_active = 1",
        (int(staff_id),),
    ).fetchone()
    if not staff:
        return jsonify({"error": "Active staff member not found."}), 404

    with transaction(db):
        # Deactivate any existing active assignment for this counter or this staff member
        db.execute(
            "UPDATE staff_assignments SET is_active = 0 WHERE counter_id = ? AND is_active = 1",
            (counter_id,),
        )
        db.execute(
            "UPDATE staff_assignments SET is_active = 0 WHERE staff_id = ? AND is_active = 1",
            (int(staff_id),),
        )
        db.execute(
            """
            INSERT INTO staff_assignments (staff_id, counter_id, assigned_date, is_active)
            VALUES (?, ?, date('now', 'localtime'), 1)
            """,
            (int(staff_id), counter_id),
        )

    return jsonify({"message": f"{staff['full_name']} assigned to {counter['counter_name']}."}), 200


@counters_bp.route("/api/counters/<int:counter_id>/unassign", methods=["POST"])
@roles_required("ADMIN")
def unassign_staff(counter_id):
    db = get_db()
    with transaction(db):
        db.execute(
            "UPDATE staff_assignments SET is_active = 0 WHERE counter_id = ? AND is_active = 1",
            (counter_id,),
        )
    return jsonify({"message": "Staff unassigned from counter."}), 200
