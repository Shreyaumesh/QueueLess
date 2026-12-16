import sqlite3
from flask import Blueprint, jsonify, request
from database.db import get_db, transaction
from routes.auth_utils import login_required, roles_required

services_bp = Blueprint("services", __name__)


@services_bp.route("/api/services", methods=["GET"])
@login_required
def list_services():
    active_only = request.args.get("active_only") == "1"
    db = get_db()
    query = """
        SELECT
            suv.service_id,
            suv.service_name,
            suv.service_code,
            s.description,
            suv.estimated_duration_mins,
            suv.is_active,
            suv.total_tokens,
            suv.waiting_count,
            suv.completed_count,
            COALESCE(suv.avg_wait_minutes, 0) AS avg_wait_minutes,
            suv.avg_rating,
            suv.feedback_count
        FROM service_usage_view suv
        INNER JOIN services s ON suv.service_id = s.service_id
    """
    if active_only:
        query += " WHERE suv.is_active = 1"
    query += " ORDER BY suv.service_id ASC"
    rows = db.execute(query).fetchall()
    return jsonify({"services": [dict(r) for r in rows]}), 200


@services_bp.route("/api/services", methods=["POST"])
@roles_required("ADMIN")
def create_service():
    data = request.get_json(silent=True) or {}
    name = (data.get("service_name") or "").strip()
    code = (data.get("service_code") or "").strip().upper()
    desc = (data.get("description") or "").strip() or None
    try:
        duration = int(data.get("estimated_duration_mins") or 10)
    except (TypeError, ValueError):
        return jsonify({"error": "Estimated duration must be a positive integer."}), 400

    if len(name) < 2:
        return jsonify({"error": "Service name is required."}), 400
    if not (2 <= len(code) <= 5) or not code.isalnum():
        return jsonify({"error": "Service code must be 2 to 5 alphanumeric characters."}), 400
    if duration <= 0:
        return jsonify({"error": "Duration must be greater than 0."}), 400

    db = get_db()
    try:
        with transaction(db):
            cur = db.execute(
                """
                INSERT INTO services (service_name, service_code, description, estimated_duration_mins, is_active)
                VALUES (?, ?, ?, ?, 1)
                """,
                (name, code, desc, duration),
            )
            service_id = cur.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"error": "Service name or code already exists."}), 409

    row = db.execute("SELECT * FROM services WHERE service_id = ?", (service_id,)).fetchone()
    return jsonify({"message": "Service created.", "service": dict(row)}), 201


@services_bp.route("/api/services/<int:service_id>", methods=["PUT"])
@roles_required("ADMIN")
def update_service(service_id):
    db = get_db()
    existing = db.execute("SELECT * FROM services WHERE service_id = ?", (service_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Service not found."}), 404

    data = request.get_json(silent=True) or {}
    name = (data.get("service_name") or existing["service_name"]).strip()
    code = (data.get("service_code") or existing["service_code"]).strip().upper()
    desc = data.get("description") if "description" in data else existing["description"]
    if desc is not None:
        desc = desc.strip() or None
    try:
        duration = int(data.get("estimated_duration_mins", existing["estimated_duration_mins"]))
        is_active = int(data.get("is_active", existing["is_active"]))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid numeric input."}), 400

    if duration <= 0 or is_active not in (0, 1):
        return jsonify({"error": "Invalid duration or active flag."}), 400

    try:
        with transaction(db):
            db.execute(
                """
                UPDATE services
                SET service_name = ?, service_code = ?, description = ?,
                    estimated_duration_mins = ?, is_active = ?
                WHERE service_id = ?
                """,
                (name, code, desc, duration, is_active, service_id),
            )
    except sqlite3.IntegrityError:
        return jsonify({"error": "Service name or code conflicts with another service."}), 409

    row = db.execute("SELECT * FROM services WHERE service_id = ?", (service_id,)).fetchone()
    return jsonify({"message": "Service updated.", "service": dict(row)}), 200


@services_bp.route("/api/services/<int:service_id>", methods=["DELETE"])
@roles_required("ADMIN")
def delete_or_deactivate_service(service_id):
    db = get_db()
    existing = db.execute("SELECT * FROM services WHERE service_id = ?", (service_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Service not found."}), 404

    # Check if referenced by tokens or appointments
    token_cnt = db.execute("SELECT COUNT(*) FROM tokens WHERE service_id = ?", (service_id,)).fetchone()[0]
    appt_cnt = db.execute("SELECT COUNT(*) FROM appointments WHERE service_id = ?", (service_id,)).fetchone()[0]

    with transaction(db):
        if token_cnt > 0 or appt_cnt > 0:
            db.execute("UPDATE services SET is_active = 0 WHERE service_id = ?", (service_id,))
            return jsonify({
                "message": "Service has historical records, so it was deactivated instead of deleted."
            }), 200
        db.execute("DELETE FROM services WHERE service_id = ?", (service_id,))
    return jsonify({"message": "Service deleted permanently."}), 200
