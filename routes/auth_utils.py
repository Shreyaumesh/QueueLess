from functools import wraps
from flask import jsonify, redirect, request, session, url_for
from database.db import get_db


def current_user():
    """Return a dict of the currently authenticated user from session, or None."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    db = get_db()
    row = db.execute(
        "SELECT user_id, full_name, email, phone, role, is_active, created_at FROM users WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    if not row or row["is_active"] != 1:
        session.clear()
        return None
    return dict(row)


def _is_api_request():
    return request.path.startswith("/api/")


def login_required(fn):
    """Require an authenticated user for both page and API routes."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            if _is_api_request():
                return jsonify({"error": "Authentication required."}), 401
            return redirect(url_for("auth.login_page"))
        return fn(*args, **kwargs)
    return wrapper


def roles_required(*allowed_roles):
    """Enforce backend Role-Based Access Control (RBAC)."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user:
                if _is_api_request():
                    return jsonify({"error": "Authentication required."}), 401
                return redirect(url_for("auth.login_page"))
            if user["role"] not in allowed_roles:
                if _is_api_request():
                    return jsonify({"error": "Forbidden: insufficient permissions."}), 403
                return redirect(url_for("dashboard.dashboard_page"))
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def create_notification(
    db,
    user_id,
    title,
    message,
    notif_type="SYSTEM",
    related_token_id=None,
    related_appointment_id=None,
):
    """Insert a database-backed notification for a specific user."""
    db.execute(
        """
        INSERT INTO notifications (
            user_id, title, message, notif_type, related_token_id, related_appointment_id
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (user_id, title, message, notif_type, related_token_id, related_appointment_id),
    )
