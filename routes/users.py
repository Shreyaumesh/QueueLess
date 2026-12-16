import sqlite3
from flask import Blueprint, jsonify, request
from werkzeug.security import generate_password_hash
from database.db import get_db, transaction
from routes.auth_utils import current_user, roles_required

users_bp = Blueprint("users", __name__)


@users_bp.route("/api/users", methods=["GET"])
@roles_required("ADMIN")
def list_users():
    role = (request.args.get("role") or "").strip().upper()
    search = (request.args.get("search") or "").strip()

    query = """
        SELECT user_id, full_name, email, phone, role, is_active, created_at
        FROM users
        WHERE 1 = 1
    """
    params = []
    if role in ("ADMIN", "STAFF", "CUSTOMER"):
        query += " AND role = ?"
        params.append(role)
    if search:
        query += " AND (full_name LIKE ? OR email LIKE ? OR COALESCE(phone, '') LIKE ?)"
        like = f"%{search}%"
        params.extend([like, like, like])

    query += " ORDER BY role ASC, full_name ASC"
    db = get_db()
    rows = db.execute(query, params).fetchall()
    return jsonify({"users": [dict(r) for r in rows]}), 200


@users_bp.route("/api/users", methods=["POST"])
@roles_required("ADMIN")
def create_user():
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    phone = (data.get("phone") or "").strip() or None
    password = data.get("password") or ""
    role = (data.get("role") or "STAFF").strip().upper()

    if len(full_name) < 2:
        return jsonify({"error": "Full name must be at least 2 characters."}), 400
    if "@" not in email:
        return jsonify({"error": "Valid email is required."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400
    if role not in ("ADMIN", "STAFF", "CUSTOMER"):
        return jsonify({"error": "Invalid role."}), 400

    pw_hash = generate_password_hash(password, method="pbkdf2:sha256")
    db = get_db()
    try:
        with transaction(db):
            cursor = db.execute(
                """
                INSERT INTO users (full_name, email, phone, password_hash, role, is_active)
                VALUES (?, ?, ?, ?, ?, 1)
                """,
                (full_name, email, phone, pw_hash, role),
            )
            new_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"error": "Email already exists."}), 409

    row = db.execute(
        "SELECT user_id, full_name, email, phone, role, is_active, created_at FROM users WHERE user_id = ?",
        (new_id,),
    ).fetchone()
    return jsonify({"message": "User created successfully.", "user": dict(row)}), 201


@users_bp.route("/api/users/<int:user_id>", methods=["PUT"])
@roles_required("ADMIN")
def update_user(user_id):
    admin = current_user()
    data = request.get_json(silent=True) or {}
    db = get_db()
    existing = db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    if not existing:
        return jsonify({"error": "User not found."}), 404

    full_name = (data.get("full_name") or existing["full_name"]).strip()
    phone = data.get("phone") if "phone" in data else existing["phone"]
    if phone is not None:
        phone = phone.strip() or None
    role = (data.get("role") or existing["role"]).strip().upper()
    is_active = int(data.get("is_active", existing["is_active"]))

    if role not in ("ADMIN", "STAFF", "CUSTOMER"):
        return jsonify({"error": "Invalid role."}), 400
    if is_active not in (0, 1):
        return jsonify({"error": "is_active must be 0 or 1."}), 400
    if user_id == admin["user_id"] and is_active == 0:
        return jsonify({"error": "You cannot deactivate your own admin account."}), 400

    with transaction(db):
        db.execute(
            """
            UPDATE users
            SET full_name = ?, phone = ?, role = ?, is_active = ?, updated_at = datetime('now', 'localtime')
            WHERE user_id = ?
            """,
            (full_name, phone, role, is_active, user_id),
        )
        if is_active == 0:
            db.execute(
                "UPDATE staff_assignments SET is_active = 0 WHERE staff_id = ? AND is_active = 1",
                (user_id,),
            )

    updated = db.execute(
        "SELECT user_id, full_name, email, phone, role, is_active, created_at FROM users WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    return jsonify({"message": "User updated successfully.", "user": dict(updated)}), 200
