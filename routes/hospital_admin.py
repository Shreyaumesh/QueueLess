import secrets
import sqlite3
from datetime import datetime
from flask import Blueprint, jsonify, render_template, request
from werkzeug.security import generate_password_hash
from database.hospital_db import get_op_db, op_transaction
from routes.op_auth_utils import (
    create_op_notification,
    current_hospital_admin,
    get_op_csrf_token,
    hospital_admin_required,
    op_csrf_required,
)
from services.hospital_optimization import (
    compute_crowd_and_peak_analysis,
    estimate_service_wait,
    is_hospital_currently_open,
    recalculate_hospital_waiting_queue,
)

hospital_bp = Blueprint("hospital", __name__, url_prefix="/hospital")


def _render_hosp(template_name, active_page, **ctx):
    get_op_csrf_token()
    admin = current_hospital_admin()
    return render_template(template_name, active_page=active_page, admin=admin, **ctx)


# ============================================================================
# Hospital Administrator Page Routes
# ============================================================================
@hospital_bp.route("/dashboard")
@hospital_admin_required
def dashboard_page():
    return _render_hosp("hospital/dashboard.html", "dashboard")


@hospital_bp.route("/live-queue")
@hospital_admin_required
def live_queue_page():
    return _render_hosp("hospital/live_queue.html", "live_queue")


@hospital_bp.route("/register-patient")
@hospital_admin_required
def register_patient_page():
    return _render_hosp("hospital/register_patient.html", "register_patient")


@hospital_bp.route("/services")
@hospital_admin_required
def services_page():
    return _render_hosp("hospital/services.html", "services")


@hospital_bp.route("/doctors")
@hospital_admin_required
def doctors_page():
    return _render_hosp("hospital/doctors.html", "doctors")


@hospital_bp.route("/rooms")
@hospital_admin_required
def rooms_page():
    return _render_hosp("hospital/rooms.html", "rooms")


@hospital_bp.route("/display")
@hospital_admin_required
def display_page():
    return _render_hosp("hospital/display.html", "display")


@hospital_bp.route("/analytics")
@hospital_admin_required
def analytics_page():
    return _render_hosp("hospital/analytics.html", "analytics")


@hospital_bp.route("/settings")
@hospital_admin_required
def settings_page():
    return _render_hosp("hospital/settings.html", "settings")


@hospital_bp.route("/profile")
@hospital_admin_required
def profile_page():
    return _render_hosp("hospital/profile.html", "profile")


# ============================================================================
# Hospital Dashboard API
# ============================================================================
@hospital_bp.route("/api/dashboard", methods=["GET"])
@hospital_admin_required
def api_dashboard():
    admin = current_hospital_admin()
    hid = admin["hospital_id"]
    db = get_op_db()

    counts = db.execute(
        """
        SELECT
            COUNT(*) AS todays_patients,
            COUNT(CASE WHEN status = 'Waiting' THEN 1 END) AS waiting,
            COUNT(CASE WHEN status = 'Called' THEN 1 END) AS called,
            COUNT(CASE WHEN status = 'In Consultation' THEN 1 END) AS in_consultation,
            COUNT(CASE WHEN status = 'Completed' THEN 1 END) AS completed,
            ROUND(AVG(
                CASE
                    WHEN status = 'Completed' AND consultation_started_at IS NOT NULL
                    THEN (julianday(consultation_started_at) - julianday(arrival_time)) * 1440.0
                    ELSE NULL
                END
            ), 1) AS avg_wait_mins
        FROM tokens
        WHERE hospital_id = ?
          AND operating_date = date('now', 'localtime')
        """,
        (hid,),
    ).fetchone()

    active_doctors = db.execute(
        """
        SELECT COUNT(*) AS cnt
        FROM doctors
        WHERE hospital_id = ? AND availability_status IN ('Available', 'In Consultation')
        """,
        (hid,),
    ).fetchone()["cnt"]

    services_count = db.execute(
        "SELECT COUNT(*) AS cnt FROM consultation_services WHERE hospital_id = ? AND is_active = 1",
        (hid,),
    ).fetchone()["cnt"]

    rooms_count = db.execute(
        "SELECT COUNT(*) AS cnt FROM consultation_rooms WHERE hospital_id = ?",
        (hid,),
    ).fetchone()["cnt"]

    recent_tokens = db.execute(
        """
        SELECT t.token_id, t.token_number, t.tracking_code, t.status, t.arrival_time,
               t.estimated_wait_mins, s.service_name, wp.full_name AS patient_name,
               d.doctor_name AS assigned_doctor_name
        FROM tokens t
        INNER JOIN consultation_services s ON t.service_id = s.service_id
        INNER JOIN walkin_patients wp ON t.patient_id = wp.patient_id
        LEFT JOIN doctors d ON t.assigned_doctor_id = d.doctor_id
        WHERE t.hospital_id = ? AND t.operating_date = date('now', 'localtime')
        ORDER BY t.token_id DESC
        LIMIT 8
        """,
        (hid,),
    ).fetchall()

    services_summary = db.execute(
        """
        SELECT service_id, service_name, expected_duration_mins, waiting_count,
               in_consultation_count, completed_today_count, avg_actual_wait_mins
        FROM op_service_queue_summary_view
        WHERE hospital_id = ? AND is_active = 1
        ORDER BY service_name ASC
        """,
        (hid,),
    ).fetchall()

    hosp_row = db.execute("SELECT * FROM hospitals WHERE hospital_id = ?", (hid,)).fetchone()
    is_open = is_hospital_currently_open(hosp_row) if hosp_row else True

    return jsonify({
        "hospital": {
            "hospital_id": hid,
            "name": admin["hospital_name"],
            "org_type": admin["org_type"],
            "city": admin["city"],
            "locality": admin["locality"],
            "is_open": is_open,
        },
        "kpis": {
            "todays_patients": counts["todays_patients"] or 0,
            "waiting": counts["waiting"] or 0,
            "called": counts["called"] or 0,
            "in_consultation": counts["in_consultation"] or 0,
            "completed": counts["completed"] or 0,
            "active_doctors": active_doctors,
            "services_count": services_count,
            "rooms_count": rooms_count,
            "avg_wait_mins": counts["avg_wait_mins"],
        },
        "recent_tokens": [dict(r) for r in recent_tokens],
        "services_summary": [dict(r) for r in services_summary],
    }), 200


# ============================================================================
# Consultation Services CRUD
# ============================================================================
@hospital_bp.route("/api/services", methods=["GET"])
@hospital_admin_required
def list_services():
    hid = current_hospital_admin()["hospital_id"]
    db = get_op_db()
    rows = db.execute(
        """
        SELECT s.*,
               COUNT(DISTINCT d.doctor_id) AS doctor_count
        FROM consultation_services s
        LEFT JOIN doctors d ON s.service_id = d.service_id AND d.hospital_id = s.hospital_id
        WHERE s.hospital_id = ?
        GROUP BY s.service_id
        ORDER BY s.service_name ASC
        """,
        (hid,),
    ).fetchall()
    return jsonify({"services": [dict(r) for r in rows]}), 200


@hospital_bp.route("/api/services", methods=["POST"])
@hospital_admin_required
@op_csrf_required
def create_service():
    hid = current_hospital_admin()["hospital_id"]
    data = request.get_json(silent=True) or {}
    service_name = (data.get("service_name") or "").strip()
    description = (data.get("description") or "").strip() or None
    working_hours = (data.get("working_hours") or "09:00 - 18:00").strip()
    is_active = 1 if data.get("is_active", True) in (True, 1, "1", "true") else 0
    try:
        expected_duration_mins = int(data.get("expected_duration_mins", 10))
    except (TypeError, ValueError):
        return jsonify({"error": "Expected duration must be a valid integer."}), 400

    if len(service_name) < 2:
        return jsonify({"error": "Service name must be at least 2 characters."}), 400
    if not (2 <= expected_duration_mins <= 180):
        return jsonify({"error": "Expected duration must be between 2 and 180 minutes."}), 400

    db = get_op_db()
    try:
        with op_transaction(db):
            cur = db.execute(
                """
                INSERT INTO consultation_services (
                    hospital_id, service_name, description, expected_duration_mins, working_hours, is_active
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (hid, service_name, description, expected_duration_mins, working_hours, is_active),
            )
            service_id = cur.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"error": "A consultation service with this name already exists."}), 409

    row = db.execute("SELECT * FROM consultation_services WHERE service_id = ?", (service_id,)).fetchone()
    return jsonify({"message": "Consultation service created.", "service": dict(row)}), 201


@hospital_bp.route("/api/services/<int:service_id>", methods=["PUT"])
@hospital_admin_required
@op_csrf_required
def update_service(service_id):
    hid = current_hospital_admin()["hospital_id"]
    data = request.get_json(silent=True) or {}
    db = get_op_db()
    existing = db.execute(
        "SELECT * FROM consultation_services WHERE service_id = ? AND hospital_id = ?",
        (service_id, hid),
    ).fetchone()
    if not existing:
        return jsonify({"error": "Consultation service not found."}), 404

    service_name = (data.get("service_name") or existing["service_name"]).strip()
    description = data.get("description", existing["description"])
    if description is not None:
        description = description.strip() or None
    working_hours = (data.get("working_hours") or existing["working_hours"]).strip()
    is_active = (
        1 if data.get("is_active") in (True, 1, "1", "true") else 0
        if "is_active" in data
        else existing["is_active"]
    )
    try:
        expected_duration_mins = int(data.get("expected_duration_mins", existing["expected_duration_mins"]))
    except (TypeError, ValueError):
        return jsonify({"error": "Expected duration must be an integer."}), 400
    if not (2 <= expected_duration_mins <= 180):
        return jsonify({"error": "Expected duration must be between 2 and 180 minutes."}), 400

    try:
        with op_transaction(db):
            db.execute(
                """
                UPDATE consultation_services
                SET service_name = ?, description = ?, expected_duration_mins = ?,
                    working_hours = ?, is_active = ?
                WHERE service_id = ? AND hospital_id = ?
                """,
                (service_name, description, expected_duration_mins, working_hours, is_active, service_id, hid),
            )
            recalculate_hospital_waiting_queue(db, hid, service_id)
    except sqlite3.IntegrityError:
        return jsonify({"error": "Another service with this name already exists."}), 409

    row = db.execute("SELECT * FROM consultation_services WHERE service_id = ?", (service_id,)).fetchone()
    return jsonify({"message": "Consultation service updated.", "service": dict(row)}), 200


@hospital_bp.route("/api/services/<int:service_id>", methods=["DELETE"])
@hospital_admin_required
@op_csrf_required
def delete_service(service_id):
    hid = current_hospital_admin()["hospital_id"]
    db = get_op_db()
    try:
        with op_transaction(db):
            cur = db.execute(
                "DELETE FROM consultation_services WHERE service_id = ? AND hospital_id = ?",
                (service_id, hid),
            )
            if cur.rowcount == 0:
                return jsonify({"error": "Service not found."}), 404
    except sqlite3.IntegrityError:
        return jsonify({"error": "Cannot delete a service that has patient token records. Deactivate it instead."}), 409
    return jsonify({"message": "Consultation service deleted."}), 200


# ============================================================================
# Doctors CRUD
# ============================================================================
@hospital_bp.route("/api/doctors", methods=["GET"])
@hospital_admin_required
def list_doctors():
    hid = current_hospital_admin()["hospital_id"]
    db = get_op_db()
    rows = db.execute(
        """
        SELECT d.*, s.service_name, r.room_name
        FROM doctors d
        LEFT JOIN consultation_services s ON d.service_id = s.service_id
        LEFT JOIN consultation_rooms r ON d.room_id = r.room_id
        WHERE d.hospital_id = ?
        ORDER BY d.doctor_name ASC
        """,
        (hid,),
    ).fetchall()
    return jsonify({"doctors": [dict(r) for r in rows]}), 200


@hospital_bp.route("/api/doctors", methods=["POST"])
@hospital_admin_required
@op_csrf_required
def create_doctor():
    hid = current_hospital_admin()["hospital_id"]
    data = request.get_json(silent=True) or {}
    doctor_name = (data.get("doctor_name") or "").strip()
    specialization = (data.get("specialization") or "").strip()
    service_id = data.get("service_id") or None
    room_id = data.get("room_id") or None
    working_hours = (data.get("working_hours") or "09:00 - 18:00").strip()
    availability_status = (data.get("availability_status") or "Available").strip()
    try:
        expected_duration_mins = int(data.get("expected_duration_mins", 10))
    except (TypeError, ValueError):
        return jsonify({"error": "Expected duration must be an integer."}), 400

    if len(doctor_name) < 2:
        return jsonify({"error": "Doctor name must be at least 2 characters."}), 400
    if len(specialization) < 2:
        return jsonify({"error": "Specialization is required."}), 400
    if availability_status not in ("Available", "In Consultation", "On Break", "Unavailable"):
        return jsonify({"error": "Invalid availability status."}), 400
    if not (2 <= expected_duration_mins <= 180):
        return jsonify({"error": "Expected duration must be between 2 and 180 minutes."}), 400

    db = get_op_db()
    if service_id:
        svc = db.execute(
            "SELECT service_id FROM consultation_services WHERE service_id = ? AND hospital_id = ?",
            (int(service_id), hid),
        ).fetchone()
        if not svc:
            return jsonify({"error": "Selected consultation service does not belong to your hospital."}), 400
    if room_id:
        rm = db.execute(
            "SELECT room_id FROM consultation_rooms WHERE room_id = ? AND hospital_id = ?",
            (int(room_id), hid),
        ).fetchone()
        if not rm:
            return jsonify({"error": "Selected consultation room does not belong to your hospital."}), 400

    with op_transaction(db):
        cur = db.execute(
            """
            INSERT INTO doctors (
                hospital_id, doctor_name, specialization, service_id, room_id,
                working_hours, expected_duration_mins, availability_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                hid,
                doctor_name,
                specialization,
                int(service_id) if service_id else None,
                int(room_id) if room_id else None,
                working_hours,
                expected_duration_mins,
                availability_status,
            ),
        )
        doctor_id = cur.lastrowid
        if service_id:
            recalculate_hospital_waiting_queue(db, hid, int(service_id))

    row = db.execute(
        """
        SELECT d.*, s.service_name, r.room_name
        FROM doctors d
        LEFT JOIN consultation_services s ON d.service_id = s.service_id
        LEFT JOIN consultation_rooms r ON d.room_id = r.room_id
        WHERE d.doctor_id = ?
        """,
        (doctor_id,),
    ).fetchone()
    return jsonify({"message": "Doctor added.", "doctor": dict(row)}), 201


@hospital_bp.route("/api/doctors/<int:doctor_id>", methods=["PUT"])
@hospital_admin_required
@op_csrf_required
def update_doctor(doctor_id):
    hid = current_hospital_admin()["hospital_id"]
    data = request.get_json(silent=True) or {}
    db = get_op_db()
    existing = db.execute(
        "SELECT * FROM doctors WHERE doctor_id = ? AND hospital_id = ?",
        (doctor_id, hid),
    ).fetchone()
    if not existing:
        return jsonify({"error": "Doctor not found."}), 404

    doctor_name = (data.get("doctor_name") or existing["doctor_name"]).strip()
    specialization = (data.get("specialization") or existing["specialization"]).strip()
    service_id = data["service_id"] if "service_id" in data else existing["service_id"]
    room_id = data["room_id"] if "room_id" in data else existing["room_id"]
    working_hours = (data.get("working_hours") or existing["working_hours"]).strip()
    availability_status = (data.get("availability_status") or existing["availability_status"]).strip()
    if availability_status not in ("Available", "In Consultation", "On Break", "Unavailable"):
        return jsonify({"error": "Invalid availability status."}), 400
    try:
        expected_duration_mins = int(data.get("expected_duration_mins", existing["expected_duration_mins"]))
    except (TypeError, ValueError):
        return jsonify({"error": "Expected duration must be an integer."}), 400

    with op_transaction(db):
        db.execute(
            """
            UPDATE doctors
            SET doctor_name = ?, specialization = ?, service_id = ?, room_id = ?,
                working_hours = ?, expected_duration_mins = ?, availability_status = ?
            WHERE doctor_id = ? AND hospital_id = ?
            """,
            (
                doctor_name,
                specialization,
                int(service_id) if service_id else None,
                int(room_id) if room_id else None,
                working_hours,
                expected_duration_mins,
                availability_status,
                doctor_id,
                hid,
            ),
        )
        if service_id:
            recalculate_hospital_waiting_queue(db, hid, int(service_id))

    row = db.execute(
        """
        SELECT d.*, s.service_name, r.room_name
        FROM doctors d
        LEFT JOIN consultation_services s ON d.service_id = s.service_id
        LEFT JOIN consultation_rooms r ON d.room_id = r.room_id
        WHERE d.doctor_id = ?
        """,
        (doctor_id,),
    ).fetchone()
    return jsonify({"message": "Doctor updated.", "doctor": dict(row)}), 200


@hospital_bp.route("/api/doctors/<int:doctor_id>", methods=["DELETE"])
@hospital_admin_required
@op_csrf_required
def delete_doctor(doctor_id):
    hid = current_hospital_admin()["hospital_id"]
    db = get_op_db()
    with op_transaction(db):
        cur = db.execute("DELETE FROM doctors WHERE doctor_id = ? AND hospital_id = ?", (doctor_id, hid))
        if cur.rowcount == 0:
            return jsonify({"error": "Doctor not found."}), 404
    return jsonify({"message": "Doctor removed."}), 200


# ============================================================================
# Consultation Rooms CRUD
# ============================================================================
@hospital_bp.route("/api/rooms", methods=["GET"])
@hospital_admin_required
def list_rooms():
    hid = current_hospital_admin()["hospital_id"]
    db = get_op_db()
    rows = db.execute(
        """
        SELECT r.*, s.service_name,
               GROUP_CONCAT(d.doctor_name, ', ') AS assigned_doctors,
               (SELECT t.token_number FROM tokens t
                WHERE t.room_id = r.room_id AND t.status IN ('Called', 'In Consultation')
                ORDER BY t.token_id DESC LIMIT 1) AS active_token_number
        FROM consultation_rooms r
        LEFT JOIN consultation_services s ON r.service_id = s.service_id
        LEFT JOIN doctors d ON d.room_id = r.room_id AND d.hospital_id = r.hospital_id
        WHERE r.hospital_id = ?
        GROUP BY r.room_id
        ORDER BY r.room_name ASC
        """,
        (hid,),
    ).fetchall()
    return jsonify({"rooms": [dict(r) for r in rows]}), 200


@hospital_bp.route("/api/rooms", methods=["POST"])
@hospital_admin_required
@op_csrf_required
def create_room():
    hid = current_hospital_admin()["hospital_id"]
    data = request.get_json(silent=True) or {}
    room_name = (data.get("room_name") or "").strip()
    service_id = data.get("service_id") or None
    is_available = 1 if data.get("is_available", True) in (True, 1, "1", "true") else 0
    if len(room_name) < 2:
        return jsonify({"error": "Room name must be at least 2 characters."}), 400

    db = get_op_db()
    try:
        with op_transaction(db):
            cur = db.execute(
                """
                INSERT INTO consultation_rooms (hospital_id, room_name, service_id, is_available)
                VALUES (?, ?, ?, ?)
                """,
                (hid, room_name, int(service_id) if service_id else None, is_available),
            )
            room_id = cur.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"error": "A consultation room with this name already exists."}), 409

    row = db.execute("SELECT * FROM consultation_rooms WHERE room_id = ?", (room_id,)).fetchone()
    return jsonify({"message": "Consultation room added.", "room": dict(row)}), 201


@hospital_bp.route("/api/rooms/<int:room_id>", methods=["PUT"])
@hospital_admin_required
@op_csrf_required
def update_room(room_id):
    hid = current_hospital_admin()["hospital_id"]
    data = request.get_json(silent=True) or {}
    db = get_op_db()
    existing = db.execute(
        "SELECT * FROM consultation_rooms WHERE room_id = ? AND hospital_id = ?",
        (room_id, hid),
    ).fetchone()
    if not existing:
        return jsonify({"error": "Room not found."}), 404

    room_name = (data.get("room_name") or existing["room_name"]).strip()
    service_id = data["service_id"] if "service_id" in data else existing["service_id"]
    is_available = (
        1 if data.get("is_available") in (True, 1, "1", "true") else 0
        if "is_available" in data
        else existing["is_available"]
    )
    try:
        with op_transaction(db):
            db.execute(
                """
                UPDATE consultation_rooms
                SET room_name = ?, service_id = ?, is_available = ?
                WHERE room_id = ? AND hospital_id = ?
                """,
                (room_name, int(service_id) if service_id else None, is_available, room_id, hid),
            )
    except sqlite3.IntegrityError:
        return jsonify({"error": "Another room with this name already exists."}), 409

    row = db.execute("SELECT * FROM consultation_rooms WHERE room_id = ?", (room_id,)).fetchone()
    return jsonify({"message": "Room updated.", "room": dict(row)}), 200


@hospital_bp.route("/api/rooms/<int:room_id>", methods=["DELETE"])
@hospital_admin_required
@op_csrf_required
def delete_room(room_id):
    hid = current_hospital_admin()["hospital_id"]
    db = get_op_db()
    with op_transaction(db):
        cur = db.execute("DELETE FROM consultation_rooms WHERE room_id = ? AND hospital_id = ?", (room_id, hid))
        if cur.rowcount == 0:
            return jsonify({"error": "Room not found."}), 404
    return jsonify({"message": "Room deleted."}), 200


# ============================================================================
# Walk-In Patient Registration & Sequential Token Generation
# ============================================================================
@hospital_bp.route("/api/patients/register", methods=["POST"])
@hospital_admin_required
@op_csrf_required
def register_walkin_patient():
    hid = current_hospital_admin()["hospital_id"]
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    phone = (data.get("phone") or "").strip() or None
    service_id = data.get("service_id")
    preferred_doctor_id = data.get("preferred_doctor_id") or None
    notes = (data.get("notes") or "").strip() or None
    patient_email = (data.get("patient_email") or "").strip().lower() or None

    if len(full_name) < 2:
        return jsonify({"error": "Patient name must be at least 2 characters."}), 400
    if not service_id:
        return jsonify({"error": "Consultation service is required."}), 400

    db = get_op_db()
    svc = db.execute(
        "SELECT service_id, service_name FROM consultation_services WHERE service_id = ? AND hospital_id = ? AND is_active = 1",
        (int(service_id), hid),
    ).fetchone()
    if not svc:
        return jsonify({"error": "Selected consultation service is invalid or inactive."}), 400

    if preferred_doctor_id:
        doc = db.execute(
            "SELECT doctor_id FROM doctors WHERE doctor_id = ? AND hospital_id = ?",
            (int(preferred_doctor_id), hid),
        ).fetchone()
        if not doc:
            return jsonify({"error": "Selected preferred doctor does not belong to this organization."}), 400

    patient_account_id = None
    if patient_email:
        pa = db.execute(
            "SELECT patient_account_id FROM patient_accounts WHERE email = ?",
            (patient_email,),
        ).fetchone()
        if pa:
            patient_account_id = pa["patient_account_id"]

    operating_date = datetime.now().strftime("%Y-%m-%d")
    tracking_code = f"QL-{secrets.token_hex(3).upper()}"

    with op_transaction(db, immediate=True):
        # Atomic sequence generation inside BEGIN IMMEDIATE transaction
        db.execute(
            """
            INSERT INTO token_sequences (hospital_id, service_id, operating_date, last_seq)
            VALUES (?, ?, ?, 1)
            ON CONFLICT(hospital_id, service_id, operating_date)
            DO UPDATE SET last_seq = last_seq + 1
            """,
            (hid, int(service_id), operating_date),
        )
        seq_row = db.execute(
            """
            SELECT last_seq FROM token_sequences
            WHERE hospital_id = ? AND service_id = ? AND operating_date = ?
            """,
            (hid, int(service_id), operating_date),
        ).fetchone()
        daily_seq = seq_row["last_seq"]
        token_number = f"{daily_seq:03d}"

        wp_cur = db.execute(
            """
            INSERT INTO walkin_patients (hospital_id, patient_account_id, full_name, phone, notes)
            VALUES (?, ?, ?, ?, ?)
            """,
            (hid, patient_account_id, full_name, phone, notes),
        )
        patient_id = wp_cur.lastrowid

        t_cur = db.execute(
            """
            INSERT INTO tokens (
                hospital_id, service_id, patient_id, patient_account_id,
                preferred_doctor_id, token_number, daily_seq, operating_date,
                tracking_code, status, notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Waiting', ?)
            """,
            (
                hid,
                int(service_id),
                patient_id,
                patient_account_id,
                int(preferred_doctor_id) if preferred_doctor_id else None,
                token_number,
                daily_seq,
                operating_date,
                tracking_code,
                notes,
            ),
        )
        token_id = t_cur.lastrowid
        recalculate_hospital_waiting_queue(db, hid, int(service_id))

        if patient_account_id:
            create_op_notification(
                db,
                "PATIENT",
                f"Token {token_number} Issued",
                f"Your token {token_number} for {svc['service_name']} has been registered. Tracking code: {tracking_code}.",
                hospital_id=hid,
                patient_account_id=patient_account_id,
            )

    token_row = db.execute(
        """
        SELECT t.*, s.service_name, wp.full_name AS patient_name
        FROM tokens t
        INNER JOIN consultation_services s ON t.service_id = s.service_id
        INNER JOIN walkin_patients wp ON t.patient_id = wp.patient_id
        WHERE t.token_id = ?
        """,
        (token_id,),
    ).fetchone()

    return jsonify({
        "message": f"Patient registered. Token {token_number} generated.",
        "token": dict(token_row),
    }), 201


# ============================================================================
# Live Queue Management
# ============================================================================
@hospital_bp.route("/api/queue", methods=["GET"])
@hospital_admin_required
def get_live_queue():
    hid = current_hospital_admin()["hospital_id"]
    service_id = request.args.get("service_id", "").strip()
    status_filter = request.args.get("status", "").strip()
    search = request.args.get("search", "").strip()

    db = get_op_db()
    sql = """
        SELECT
            t.token_id,
            t.hospital_id,
            t.service_id,
            s.service_name,
            s.expected_duration_mins,
            t.token_number,
            t.daily_seq,
            t.operating_date,
            t.tracking_code,
            t.status,
            t.estimated_wait_mins,
            t.notes,
            t.arrival_time,
            t.called_at,
            t.consultation_started_at,
            t.completed_at,
            wp.full_name AS patient_name,
            wp.phone AS patient_phone,
            t.preferred_doctor_id,
            pd.doctor_name AS preferred_doctor_name,
            t.assigned_doctor_id,
            ad.doctor_name AS assigned_doctor_name,
            t.room_id,
            r.room_name,
            ROUND(
                CASE
                    WHEN t.consultation_started_at IS NOT NULL THEN
                        (julianday(t.consultation_started_at) - julianday(t.arrival_time)) * 1440.0
                    ELSE
                        (julianday('now', 'localtime') - julianday(t.arrival_time)) * 1440.0
                END, 1
            ) AS waiting_minutes
        FROM tokens t
        INNER JOIN walkin_patients wp ON t.patient_id = wp.patient_id
        INNER JOIN consultation_services s ON t.service_id = s.service_id
        LEFT JOIN doctors pd ON t.preferred_doctor_id = pd.doctor_id
        LEFT JOIN doctors ad ON t.assigned_doctor_id = ad.doctor_id
        LEFT JOIN consultation_rooms r ON t.room_id = r.room_id
        WHERE t.hospital_id = ?
          AND t.operating_date = date('now', 'localtime')
    """
    params = [hid]

    if service_id:
        sql += " AND t.service_id = ?"
        params.append(int(service_id))
    if status_filter == "ACTIVE":
        sql += " AND t.status IN ('Waiting', 'Called', 'In Consultation')"
    elif status_filter:
        sql += " AND t.status = ?"
        params.append(status_filter)
    if search:
        sql += " AND (t.token_number LIKE ? OR wp.full_name LIKE ? OR t.tracking_code LIKE ?)"
        like = f"%{search}%"
        params.extend([like, like, like])

    sql += """
        ORDER BY
            CASE t.status
                WHEN 'In Consultation' THEN 1
                WHEN 'Called' THEN 2
                WHEN 'Waiting' THEN 3
                ELSE 4
            END,
            t.daily_seq ASC,
            t.token_id ASC
    """

    rows = db.execute(sql, params).fetchall()
    return jsonify({"queue": [dict(r) for r in rows]}), 200


VALID_TRANSITIONS = {
    "Waiting": {"Called", "In Consultation", "Missed", "Cancelled"},
    "Called": {"In Consultation", "Waiting", "Missed", "Cancelled"},
    "In Consultation": {"Completed", "Missed", "Cancelled"},
    "Missed": {"Waiting"},
    "Cancelled": {"Waiting"},
    "Completed": set(),
}


def _pick_doctor_for_token(db, hid, service_id, requested_doctor_id=None):
    """Pick a free doctor for the token, respecting preference or least workload."""
    if requested_doctor_id:
        doc = db.execute(
            """
            SELECT doctor_id, room_id, availability_status
            FROM doctors
            WHERE doctor_id = ? AND hospital_id = ?
            """,
            (int(requested_doctor_id), hid),
        ).fetchone()
        if doc:
            return doc["doctor_id"], doc["room_id"]

    # Prefer an Available doctor assigned to this service
    doc = db.execute(
        """
        SELECT d.doctor_id, d.room_id
        FROM doctors d
        WHERE d.hospital_id = ?
          AND d.service_id = ?
          AND d.availability_status = 'Available'
          AND NOT EXISTS (
              SELECT 1 FROM tokens t
              WHERE t.assigned_doctor_id = d.doctor_id
                AND t.status = 'In Consultation'
          )
        ORDER BY d.doctor_id ASC
        LIMIT 1
        """,
        (hid, service_id),
    ).fetchone()
    if doc:
        return doc["doctor_id"], doc["room_id"]
    return None, None


@hospital_bp.route("/api/queue/call-next", methods=["POST"])
@hospital_admin_required
@op_csrf_required
def call_next_patient():
    hid = current_hospital_admin()["hospital_id"]
    data = request.get_json(silent=True) or {}
    service_id = data.get("service_id") or None
    doctor_id = data.get("doctor_id") or None

    db = get_op_db()
    sql = """
        SELECT token_id, service_id, preferred_doctor_id, token_number
        FROM tokens
        WHERE hospital_id = ?
          AND operating_date = date('now', 'localtime')
          AND status = 'Waiting'
    """
    params = [hid]
    if service_id:
        sql += " AND service_id = ?"
        params.append(int(service_id))
    sql += " ORDER BY daily_seq ASC, token_id ASC LIMIT 1"

    nxt = db.execute(sql, params).fetchone()
    if not nxt:
        return jsonify({"error": "No waiting patients in the queue."}), 404

    assigned_doc_id, room_id = _pick_doctor_for_token(
        db, hid, nxt["service_id"], doctor_id or nxt["preferred_doctor_id"]
    )

    with op_transaction(db, immediate=True):
        db.execute(
            """
            UPDATE tokens
            SET status = 'Called',
                called_at = datetime('now', 'localtime'),
                assigned_doctor_id = COALESCE(?, assigned_doctor_id),
                room_id = COALESCE(?, room_id)
            WHERE token_id = ? AND hospital_id = ?
            """,
            (assigned_doc_id, room_id, nxt["token_id"], hid),
        )
        recalculate_hospital_waiting_queue(db, hid, nxt["service_id"])

    return jsonify({"message": f"Token {nxt['token_number']} called.", "token_id": nxt["token_id"]}), 200


@hospital_bp.route("/api/queue/<int:token_id>/status", methods=["POST"])
@hospital_admin_required
@op_csrf_required
def update_token_status(token_id):
    hid = current_hospital_admin()["hospital_id"]
    data = request.get_json(silent=True) or {}
    new_status = (data.get("status") or "").strip()
    doctor_id = data.get("doctor_id") or None

    db = get_op_db()
    tok = db.execute(
        "SELECT * FROM tokens WHERE token_id = ? AND hospital_id = ?",
        (token_id, hid),
    ).fetchone()
    if not tok:
        return jsonify({"error": "Token not found."}), 404

    old_status = tok["status"]
    if new_status not in VALID_TRANSITIONS.get(old_status, set()):
        return jsonify({"error": f"Invalid transition from {old_status} to {new_status}."}), 400

    try:
        with op_transaction(db, immediate=True):
            if new_status == "Called":
                doc_id, room_id = _pick_doctor_for_token(
                    db, hid, tok["service_id"], doctor_id or tok["assigned_doctor_id"] or tok["preferred_doctor_id"]
                )
                db.execute(
                    """
                    UPDATE tokens
                    SET status = 'Called',
                        called_at = COALESCE(called_at, datetime('now', 'localtime')),
                        assigned_doctor_id = COALESCE(?, assigned_doctor_id),
                        room_id = COALESCE(?, room_id)
                    WHERE token_id = ? AND hospital_id = ?
                    """,
                    (doc_id, room_id, token_id, hid),
                )

            elif new_status == "In Consultation":
                doc_id, room_id = _pick_doctor_for_token(
                    db, hid, tok["service_id"], doctor_id or tok["assigned_doctor_id"] or tok["preferred_doctor_id"]
                )
                # Ensure doctor is not already in another consultation
                if doc_id:
                    busy = db.execute(
                        """
                        SELECT token_number FROM tokens
                        WHERE assigned_doctor_id = ? AND status = 'In Consultation' AND token_id != ?
                        """,
                        (doc_id, token_id),
                    ).fetchone()
                    if busy:
                        return jsonify({"error": f"Doctor is already in consultation with token {busy['token_number']}."}), 409

                db.execute(
                    """
                    UPDATE tokens
                    SET status = 'In Consultation',
                        called_at = COALESCE(called_at, datetime('now', 'localtime')),
                        consultation_started_at = datetime('now', 'localtime'),
                        assigned_doctor_id = COALESCE(?, assigned_doctor_id),
                        room_id = COALESCE(?, room_id)
                    WHERE token_id = ? AND hospital_id = ?
                    """,
                    (doc_id, room_id, token_id, hid),
                )
                if doc_id:
                    db.execute(
                        "UPDATE doctors SET availability_status = 'In Consultation' WHERE doctor_id = ? AND hospital_id = ?",
                        (doc_id, hid),
                    )

            elif new_status == "Completed":
                db.execute(
                    """
                    UPDATE tokens
                    SET status = 'Completed',
                        completed_at = datetime('now', 'localtime')
                    WHERE token_id = ? AND hospital_id = ?
                    """,
                    (token_id, hid),
                )
                if tok["assigned_doctor_id"]:
                    db.execute(
                        "UPDATE doctors SET availability_status = 'Available' WHERE doctor_id = ? AND hospital_id = ?",
                        (tok["assigned_doctor_id"], hid),
                    )

            elif new_status in ("Missed", "Cancelled"):
                db.execute(
                    "UPDATE tokens SET status = ? WHERE token_id = ? AND hospital_id = ?",
                    (new_status, token_id, hid),
                )
                if old_status == "In Consultation" and tok["assigned_doctor_id"]:
                    db.execute(
                        "UPDATE doctors SET availability_status = 'Available' WHERE doctor_id = ? AND hospital_id = ?",
                        (tok["assigned_doctor_id"], hid),
                    )

            elif new_status == "Waiting":
                db.execute(
                    """
                    UPDATE tokens
                    SET status = 'Waiting',
                        called_at = NULL,
                        consultation_started_at = NULL
                    WHERE token_id = ? AND hospital_id = ?
                    """,
                    (token_id, hid),
                )

            recalculate_hospital_waiting_queue(db, hid, tok["service_id"])
    except sqlite3.IntegrityError as exc:
        return jsonify({"error": str(exc)}), 409

    return jsonify({"message": f"Token {tok['token_number']} marked as {new_status}."}), 200


# ============================================================================
# Waiting Room Display Board API
# ============================================================================
@hospital_bp.route("/api/display", methods=["GET"])
@hospital_admin_required
def api_display():
    hid = current_hospital_admin()["hospital_id"]
    db = get_op_db()
    serving = db.execute(
        """
        SELECT t.token_number, t.status, s.service_name, d.doctor_name, r.room_name
        FROM tokens t
        INNER JOIN consultation_services s ON t.service_id = s.service_id
        LEFT JOIN doctors d ON t.assigned_doctor_id = d.doctor_id
        LEFT JOIN consultation_rooms r ON t.room_id = r.room_id
        WHERE t.hospital_id = ?
          AND t.operating_date = date('now', 'localtime')
          AND t.status IN ('In Consultation', 'Called')
        ORDER BY CASE t.status WHEN 'Called' THEN 1 ELSE 2 END, t.token_id DESC
        """,
        (hid,),
    ).fetchall()

    waiting = db.execute(
        """
        SELECT t.token_number, s.service_name, t.estimated_wait_mins
        FROM tokens t
        INNER JOIN consultation_services s ON t.service_id = s.service_id
        WHERE t.hospital_id = ?
          AND t.operating_date = date('now', 'localtime')
          AND t.status = 'Waiting'
        ORDER BY t.daily_seq ASC, t.token_id ASC
        LIMIT 12
        """,
        (hid,),
    ).fetchall()

    return jsonify({
        "serving": [dict(r) for r in serving],
        "waiting": [dict(r) for r in waiting],
    }), 200


# ============================================================================
# Hospital Analytics API
# ============================================================================
@hospital_bp.route("/api/analytics", methods=["GET"])
@hospital_admin_required
def api_analytics():
    hid = current_hospital_admin()["hospital_id"]
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()
    service_id = request.args.get("service_id", "").strip()

    db = get_op_db()
    where = ["t.hospital_id = ?"]
    params = [hid]
    if date_from:
        where.append("t.operating_date >= ?")
        params.append(date_from)
    if date_to:
        where.append("t.operating_date <= ?")
        params.append(date_to)
    if service_id:
        where.append("t.service_id = ?")
        params.append(int(service_id))

    where_sql = " AND ".join(where)

    summary = db.execute(
        f"""
        SELECT
            COUNT(*) AS total_patients,
            COUNT(CASE WHEN t.status = 'Waiting' THEN 1 END) AS current_queue_length,
            COUNT(CASE WHEN t.status = 'Completed' THEN 1 END) AS completed_consultations,
            ROUND(AVG(
                CASE WHEN t.status = 'Completed' AND t.consultation_started_at IS NOT NULL
                THEN (julianday(t.consultation_started_at) - julianday(t.arrival_time)) * 1440.0
                END
            ), 1) AS avg_actual_wait_mins,
            ROUND(AVG(
                CASE WHEN t.status = 'Completed' AND t.consultation_started_at IS NOT NULL AND t.completed_at IS NOT NULL
                THEN (julianday(t.completed_at) - julianday(t.consultation_started_at)) * 1440.0
                END
            ), 1) AS avg_consult_duration_mins,
            ROUND(MAX(
                CASE WHEN t.status = 'Waiting' AND t.operating_date = date('now', 'localtime')
                THEN (julianday('now', 'localtime') - julianday(t.arrival_time)) * 1440.0
                END
            ), 1) AS longest_current_wait_mins
        FROM tokens t
        WHERE {where_sql}
        """,
        params,
    ).fetchone()

    hourly = db.execute(
        f"""
        SELECT CAST(strftime('%H', t.arrival_time) AS INTEGER) AS hr,
               COUNT(*) AS count
        FROM tokens t
        WHERE {where_sql}
        GROUP BY hr
        ORDER BY hr ASC
        """,
        params,
    ).fetchall()

    daily = db.execute(
        f"""
        SELECT t.operating_date, COUNT(*) AS count
        FROM tokens t
        WHERE {where_sql}
        GROUP BY t.operating_date
        ORDER BY t.operating_date ASC
        LIMIT 30
        """,
        params,
    ).fetchall()

    by_service = db.execute(
        f"""
        SELECT s.service_name, COUNT(*) AS count
        FROM tokens t
        INNER JOIN consultation_services s ON t.service_id = s.service_id
        WHERE {where_sql}
        GROUP BY s.service_id, s.service_name
        ORDER BY count DESC
        """,
        params,
    ).fetchall()

    doctor_workload = db.execute(
        """
        SELECT d.doctor_id, d.doctor_name, d.specialization, d.availability_status,
               COUNT(CASE WHEN t.status = 'Completed' THEN 1 END) AS completed_count,
               COUNT(CASE WHEN t.status IN ('Called', 'In Consultation') THEN 1 END) AS active_count,
               ROUND(AVG(
                   CASE WHEN t.status = 'Completed' AND t.consultation_started_at IS NOT NULL AND t.completed_at IS NOT NULL
                   THEN (julianday(t.completed_at) - julianday(t.consultation_started_at)) * 1440.0
                   END
               ), 1) AS avg_consult_mins
        FROM doctors d
        LEFT JOIN tokens t ON d.doctor_id = t.assigned_doctor_id AND t.hospital_id = d.hospital_id
        WHERE d.hospital_id = ?
        GROUP BY d.doctor_id, d.doctor_name, d.specialization, d.availability_status
        ORDER BY completed_count DESC, d.doctor_name ASC
        """,
        (hid,),
    ).fetchall()

    crowd = compute_crowd_and_peak_analysis(db, hid, int(service_id) if service_id else None)

    return jsonify({
        "summary": {
            "total_patients": summary["total_patients"] or 0,
            "current_queue_length": summary["current_queue_length"] or 0,
            "completed_consultations": summary["completed_consultations"] or 0,
            "avg_actual_wait_mins": summary["avg_actual_wait_mins"],
            "avg_consult_duration_mins": summary["avg_consult_duration_mins"],
            "longest_current_wait_mins": summary["longest_current_wait_mins"],
        },
        "hourly_arrivals": [dict(r) for r in hourly],
        "daily_arrivals": [dict(r) for r in daily],
        "service_distribution": [dict(r) for r in by_service],
        "doctor_workload": [dict(r) for r in doctor_workload],
        "crowd_analysis": crowd,
    }), 200


# ============================================================================
# Hospital Settings & Admin Profile
# ============================================================================
@hospital_bp.route("/api/settings", methods=["GET"])
@hospital_admin_required
def get_settings():
    hid = current_hospital_admin()["hospital_id"]
    db = get_op_db()
    row = db.execute("SELECT * FROM hospitals WHERE hospital_id = ?", (hid,)).fetchone()
    return jsonify({"hospital": dict(row)}), 200


@hospital_bp.route("/api/settings", methods=["PUT"])
@hospital_admin_required
@op_csrf_required
def update_settings():
    hid = current_hospital_admin()["hospital_id"]
    data = request.get_json(silent=True) or {}
    db = get_op_db()
    existing = db.execute("SELECT * FROM hospitals WHERE hospital_id = ?", (hid,)).fetchone()

    name = (data.get("name") or existing["name"]).strip()
    org_type = (data.get("org_type") or existing["org_type"]).strip()
    phone = (data.get("phone") or existing["phone"]).strip()
    city = (data.get("city") or existing["city"]).strip()
    locality = (data.get("locality") or existing["locality"]).strip()
    address = (data.get("address") or existing["address"]).strip()
    opening_time = (data.get("opening_time") or existing["opening_time"]).strip()
    closing_time = (data.get("closing_time") or existing["closing_time"]).strip()
    working_days = (data.get("working_days") or existing["working_days"]).strip()
    is_open_override = data.get("is_open_override", existing["is_open_override"])
    if is_open_override in ("", "auto", None):
        is_open_override = None
    else:
        is_open_override = 1 if str(is_open_override) in ("1", "true", "True") else 0

    if org_type not in ("Hospital", "Clinic"):
        return jsonify({"error": "Organization type must be Hospital or Clinic."}), 400

    with op_transaction(db):
        db.execute(
            """
            UPDATE hospitals
            SET name = ?, org_type = ?, phone = ?, city = ?, locality = ?, address = ?,
                opening_time = ?, closing_time = ?, working_days = ?, is_open_override = ?,
                updated_at = datetime('now', 'localtime')
            WHERE hospital_id = ?
            """,
            (name, org_type, phone, city, locality, address, opening_time, closing_time, working_days, is_open_override, hid),
        )

    row = db.execute("SELECT * FROM hospitals WHERE hospital_id = ?", (hid,)).fetchone()
    return jsonify({"message": "Hospital settings saved.", "hospital": dict(row)}), 200


@hospital_bp.route("/api/profile", methods=["PUT"])
@hospital_admin_required
@op_csrf_required
def update_admin_profile():
    admin = current_hospital_admin()
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or admin["full_name"]).strip()
    phone = data.get("phone", admin["phone"])
    if phone is not None:
        phone = phone.strip() or None
    new_password = data.get("new_password") or ""

    if len(full_name) < 2:
        return jsonify({"error": "Full name must be at least 2 characters."}), 400

    db = get_op_db()
    with op_transaction(db):
        if new_password:
            if len(new_password) < 6:
                return jsonify({"error": "New password must be at least 6 characters."}), 400
            pw_hash = generate_password_hash(new_password, method="pbkdf2:sha256")
            db.execute(
                "UPDATE hospital_admins SET full_name = ?, phone = ?, password_hash = ? WHERE admin_id = ?",
                (full_name, phone, pw_hash, admin["admin_id"]),
            )
        else:
            db.execute(
                "UPDATE hospital_admins SET full_name = ?, phone = ? WHERE admin_id = ?",
                (full_name, phone, admin["admin_id"]),
            )
    return jsonify({"message": "Profile updated."}), 200
