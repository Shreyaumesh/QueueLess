import secrets
from functools import wraps
from flask import current_app, jsonify, redirect, request, session
from database.hospital_db import get_op_db


def get_op_csrf_token():
    """Return or create a session-bound CSRF token for operational routes."""
    token = session.get("op_csrf_token")
    if not token:
        token = secrets.token_urlsafe(24)
        session["op_csrf_token"] = token
    return token


def verify_op_csrf():
    """Verify CSRF token on state-changing operational requests."""
    if current_app.config.get("DISABLE_OP_CSRF"):
        return True
    expected = session.get("op_csrf_token")
    if not expected:
        return False
    provided = request.headers.get("X-CSRF-Token")
    if not provided and request.is_json:
        body = request.get_json(silent=True) or {}
        provided = body.get("csrf_token")
    if not provided:
        provided = request.form.get("csrf_token")
    return bool(provided and secrets.compare_digest(str(provided), str(expected)))


def op_csrf_required(fn):
    """Decorator to enforce CSRF protection on operational state-changing API endpoints."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if not verify_op_csrf():
                return jsonify({"error": "Invalid or missing CSRF token. Please refresh the page."}), 403
        return fn(*args, **kwargs)
    return wrapper


def current_hospital_admin():
    """Return dict of the authenticated hospital/clinic administrator, or None."""
    admin_id = session.get("op_admin_id")
    if not admin_id:
        return None
    db = get_op_db()
    row = db.execute(
        """
        SELECT
            a.admin_id,
            a.hospital_id,
            a.full_name,
            a.email,
            a.phone,
            a.is_active,
            a.created_at,
            h.name AS hospital_name,
            h.org_type,
            h.city,
            h.locality,
            h.address,
            h.phone AS hospital_phone,
            h.email AS hospital_email,
            h.opening_time,
            h.closing_time,
            h.working_days,
            h.is_open_override
        FROM hospital_admins a
        INNER JOIN hospitals h ON a.hospital_id = h.hospital_id
        WHERE a.admin_id = ?
        """,
        (admin_id,),
    ).fetchone()
    if not row or row["is_active"] != 1:
        session.pop("op_admin_id", None)
        session.pop("op_hospital_id", None)
        return None
    return dict(row)


def current_patient_account():
    """Return dict of the authenticated patient account, or None."""
    patient_account_id = session.get("op_patient_id")
    if not patient_account_id:
        return None
    db = get_op_db()
    row = db.execute(
        """
        SELECT
            patient_account_id,
            full_name,
            email,
            city,
            locality,
            phone,
            is_active,
            created_at
        FROM patient_accounts
        WHERE patient_account_id = ?
        """,
        (patient_account_id,),
    ).fetchone()
    if not row or row["is_active"] != 1:
        session.pop("op_patient_id", None)
        return None
    return dict(row)


def hospital_admin_required(fn):
    """Require an authenticated hospital administrator and enforce role isolation."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        admin = current_hospital_admin()
        if not admin:
            if request.path.startswith("/hospital/api/"):
                return jsonify({"error": "Hospital administrator authentication required."}), 401
            return redirect("/hospital/login")
        return fn(*args, **kwargs)
    return wrapper


def patient_required(fn):
    """Require an authenticated patient account."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        patient = current_patient_account()
        if not patient:
            if request.path.startswith("/patient/api/"):
                return jsonify({"error": "Patient authentication required."}), 401
            return redirect("/patient/login")
        return fn(*args, **kwargs)
    return wrapper


def create_op_notification(
    db,
    target_role,
    title,
    message,
    hospital_id=None,
    patient_account_id=None,
):
    """Insert a database-backed notification in the operational database."""
    db.execute(
        """
        INSERT INTO notifications (
            hospital_id, patient_account_id, target_role, title, message
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        (hospital_id, patient_account_id, target_role, title, message),
    )
