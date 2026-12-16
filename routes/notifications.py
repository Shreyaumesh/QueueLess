from flask import Blueprint, jsonify
from database.db import get_db, transaction
from routes.auth_utils import current_user, login_required

notifications_bp = Blueprint("notifications", __name__)


@notifications_bp.route("/api/notifications", methods=["GET"])
@login_required
def list_notifications():
    user = current_user()
    db = get_db()
    rows = db.execute(
        """
        SELECT *
        FROM notifications
        WHERE user_id = ?
        ORDER BY created_at DESC, notification_id DESC
        LIMIT 50
        """,
        (user["user_id"],),
    ).fetchall()
    unread = db.execute(
        "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
        (user["user_id"],),
    ).fetchone()[0]
    return jsonify({
        "notifications": [dict(r) for r in rows],
        "unread_count": unread,
    }), 200


@notifications_bp.route("/api/notifications/<int:notification_id>/read", methods=["PUT"])
@login_required
def mark_read(notification_id):
    user = current_user()
    db = get_db()
    with transaction(db):
        db.execute(
            "UPDATE notifications SET is_read = 1 WHERE notification_id = ? AND user_id = ?",
            (notification_id, user["user_id"]),
        )
    return jsonify({"message": "Notification marked as read."}), 200


@notifications_bp.route("/api/notifications/read-all", methods=["PUT"])
@login_required
def mark_all_read():
    user = current_user()
    db = get_db()
    with transaction(db):
        db.execute(
            "UPDATE notifications SET is_read = 1 WHERE user_id = ? AND is_read = 0",
            (user["user_id"],),
        )
    return jsonify({"message": "All notifications marked as read."}), 200
