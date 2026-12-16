import sqlite3
from flask import Blueprint, jsonify, request
from database.db import get_db, transaction
from routes.auth_utils import current_user, login_required

feedback_bp = Blueprint("feedback", __name__)


@feedback_bp.route("/api/feedback", methods=["GET"])
@login_required
def list_feedback():
    user = current_user()
    db = get_db()

    if user["role"] == "CUSTOMER":
        rows = db.execute(
            """
            SELECT f.*, t.token_number, s.service_name, u.full_name AS customer_name
            FROM feedback f
            INNER JOIN tokens t ON f.token_id = t.token_id
            INNER JOIN services s ON f.service_id = s.service_id
            INNER JOIN users u ON f.customer_id = u.user_id
            WHERE f.customer_id = ?
            ORDER BY f.created_at DESC
            """,
            (user["user_id"],),
        ).fetchall()

        eligible = db.execute(
            """
            SELECT t.token_id, t.token_number, t.token_date, s.service_name, t.completed_at
            FROM tokens t
            INNER JOIN services s ON t.service_id = s.service_id
            WHERE t.customer_id = ?
              AND t.status = 'COMPLETED'
              AND NOT EXISTS (SELECT 1 FROM feedback f WHERE f.token_id = t.token_id)
            ORDER BY t.completed_at DESC
            """,
            (user["user_id"],),
        ).fetchall()
        avg_row = db.execute(
            "SELECT ROUND(AVG(rating), 2) AS avg_rating, COUNT(*) AS total FROM feedback WHERE customer_id = ?",
            (user["user_id"],),
        ).fetchone()
    else:
        rows = db.execute(
            """
            SELECT f.*, t.token_number, s.service_name, u.full_name AS customer_name
            FROM feedback f
            INNER JOIN tokens t ON f.token_id = t.token_id
            INNER JOIN services s ON f.service_id = s.service_id
            INNER JOIN users u ON f.customer_id = u.user_id
            ORDER BY f.created_at DESC
            """
        ).fetchall()
        eligible = []
        avg_row = db.execute(
            "SELECT ROUND(AVG(rating), 2) AS avg_rating, COUNT(*) AS total FROM feedback"
        ).fetchone()

    return jsonify({
        "feedback": [dict(r) for r in rows],
        "eligible_tokens": [dict(r) for r in eligible],
        "avg_rating": avg_row["avg_rating"] or 0,
        "total_count": avg_row["total"] or 0,
    }), 200


@feedback_bp.route("/api/feedback", methods=["POST"])
@login_required
def submit_feedback():
    user = current_user()
    data = request.get_json(silent=True) or {}
    token_id = data.get("token_id")
    comments = (data.get("comments") or "").strip() or None
    try:
        rating = int(data.get("rating") or 0)
    except (TypeError, ValueError):
        return jsonify({"error": "Rating must be an integer between 1 and 5."}), 400

    if not token_id:
        return jsonify({"error": "token_id is required."}), 400
    if not (1 <= rating <= 5):
        return jsonify({"error": "Rating must be between 1 and 5."}), 400

    db = get_db()
    token = db.execute("SELECT * FROM tokens WHERE token_id = ?", (int(token_id),)).fetchone()
    if not token:
        return jsonify({"error": "Token not found."}), 404
    if user["role"] == "CUSTOMER" and token["customer_id"] != user["user_id"]:
        return jsonify({"error": "Forbidden: you can only rate your own tokens."}), 403
    if token["status"] != "COMPLETED":
        return jsonify({"error": "Feedback can only be submitted for COMPLETED tokens."}), 400

    try:
        with transaction(db):
            cur = db.execute(
                """
                INSERT INTO feedback (token_id, customer_id, service_id, rating, comments)
                VALUES (?, ?, ?, ?, ?)
                """,
                (token["token_id"], token["customer_id"], token["service_id"], rating, comments),
            )
            fb_id = cur.lastrowid
    except sqlite3.IntegrityError as exc:
        return jsonify({"error": f"Feedback already submitted or invalid token: {exc}"}), 409

    return jsonify({"message": "Thank you for your feedback!", "feedback_id": fb_id}), 201
