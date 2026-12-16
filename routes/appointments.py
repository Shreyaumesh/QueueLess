import re
import sqlite3
from flask import Blueprint, jsonify, request
from database.db import get_db, transaction
from routes.auth_utils import create_notification, current_user, login_required

appointments_bp = Blueprint("appointments", __name__)

_TIME_RE = re.compile(r"^\s*(\d{1,2}):(\d{2})(?:\s*(AM|PM))?\s*$", re.IGNORECASE)
_HOURS_RANGE_RE = re.compile(
    r"(\d{1,2}:\d{2}(?:\s*[AP]M)?)\s*-\s*(\d{1,2}:\d{2}(?:\s*[AP]M)?)",
    re.IGNORECASE,
)


def _parse_time_to_minutes(time_str):
    """Convert '09:00', '09:00 AM', or '05:00 PM' into minutes since midnight."""
    m = _TIME_RE.match(time_str or "")
    if not m:
        return None
    hour = int(m.group(1))
    minute = int(m.group(2))
    ampm = (m.group(3) or "").upper()
    if ampm == "PM" and hour != 12:
        hour += 12
    elif ampm == "AM" and hour == 12:
        hour = 0
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return hour * 60 + minute


def _minutes_to_hhmm(mins):
    """Format minutes since midnight as 'HH:MM'."""
    return f"{mins // 60:02d}:{mins % 60:02d}"


def _parse_slot_interval(slot_str):
    """Parse 'HH:MM-HH:MM' into (start_mins, end_mins), or None if invalid."""
    normalized = (slot_str or "").replace("–", "-").strip()
    parts = normalized.split("-")
    if len(parts) != 2:
        return None
    start_m = _parse_time_to_minutes(parts[0])
    end_m = _parse_time_to_minutes(parts[1])
    if start_m is None or end_m is None or end_m <= start_m:
        return None
    return start_m, end_m


def _intervals_overlap(a_start, a_end, b_start, b_end):
    """Return True if half-open intervals [a_start, a_end) and [b_start, b_end) overlap."""
    return a_start < b_end and b_start < a_end


def _get_operating_window_and_buffer(db):
    """Read operating hours and optional buffer setting from SQLite settings table."""
    rows = db.execute(
        "SELECT setting_key, setting_value FROM settings WHERE setting_key IN ('operating_hours', 'appointment_buffer_mins')"
    ).fetchall()
    settings_map = {r["setting_key"]: r["setting_value"] for r in rows}

    open_mins, close_mins = 9 * 60, 17 * 60
    oh_str = settings_map.get("operating_hours", "")
    m = _HOURS_RANGE_RE.search(oh_str)
    if m:
        parsed_open = _parse_time_to_minutes(m.group(1))
        parsed_close = _parse_time_to_minutes(m.group(2))
        if parsed_open is not None and parsed_close is not None and parsed_close > parsed_open:
            open_mins, close_mins = parsed_open, parsed_close

    buffer_raw = settings_map.get("appointment_buffer_mins", "0")
    try:
        buffer_mins = max(0, int(buffer_raw))
    except (TypeError, ValueError):
        buffer_mins = 0

    return open_mins, close_mins, buffer_mins


def _generate_service_slots(duration_mins, open_mins, close_mins, buffer_mins=0):
    """Generate consecutive appointment slots that fit strictly within [open_mins, close_mins]."""
    slots = []
    if duration_mins <= 0:
        return slots
    cursor = open_mins
    while cursor + duration_mins <= close_mins:
        end = cursor + duration_mins
        slots.append({
            "time_slot": f"{_minutes_to_hhmm(cursor)}-{_minutes_to_hhmm(end)}",
            "start_mins": cursor,
            "end_mins": end,
        })
        cursor = end + buffer_mins
    return slots


def _counter_supports_service(counter_row, service_id):
    """A counter supports a service if it is assigned to it or is a general counter (service_id IS NULL)."""
    return counter_row["service_id"] is None or int(counter_row["service_id"]) == int(service_id)


@appointments_bp.route("/api/appointments/slots", methods=["GET"])
@login_required
def get_available_slots():
    counter_id = request.args.get("counter_id")
    service_id = request.args.get("service_id")
    appt_date = (request.args.get("date") or "").strip()
    if not counter_id or not appt_date:
        return jsonify({"error": "counter_id and date are required."}), 400

    db = get_db()
    counter = db.execute(
        "SELECT * FROM counters WHERE counter_id = ? AND is_active = 1",
        (int(counter_id),),
    ).fetchone()
    if not counter:
        return jsonify({"error": "Selected counter is not active."}), 404

    if service_id:
        service = db.execute(
            "SELECT * FROM services WHERE service_id = ? AND is_active = 1",
            (int(service_id),),
        ).fetchone()
        if not service:
            return jsonify({"error": "Selected service is not active."}), 404
        if not _counter_supports_service(counter, service["service_id"]):
            return jsonify({"error": f"{counter['counter_name']} does not support {service['service_name']}."}), 400
        duration_mins = int(service["estimated_duration_mins"])
    elif counter["service_id"]:
        service = db.execute(
            "SELECT * FROM services WHERE service_id = ? AND is_active = 1",
            (counter["service_id"],),
        ).fetchone()
        duration_mins = int(service["estimated_duration_mins"]) if service else 15
    else:
        duration_mins = 15

    open_mins, close_mins, buffer_mins = _get_operating_window_and_buffer(db)
    generated = _generate_service_slots(duration_mins, open_mins, close_mins, buffer_mins)

    booked_rows = db.execute(
        """
        SELECT time_slot
        FROM appointments
        WHERE counter_id = ?
          AND appointment_date = ?
          AND status IN ('PENDING', 'CONFIRMED', 'COMPLETED')
        """,
        (int(counter_id), appt_date),
    ).fetchall()

    booked_intervals = []
    for r in booked_rows:
        parsed = _parse_slot_interval(r["time_slot"])
        if parsed:
            booked_intervals.append(parsed)

    slots = []
    for s in generated:
        has_conflict = any(
            _intervals_overlap(s["start_mins"], s["end_mins"], b_start, b_end)
            for b_start, b_end in booked_intervals
        )
        slots.append({
            "time_slot": s["time_slot"],
            "available": not has_conflict,
        })

    return jsonify({
        "slots": slots,
        "duration_mins": duration_mins,
        "buffer_mins": buffer_mins,
        "open_time": _minutes_to_hhmm(open_mins),
        "close_time": _minutes_to_hhmm(close_mins),
    }), 200


@appointments_bp.route("/api/appointments", methods=["GET"])
@login_required
def list_appointments():
    user = current_user()
    status = (request.args.get("status") or "").strip().upper()
    appt_date = (request.args.get("date") or "").strip()

    query = """
        SELECT
            a.*,
            u.full_name AS customer_name,
            u.email AS customer_email,
            s.service_name,
            s.estimated_duration_mins,
            c.counter_name
        FROM appointments a
        INNER JOIN users u ON a.customer_id = u.user_id
        INNER JOIN services s ON a.service_id = s.service_id
        INNER JOIN counters c ON a.counter_id = c.counter_id
        WHERE 1 = 1
    """
    params = []
    if user["role"] == "CUSTOMER":
        query += " AND a.customer_id = ?"
        params.append(user["user_id"])
    if status and status != "ALL":
        query += " AND a.status = ?"
        params.append(status)
    if appt_date:
        query += " AND a.appointment_date = ?"
        params.append(appt_date)

    query += " ORDER BY a.appointment_date DESC, a.time_slot ASC"
    db = get_db()
    rows = db.execute(query, params).fetchall()
    return jsonify({"appointments": [dict(r) for r in rows]}), 200


@appointments_bp.route("/api/appointments", methods=["POST"])
@login_required
def create_appointment():
    user = current_user()
    data = request.get_json(silent=True) or {}
    service_id = data.get("service_id")
    counter_id = data.get("counter_id")
    appt_date = (data.get("appointment_date") or "").strip()
    time_slot = (data.get("time_slot") or "").replace("–", "-").strip()
    notes = (data.get("notes") or "").strip() or None

    if not all([service_id, counter_id, appt_date, time_slot]):
        return jsonify({"error": "Service, counter, date, and time slot are required."}), 400

    customer_id = user["user_id"]
    if user["role"] == "ADMIN" and data.get("customer_id"):
        customer_id = int(data["customer_id"])

    db = get_db()
    service = db.execute(
        "SELECT * FROM services WHERE service_id = ? AND is_active = 1",
        (int(service_id),),
    ).fetchone()
    counter = db.execute(
        "SELECT * FROM counters WHERE counter_id = ? AND is_active = 1",
        (int(counter_id),),
    ).fetchone()
    if not service or not counter:
        return jsonify({"error": "Selected service or counter is not active."}), 404

    if not _counter_supports_service(counter, service["service_id"]):
        return jsonify({
            "error": f"{counter['counter_name']} is not assigned to {service['service_name']}."
        }), 400

    duration_mins = int(service["estimated_duration_mins"])
    open_mins, close_mins, buffer_mins = _get_operating_window_and_buffer(db)
    valid_slots = _generate_service_slots(duration_mins, open_mins, close_mins, buffer_mins)
    valid_slot_map = {s["time_slot"]: (s["start_mins"], s["end_mins"]) for s in valid_slots}

    if time_slot not in valid_slot_map:
        return jsonify({
            "error": f"Invalid time slot '{time_slot}' for {service['service_name']} ({duration_mins} min duration)."
        }), 400

    req_start, req_end = valid_slot_map[time_slot]

    try:
        with transaction(db, immediate=True):
            # Check overlapping intervals across all active appointments on this counter & date
            existing_rows = db.execute(
                """
                SELECT appointment_id, time_slot
                FROM appointments
                WHERE counter_id = ?
                  AND appointment_date = ?
                  AND status IN ('PENDING', 'CONFIRMED', 'COMPLETED')
                """,
                (int(counter_id), appt_date),
            ).fetchall()

            for ex in existing_rows:
                ex_interval = _parse_slot_interval(ex["time_slot"])
                if ex_interval and _intervals_overlap(req_start, req_end, ex_interval[0], ex_interval[1]):
                    return jsonify({
                        "error": f"Time slot {time_slot} overlaps with an existing booking ({ex['time_slot']}) on {counter['counter_name']}."
                    }), 409

            cur = db.execute(
                """
                INSERT INTO appointments (
                    customer_id, service_id, counter_id, appointment_date, time_slot, status, notes
                )
                VALUES (?, ?, ?, ?, ?, 'PENDING', ?)
                """,
                (customer_id, int(service_id), int(counter_id), appt_date, time_slot, notes),
            )
            appt_id = cur.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"error": "Slot conflict: already booked."}), 409

    return jsonify({
        "message": f"Appointment booked for {time_slot} ({duration_mins} min) at {counter['counter_name']}.",
        "appointment_id": appt_id,
    }), 201


@appointments_bp.route("/api/appointments/<int:appointment_id>/status", methods=["PUT"])
@login_required
def update_appointment_status(appointment_id):
    user = current_user()
    data = request.get_json(silent=True) or {}
    new_status = (data.get("status") or "").strip().upper()
    if new_status not in ("CONFIRMED", "COMPLETED", "CANCELLED"):
        return jsonify({"error": "Invalid appointment status."}), 400

    db = get_db()
    appt = db.execute("SELECT * FROM appointments WHERE appointment_id = ?", (appointment_id,)).fetchone()
    if not appt:
        return jsonify({"error": "Appointment not found."}), 404

    if user["role"] == "CUSTOMER":
        if appt["customer_id"] != user["user_id"]:
            return jsonify({"error": "Forbidden."}), 403
        if new_status != "CANCELLED":
            return jsonify({"error": "Customers can only cancel appointments."}), 403
        if appt["status"] not in ("PENDING", "CONFIRMED"):
            return jsonify({"error": "This appointment can no longer be cancelled."}), 400
    elif user["role"] not in ("ADMIN", "STAFF"):
        return jsonify({"error": "Forbidden."}), 403

    with transaction(db):
        db.execute(
            """
            UPDATE appointments
            SET status = ?, updated_at = datetime('now', 'localtime')
            WHERE appointment_id = ?
            """,
            (new_status, appointment_id),
        )
        if new_status == "CONFIRMED":
            create_notification(
                db,
                appt["customer_id"],
                "Appointment Confirmed",
                f"Your appointment on {appt['appointment_date']} ({appt['time_slot']}) is confirmed.",
                "APPOINTMENT_CONFIRMED",
                related_appointment_id=appointment_id,
            )
        elif new_status == "CANCELLED":
            create_notification(
                db,
                appt["customer_id"],
                "Appointment Cancelled",
                f"Your appointment on {appt['appointment_date']} ({appt['time_slot']}) was cancelled.",
                "APPOINTMENT_CANCELLED",
                related_appointment_id=appointment_id,
            )

    return jsonify({"message": f"Appointment marked as {new_status}."}), 200
