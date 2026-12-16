import sqlite3
from flask import Blueprint, jsonify, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash
from database.db import get_db, transaction
from routes.auth_utils import current_user, login_required

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login")
def login_page():
    return render_template("login.html")


@auth_bp.route("/register")
def register_page():
    return render_template("register.html")


@auth_bp.route("/api/auth/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    phone = (data.get("phone") or "").strip()
    password = data.get("password") or ""

    if len(full_name) < 2:
        return jsonify({"error": "Full name must be at least 2 characters."}), 400
    if "@" not in email or "." not in email:
        return jsonify({"error": "Please provide a valid email address."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400

    password_hash = generate_password_hash(password, method="pbkdf2:sha256")
    db = get_db()
    try:
        with transaction(db):
            cursor = db.execute(
                """
                INSERT INTO users (full_name, email, phone, password_hash, role, is_active)
                VALUES (?, ?, ?, ?, 'CUSTOMER', 1)
                """,
                (full_name, email, phone or None, password_hash),
            )
            user_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"error": "An account with this email already exists."}), 409

    return jsonify({
        "message": "Registration successful. You can now log in.",
        "user": {
            "user_id": user_id,
            "full_name": full_name,
            "email": email,
            "role": "CUSTOMER",
        },
    }), 201


@auth_bp.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    db = get_db()
    user = db.execute(
        "SELECT user_id, full_name, email, phone, password_hash, role, is_active FROM users WHERE email = ?",
        (email,),
    ).fetchone()

    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401

    if user["is_active"] != 1:
        return jsonify({"error": "Your account is deactivated. Contact an administrator."}), 403

    session.clear()
    session["user_id"] = user["user_id"]
    session["role"] = user["role"]

    return jsonify({
        "message": "Login successful.",
        "user": {
            "user_id": user["user_id"],
            "full_name": user["full_name"],
            "email": user["email"],
            "phone": user["phone"],
            "role": user["role"],
        },
    }), 200


@auth_bp.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Logged out successfully."}), 200


@auth_bp.route("/api/auth/me", methods=["GET"])
@login_required
def me():
    return jsonify({"user": current_user()}), 200


@auth_bp.route("/api/auth/profile", methods=["PUT"])
@login_required
def update_profile():
    user = current_user()
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or user["full_name"]).strip()
    phone = (data.get("phone") if "phone" in data else user["phone"])
    if phone is not None:
        phone = phone.strip() or None
    new_password = data.get("new_password") or ""

    if len(full_name) < 2:
        return jsonify({"error": "Full name must be at least 2 characters."}), 400

    db = get_db()
    with transaction(db):
        if new_password:
            if len(new_password) < 6:
                return jsonify({"error": "New password must be at least 6 characters."}), 400
            pw_hash = generate_password_hash(new_password, method="pbkdf2:sha256")
            db.execute(
                """
                UPDATE users
                SET full_name = ?, phone = ?, password_hash = ?, updated_at = datetime('now', 'localtime')
                WHERE user_id = ?
                """,
                (full_name, phone, pw_hash, user["user_id"]),
            )
        else:
            db.execute(
                """
                UPDATE users
                SET full_name = ?, phone = ?, updated_at = datetime('now', 'localtime')
                WHERE user_id = ?
                """,
                (full_name, phone, user["user_id"]),
            )

    return jsonify({"message": "Profile updated.", "user": current_user()}), 200
