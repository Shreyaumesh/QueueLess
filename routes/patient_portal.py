from datetime import datetime, timedelta
from flask import Blueprint, jsonify, render_template, request
from werkzeug.security import generate_password_hash
from database.hospital_db import get_op_db, op_transaction
from routes.op_auth_utils import (
    current_patient_account,
    get_op_csrf_token,
    op_csrf_required,
    patient_required,
)
from services.hospital_optimization import (
    compute_crowd_and_peak_analysis,
    estimate_service_wait,
    is_hospital_currently_open,
)

patient_bp = Blueprint("patient", __name__, url_prefix="/patient")


def _render_patient(template_name, active_page, **ctx):
    get_op_csrf_token()
    patient = current_patient_account()
    return render_template(template_name, active_page=active_page, patient=patient, **ctx)


# ============================================================================
# Patient Page Routes
# ============================================================================
@patient_bp.route("/home")
@patient_required
def home_page():
    return _render_patient("patient/home.html", "home")


@patient_bp.route("/hospital/<int:hospital_id>")
@patient_required
def hospital_detail_page(hospital_id):
    return _render_patient("patient/hospital_detail.html", "live_queue", hospital_id=hospital_id)


@patient_bp.route("/track")
@patient_required
def track_page():
    return _render_patient("patient/track.html", "track")


@patient_bp.route("/visits")
@patient_required
def visits_page():
    return _render_patient("patient/visits.html", "visits")


@patient_bp.route("/profile")
@patient_required
def profile_page():
    return _render_patient("patient/profile.html", "profile")


# ============================================================================
# Patient Discovery & Live Queue APIs (Public/Aggregate Only - No Private Info)
# ============================================================================
@patient_bp.route("/api/hospitals", methods=["GET"])
@patient_required
def search_hospitals():
    q = (request.args.get("q") or "").strip().lower()
    org_type = (request.args.get("org_type") or "").strip()
    service_filter = (request.args.get("service") or "").strip().lower()
    open_only = request.args.get("open_only") == "1"
    doctor_available = request.args.get("doctor_available") == "1"
    max_wait_raw = (request.args.get("max_wait") or "").strip()
    max_wait = int(max_wait_raw) if max_wait_raw.isdigit() else None

    db = get_op_db()
    hospitals = db.execute(
        """
        SELECT hospital_id, name, org_type, city, locality, address, phone,
               opening_time, closing_time, working_days, is_open_override
        FROM hospitals
        ORDER BY name ASC
        """
    ).fetchall()

    results = []
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for h in hospitals:
        if org_type and h["org_type"] != org_type:
            continue

        is_open = is_hospital_currently_open(h)
        if open_only and not is_open:
            continue

        svc_rows = db.execute(
            """
            SELECT service_id, service_name, description, expected_duration_mins, working_hours
            FROM consultation_services
            WHERE hospital_id = ? AND is_active = 1
            ORDER BY service_name ASC
            """,
            (h["hospital_id"],),
        ).fetchall()

        services_info = []
        any_doctor_avail = False
        matches_service = not service_filter

        for s in svc_rows:
            if service_filter and service_filter in s["service_name"].lower():
                matches_service = True
            est = estimate_service_wait(db, h["hospital_id"], s["service_id"])
            if est:
                if est["active_doctors"] > 0:
                    any_doctor_avail = True
                services_info.append({
                    "service_id": s["service_id"],
                    "service_name": s["service_name"],
                    "expected_duration_mins": s["expected_duration_mins"],
                    "waiting_count": est["waiting_count"],
                    "active_doctors": est["active_doctors"],
                    "available_doctors": est["available_doctors"],
                    "predicted_wait_mins": est["predicted_wait_mins"],
                    "status_label": est["status_label"],
                    "estimate_source": est["estimate_source"],
                })

        if service_filter and not matches_service:
            continue

        if q:
            haystack = " ".join([
                h["name"],
                h["city"],
                h["locality"],
                h["address"],
                " ".join(sv["service_name"] for sv in services_info),
            ]).lower()
            if q not in haystack:
                continue

        if doctor_available and not any_doctor_avail:
            continue

        if max_wait is not None:
            valid_waits = [sv["predicted_wait_mins"] for sv in services_info if sv["predicted_wait_mins"] is not None]
            if not valid_waits or min(valid_waits) > max_wait:
                continue

        results.append({
            "hospital_id": h["hospital_id"],
            "name": h["name"],
            "org_type": h["org_type"],
            "city": h["city"],
            "locality": h["locality"],
            "address": h["address"],
            "opening_time": h["opening_time"],
            "closing_time": h["closing_time"],
            "working_days": h["working_days"],
            "is_open": is_open,
            "services": services_info,
            "last_updated": now_str,
        })

    return jsonify({"hospitals": results, "total_registered": len(hospitals)}), 200


@patient_bp.route("/api/hospitals/<int:hospital_id>", methods=["GET"])
@patient_required
def hospital_live_detail(hospital_id):
    db = get_op_db()
    h = db.execute(
        """
        SELECT hospital_id, name, org_type, city, locality, address, phone,
               opening_time, closing_time, working_days, is_open_override
        FROM hospitals
        WHERE hospital_id = ?
        """,
        (hospital_id,),
    ).fetchone()
    if not h:
        return jsonify({"error": "Hospital or clinic not found."}), 404

    services = db.execute(
        """
        SELECT service_id, service_name, description, expected_duration_mins, working_hours
        FROM consultation_services
        WHERE hospital_id = ? AND is_active = 1
        ORDER BY service_name ASC
        """,
        (hospital_id,),
    ).fetchall()

    req_svc = request.args.get("service_id", "").strip()
    selected_service_id = int(req_svc) if req_svc.isdigit() else (services[0]["service_id"] if services else None)

    estimate = None
    doctors = []
    crowd = None
    queue_overview = {"waiting": 0, "in_consultation": 0, "completed_today": 0}
    current_token = None

    if selected_service_id:
        estimate = estimate_service_wait(db, hospital_id, selected_service_id)
        doc_rows = db.execute(
            """
            SELECT d.doctor_id, d.doctor_name, d.specialization, d.working_hours,
                   d.availability_status, r.room_name
            FROM doctors d
            LEFT JOIN consultation_rooms r ON d.room_id = r.room_id
            WHERE d.hospital_id = ? AND d.service_id = ?
            ORDER BY d.doctor_name ASC
            """,
            (hospital_id, selected_service_id),
        ).fetchall()
        doctors = [dict(d) for d in doc_rows]

        ov = db.execute(
            """
            SELECT
                COUNT(CASE WHEN status = 'Waiting' THEN 1 END) AS waiting,
                COUNT(CASE WHEN status IN ('Called', 'In Consultation') THEN 1 END) AS in_consultation,
                COUNT(CASE WHEN status = 'Completed' THEN 1 END) AS completed_today
            FROM tokens
            WHERE hospital_id = ?
              AND service_id = ?
              AND operating_date = date('now', 'localtime')
            """,
            (hospital_id, selected_service_id),
        ).fetchone()
        queue_overview = {
            "waiting": ov["waiting"] or 0,
            "in_consultation": ov["in_consultation"] or 0,
            "completed_today": ov["completed_today"] or 0,
        }

        cur_tok = db.execute(
            """
            SELECT token_number, status
            FROM tokens
            WHERE hospital_id = ?
              AND service_id = ?
              AND operating_date = date('now', 'localtime')
              AND status IN ('In Consultation', 'Called')
            ORDER BY CASE status WHEN 'In Consultation' THEN 1 ELSE 2 END, token_id DESC
            LIMIT 1
            """,
            (hospital_id, selected_service_id),
        ).fetchone()
        if cur_tok:
            current_token = cur_tok["token_number"]

        crowd = compute_crowd_and_peak_analysis(db, hospital_id, selected_service_id)

    return jsonify({
        "hospital": {
            "hospital_id": h["hospital_id"],
            "name": h["name"],
            "org_type": h["org_type"],
            "city": h["city"],
            "locality": h["locality"],
            "address": h["address"],
            "phone": h["phone"],
            "opening_time": h["opening_time"],
            "closing_time": h["closing_time"],
            "working_days": h["working_days"],
            "is_open": is_hospital_currently_open(h),
        },
        "services": [dict(s) for s in services],
        "selected_service_id": selected_service_id,
        "estimate": estimate,
        "current_token": current_token,
        "queue_overview": queue_overview,
        "doctors": doctors,
        "crowd_analysis": crowd,
        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }), 200


@patient_bp.route("/api/track", methods=["GET"])
@patient_required
def track_token():
    code = (request.args.get("code") or "").strip().upper()
    if not code:
        return jsonify({"error": "Please enter your private tracking code."}), 400

    db = get_op_db()
    tok = db.execute(
        """
        SELECT t.token_id, t.hospital_id, t.service_id, t.token_number, t.tracking_code,
               t.status, t.estimated_wait_mins, t.arrival_time, t.called_at,
               t.consultation_started_at, t.completed_at, t.preferred_doctor_id,
               h.name AS hospital_name, h.locality, h.city,
               s.service_name,
               d.doctor_name AS assigned_doctor_name,
               r.room_name
        FROM tokens t
        INNER JOIN hospitals h ON t.hospital_id = h.hospital_id
        INNER JOIN consultation_services s ON t.service_id = s.service_id
        LEFT JOIN doctors d ON t.assigned_doctor_id = d.doctor_id
        LEFT JOIN consultation_rooms r ON t.room_id = r.room_id
        WHERE t.tracking_code = ?
        """,
        (code,),
    ).fetchone()
    if not tok:
        return jsonify({"error": "No visit found for this tracking code."}), 404

    now = datetime.now()
    already_waited_mins = 0
    if tok["arrival_time"]:
        try:
            arr_dt = datetime.strptime(tok["arrival_time"], "%Y-%m-%d %H:%M:%S")
            already_waited_mins = max(0, round((now - arr_dt).total_seconds() / 60.0))
        except ValueError:
            already_waited_mins = 0

    people_ahead = 0
    predicted_wait = tok["estimated_wait_mins"]
    expected_turn_time = None
    wait_message = ""

    if tok["status"] == "Waiting":
        est = estimate_service_wait(
            db,
            tok["hospital_id"],
            tok["service_id"],
            target_token_id=tok["token_id"],
            preferred_doctor_id=tok["preferred_doctor_id"],
        )
        if est:
            people_ahead = est["people_ahead"]
            predicted_wait = est["predicted_wait_mins"]
            if predicted_wait is not None:
                expected_turn_time = (now + timedelta(minutes=predicted_wait)).strftime("%I:%M %p")
                wait_message = f"Estimated wait: ~{predicted_wait} min(s) (expected turn around {expected_turn_time})"
            else:
                wait_message = est.get("status_label") or "Doctor currently unavailable"
    elif tok["status"] == "Called":
        predicted_wait = 0
        wait_message = "Your token has been called! Please proceed to the consultation room."
    elif tok["status"] == "In Consultation":
        predicted_wait = 0
        wait_message = "Your consultation is currently in progress."
    elif tok["status"] == "Completed":
        predicted_wait = 0
        wait_message = "Your consultation is completed."
    else:
        wait_message = f"Current token status: {tok['status']}"

    return jsonify({
        "token": {
            "token_number": tok["token_number"],
            "tracking_code": tok["tracking_code"],
            "hospital_name": tok["hospital_name"],
            "city": tok["city"],
            "locality": tok["locality"],
            "service_name": tok["service_name"],
            "assigned_doctor_name": tok["assigned_doctor_name"],
            "room_name": tok["room_name"],
            "status": tok["status"],
            "people_ahead": people_ahead,
            "estimated_wait_mins": predicted_wait,
            "expected_turn_time": expected_turn_time,
            "already_waited_mins": already_waited_mins,
            "wait_message": wait_message,
            "arrival_time": tok["arrival_time"],
            "last_updated": now.strftime("%Y-%m-%d %H:%M:%S"),
        }
    }), 200


@patient_bp.route("/api/my-visits", methods=["GET"])
@patient_required
def my_visits():
    patient = current_patient_account()
    db = get_op_db()
    rows = db.execute(
        """
        SELECT t.token_number, t.tracking_code, t.operating_date, t.status,
               t.estimated_wait_mins, t.arrival_time, t.completed_at,
               h.name AS hospital_name, h.city, h.locality,
               s.service_name, d.doctor_name AS assigned_doctor_name, r.room_name
        FROM tokens t
        INNER JOIN hospitals h ON t.hospital_id = h.hospital_id
        INNER JOIN consultation_services s ON t.service_id = s.service_id
        LEFT JOIN doctors d ON t.assigned_doctor_id = d.doctor_id
        LEFT JOIN consultation_rooms r ON t.room_id = r.room_id
        WHERE t.patient_account_id = ?
        ORDER BY t.token_id DESC
        LIMIT 50
        """,
        (patient["patient_account_id"],),
    ).fetchall()
    return jsonify({"visits": [dict(r) for r in rows]}), 200


@patient_bp.route("/api/profile", methods=["PUT"])
@patient_required
@op_csrf_required
def update_patient_profile():
    patient = current_patient_account()
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or patient["full_name"]).strip()
    city = (data.get("city") if "city" in data else patient["city"])
    locality = (data.get("locality") if "locality" in data else patient["locality"])
    phone = (data.get("phone") if "phone" in data else patient["phone"])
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
                """
                UPDATE patient_accounts
                SET full_name = ?, city = ?, locality = ?, phone = ?, password_hash = ?
                WHERE patient_account_id = ?
                """,
                (full_name, city, locality, phone, pw_hash, patient["patient_account_id"]),
            )
        else:
            db.execute(
                """
                UPDATE patient_accounts
                SET full_name = ?, city = ?, locality = ?, phone = ?
                WHERE patient_account_id = ?
                """,
                (full_name, city, locality, phone, patient["patient_account_id"]),
            )
    return jsonify({"message": "Profile updated."}), 200
