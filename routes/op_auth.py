import sqlite3
from flask import Blueprint, jsonify, redirect, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash
from database.hospital_db import get_op_db, op_transaction
from routes.op_auth_utils import (
    current_hospital_admin,
    current_patient_account,
    get_op_csrf_token,
    op_csrf_required,
)

op_auth_bp = Blueprint("op_auth", __name__)


# ============================================================================
# Hospital / Clinic Auth Pages & APIs
# ============================================================================
@op_auth_bp.route("/hospital/login")
def hospital_login_page():
    if current_hospital_admin():
        return redirect("/hospital/dashboard")
    get_op_csrf_token()
    return render_template("hospital/login.html")


@op_auth_bp.route("/hospital/register")
def hospital_register_page():
    if current_hospital_admin():
        return redirect("/hospital/dashboard")
    get_op_csrf_token()
    return render_template("hospital/register.html")


@op_auth_bp.route("/hospital/api/auth/register", methods=["POST"])
@op_csrf_required
def hospital_register():
    data = request.get_json(silent=True) or {}
    hospital_name = (data.get("hospital_name") or "").strip()
    org_type = (data.get("org_type") or "").strip()
    admin_name = (data.get("admin_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    phone = (data.get("phone") or "").strip()
    city = (data.get("city") or "").strip()
    locality = (data.get("locality") or "").strip()
    address = (data.get("address") or "").strip()
    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or ""

    if len(hospital_name) < 2:
        return jsonify({"error": "Hospital or clinic name must be at least 2 characters."}), 400
    if org_type not in ("Hospital", "Clinic"):
        return jsonify({"error": "Organization type must be Hospital or Clinic."}), 400
    if len(admin_name) < 2:
        return jsonify({"error": "Administrator name must be at least 2 characters."}), 400
    if "@" not in email or "." not in email:
        return jsonify({"error": "Please enter a valid email address."}), 400
    if len(phone) < 7:
        return jsonify({"error": "Please enter a valid contact number."}), 400
    if len(city) < 2:
        return jsonify({"error": "City is required."}), 400
    if len(locality) < 2:
        return jsonify({"error": "Locality is required."}), 400
    if len(address) < 5:
        return jsonify({"error": "Complete address is required."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400
    if password != confirm_password:
        return jsonify({"error": "Passwords do not match."}), 400

    pw_hash = generate_password_hash(password, method="pbkdf2:sha256")
    db = get_op_db()
    try:
        with op_transaction(db, immediate=True):
            h_cur = db.execute(
                """
                INSERT INTO hospitals (
                    name, org_type, email, phone, city, locality, address
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (hospital_name, org_type, email, phone, city, locality, address),
            )
            hospital_id = h_cur.lastrowid

            a_cur = db.execute(
                """
                INSERT INTO hospital_admins (
                    hospital_id, full_name, email, phone, password_hash, is_active
                )
                VALUES (?, ?, ?, ?, ?, 1)
                """,
                (hospital_id, admin_name, email, phone, pw_hash),
            )
            admin_id = a_cur.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"error": "An organization or administrator with this email is already registered."}), 409

    session["op_admin_id"] = admin_id
    session["op_hospital_id"] = hospital_id
    get_op_csrf_token()

    return jsonify({
        "message": f"{hospital_name} registered successfully.",
        "redirect": "/hospital/dashboard",
        "admin": {
            "admin_id": admin_id,
            "hospital_id": hospital_id,
            "hospital_name": hospital_name,
            "org_type": org_type,
            "full_name": admin_name,
            "email": email,
        },
    }), 201


@op_auth_bp.route("/hospital/api/auth/login", methods=["POST"])
@op_csrf_required
def hospital_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    db = get_op_db()
    row = db.execute(
        """
        SELECT a.admin_id, a.hospital_id, a.full_name, a.email, a.password_hash, a.is_active,
               h.name AS hospital_name, h.org_type
        FROM hospital_admins a
        INNER JOIN hospitals h ON a.hospital_id = h.hospital_id
        WHERE a.email = ?
        """,
        (email,),
    ).fetchone()

    if not row or not check_password_hash(row["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401
    if row["is_active"] != 1:
        return jsonify({"error": "Administrator account is deactivated."}), 403

    session["op_admin_id"] = row["admin_id"]
    session["op_hospital_id"] = row["hospital_id"]
    get_op_csrf_token()

    return jsonify({
        "message": "Login successful.",
        "redirect": "/hospital/dashboard",
        "admin": {
            "admin_id": row["admin_id"],
            "hospital_id": row["hospital_id"],
            "hospital_name": row["hospital_name"],
            "org_type": row["org_type"],
            "full_name": row["full_name"],
            "email": row["email"],
        },
    }), 200


@op_auth_bp.route("/hospital/api/auth/logout", methods=["POST"])
@op_csrf_required
def hospital_logout():
    session.pop("op_admin_id", None)
    session.pop("op_hospital_id", None)
    return jsonify({"message": "Logged out of hospital workspace.", "redirect": "/"}), 200


# ============================================================================
# Patient / Public User Auth Pages & APIs
# ============================================================================
@op_auth_bp.route("/patient/login")
def patient_login_page():
    if current_patient_account():
        return redirect("/patient/home")
    get_op_csrf_token()
    return render_template("patient/login.html")


@op_auth_bp.route("/patient/register")
def patient_register_page():
    if current_patient_account():
        return redirect("/patient/home")
    get_op_csrf_token()
    return render_template("patient/register.html")


@op_auth_bp.route("/patient/api/auth/register", methods=["POST"])
@op_csrf_required
def patient_register():
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or ""
    city = (data.get("city") or "").strip() or None
    locality = (data.get("locality") or "").strip() or None
    phone = (data.get("phone") or "").strip() or None

    if len(full_name) < 2:
        return jsonify({"error": "Full name must be at least 2 characters."}), 400
    if "@" not in email or "." not in email:
        return jsonify({"error": "Please enter a valid email address."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400
    if password != confirm_password:
        return jsonify({"error": "Passwords do not match."}), 400

    pw_hash = generate_password_hash(password, method="pbkdf2:sha256")
    db = get_op_db()
    try:
        with op_transaction(db, immediate=True):
            cur = db.execute(
                """
                INSERT INTO patient_accounts (
                    full_name, email, password_hash, city, locality, phone, is_active
                )
                VALUES (?, ?, ?, ?, ?, ?, 1)
                """,
                (full_name, email, pw_hash, city, locality, phone),
            )
            patient_account_id = cur.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"error": "A patient account with this email already exists."}), 409

    session["op_patient_id"] = patient_account_id
    get_op_csrf_token()

    return jsonify({
        "message": "Patient account created successfully.",
        "redirect": "/patient/home",
        "patient": {
            "patient_account_id": patient_account_id,
            "full_name": full_name,
            "email": email,
            "city": city,
            "locality": locality,
        },
    }), 201


@op_auth_bp.route("/patient/api/auth/login", methods=["POST"])
@op_csrf_required
def patient_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    db = get_op_db()
    row = db.execute(
        """
        SELECT patient_account_id, full_name, email, password_hash, city, locality, phone, is_active
        FROM patient_accounts
        WHERE email = ?
        """,
        (email,),
    ).fetchone()

    if not row or not check_password_hash(row["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401
    if row["is_active"] != 1:
        return jsonify({"error": "Account is deactivated."}), 403

    session["op_patient_id"] = row["patient_account_id"]
    get_op_csrf_token()

    return jsonify({
        "message": "Login successful.",
        "redirect": "/patient/home",
        "patient": {
            "patient_account_id": row["patient_account_id"],
            "full_name": row["full_name"],
            "email": row["email"],
            "city": row["city"],
            "locality": row["locality"],
        },
    }), 200


@op_auth_bp.route("/patient/api/auth/logout", methods=["POST"])
@op_csrf_required
def patient_logout():
    session.pop("op_patient_id", None)
    return jsonify({"message": "Logged out.", "redirect": "/"}), 200
