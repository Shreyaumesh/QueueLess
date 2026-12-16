from datetime import datetime, timedelta
import statistics


def is_hospital_currently_open(hospital_row, now=None):
    """Determine if a hospital/clinic is currently open based on override or schedule."""
    if hospital_row["is_open_override"] is not None:
        return bool(hospital_row["is_open_override"] == 1)

    now = now or datetime.now()
    day_abbr = now.strftime("%a")  # Mon, Tue, ...
    working_days = [d.strip() for d in (hospital_row["working_days"] or "").split(",") if d.strip()]
    if working_days and day_abbr not in working_days:
        return False

    open_t = (hospital_row["opening_time"] or "09:00").strip()
    close_t = (hospital_row["closing_time"] or "18:00").strip()
    cur_t = now.strftime("%H:%M")
    if open_t <= close_t:
        return open_t <= cur_t <= close_t
    # Overnight schedule fallback
    return cur_t >= open_t or cur_t <= close_t


def get_service_duration_stats(db, hospital_id, service_id, default_mins):
    """
    Compute historical median consultation duration from completed tokens for this
    hospital and service. Falls back to configured expected_duration_mins when < 3 samples.
    """
    rows = db.execute(
        """
        SELECT (julianday(completed_at) - julianday(consultation_started_at)) * 1440.0 AS dur
        FROM tokens
        WHERE hospital_id = ?
          AND service_id = ?
          AND status = 'Completed'
          AND consultation_started_at IS NOT NULL
          AND completed_at IS NOT NULL
        """,
        (hospital_id, service_id),
    ).fetchall()
    durs = [r["dur"] for r in rows if r["dur"] is not None and 1.0 <= r["dur"] <= 180.0]
    if len(durs) >= 3:
        return round(statistics.median(durs), 1), "historical_median", len(durs)
    return float(default_mins), "configured", len(durs)


def estimate_service_wait(db, hospital_id, service_id, target_token_id=None, preferred_doctor_id=None):
    """
    Capacity-aware waiting-time estimation for a hospital's consultation service.
    Allocates waiting patients across active doctors (Available / In Consultation),
    accounting for remaining consultation duration of ongoing visits.
    """
    hospital = db.execute(
        "SELECT hospital_id, name, opening_time, closing_time, working_days, is_open_override FROM hospitals WHERE hospital_id = ?",
        (hospital_id,),
    ).fetchone()
    svc = db.execute(
        """
        SELECT service_id, service_name, expected_duration_mins, is_active
        FROM consultation_services
        WHERE hospital_id = ? AND service_id = ?
        """,
        (hospital_id, service_id),
    ).fetchone()
    if not hospital or not svc:
        return None

    is_open = is_hospital_currently_open(hospital)
    est_dur, estimate_source, sample_count = get_service_duration_stats(
        db, hospital_id, service_id, svc["expected_duration_mins"]
    )

    # Eligible doctors: assigned to this service and currently active (Available or In Consultation)
    active_doctors = db.execute(
        """
        SELECT doctor_id, doctor_name, specialization, room_id, expected_duration_mins, availability_status
        FROM doctors
        WHERE hospital_id = ?
          AND service_id = ?
          AND availability_status IN ('Available', 'In Consultation')
        ORDER BY doctor_id ASC
        """,
        (hospital_id, service_id),
    ).fetchall()

    waiting_rows = db.execute(
        """
        SELECT token_id, preferred_doctor_id, arrival_time
        FROM tokens
        WHERE hospital_id = ?
          AND service_id = ?
          AND operating_date = date('now', 'localtime')
          AND status = 'Waiting'
        ORDER BY daily_seq ASC, token_id ASC
        """,
        (hospital_id, service_id),
    ).fetchall()

    waiting_count = len(waiting_rows)

    if not active_doctors:
        return {
            "hospital_id": hospital_id,
            "service_id": service_id,
            "service_name": svc["service_name"],
            "is_open": is_open,
            "waiting_count": waiting_count,
            "people_ahead": waiting_count,
            "active_doctors": 0,
            "available_doctors": 0,
            "predicted_wait_mins": None,
            "status_label": "Doctor currently unavailable" if is_open else "Currently closed",
            "estimate_source": estimate_source,
            "duration_mins_used": est_dur,
            "sample_count": sample_count,
            "recommended_doctor_id": None,
            "recommended_doctor_name": None,
            "disclaimer": "Estimates are approximate and update live as consultations progress.",
        }

    now = datetime.now()
    doc_free_at = {}
    doc_dur = {}
    doc_names = {}
    available_now = 0

    for d in active_doctors:
        did = d["doctor_id"]
        doc_names[did] = d["doctor_name"]
        # Use historical median if enough data exists, else doctor's or service's configured duration
        d_dur = est_dur if estimate_source == "historical_median" else float(d["expected_duration_mins"] or est_dur)
        doc_dur[did] = d_dur
        if d["availability_status"] == "Available":
            available_now += 1

        ongoing = db.execute(
            """
            SELECT consultation_started_at, called_at
            FROM tokens
            WHERE hospital_id = ?
              AND assigned_doctor_id = ?
              AND status IN ('In Consultation', 'Called')
            ORDER BY token_id DESC
            LIMIT 1
            """,
            (hospital_id, did),
        ).fetchone()

        if ongoing:
            ref = ongoing["consultation_started_at"] or ongoing["called_at"]
            elapsed = 0.0
            if ref:
                try:
                    dt = datetime.strptime(ref, "%Y-%m-%d %H:%M:%S")
                    elapsed = max(0.0, (now - dt).total_seconds() / 60.0)
                except ValueError:
                    elapsed = 0.0
            doc_free_at[did] = max(2.0, round(d_dur - elapsed, 1))
        else:
            doc_free_at[did] = 0.0

    sim_free = dict(doc_free_at)
    people_ahead = 0
    for w in waiting_rows:
        if target_token_id and w["token_id"] == int(target_token_id):
            break
        people_ahead += 1
        pref = w["preferred_doctor_id"]
        if pref and pref in sim_free:
            chosen_doc = pref
        else:
            chosen_doc = min(sim_free, key=lambda k: sim_free[k])
        sim_free[chosen_doc] = round(sim_free[chosen_doc] + doc_dur[chosen_doc], 1)

    if preferred_doctor_id and int(preferred_doctor_id) in sim_free:
        best_doc = int(preferred_doctor_id)
    else:
        best_doc = min(sim_free, key=lambda k: sim_free[k])

    predicted_wait = max(0, round(sim_free[best_doc]))

    return {
        "hospital_id": hospital_id,
        "service_id": service_id,
        "service_name": svc["service_name"],
        "is_open": is_open,
        "waiting_count": waiting_count,
        "people_ahead": people_ahead,
        "active_doctors": len(active_doctors),
        "available_doctors": available_now,
        "predicted_wait_mins": predicted_wait,
        "status_label": (
            f"Approximately {predicted_wait} minutes"
            if is_open
            else "Currently closed"
        ),
        "estimate_source": estimate_source,
        "duration_mins_used": round(doc_dur[best_doc], 1),
        "sample_count": sample_count,
        "recommended_doctor_id": best_doc,
        "recommended_doctor_name": doc_names[best_doc],
        "disclaimer": "Estimates are approximate and update live. Seek immediate emergency care if urgent.",
    }


def recalculate_hospital_waiting_queue(db, hospital_id, service_id=None):
    """Recalculate and persist estimated_wait_mins for all Waiting tokens of a hospital/service."""
    sql = """
        SELECT token_id, service_id, preferred_doctor_id
        FROM tokens
        WHERE hospital_id = ?
          AND operating_date = date('now', 'localtime')
          AND status = 'Waiting'
    """
    params = [hospital_id]
    if service_id:
        sql += " AND service_id = ?"
        params.append(int(service_id))
    sql += " ORDER BY daily_seq ASC, token_id ASC"

    rows = db.execute(sql, params).fetchall()
    for r in rows:
        est = estimate_service_wait(
            db,
            hospital_id,
            r["service_id"],
            target_token_id=r["token_id"],
            preferred_doctor_id=r["preferred_doctor_id"],
        )
        wait_val = est["predicted_wait_mins"] if (est and est["predicted_wait_mins"] is not None) else 0
        db.execute(
            "UPDATE tokens SET estimated_wait_mins = ? WHERE token_id = ?",
            (wait_val, r["token_id"]),
        )


def compute_crowd_and_peak_analysis(db, hospital_id, service_id=None):
    """
    Compute today's hourly arrivals, historical typical busy hours, waiting-time trends,
    and a data-backed less-crowded hours recommendation when sufficient history exists.
    """
    svc_filter = " AND service_id = ? " if service_id else ""
    params = [hospital_id] + ([int(service_id)] if service_id else [])

    # 1. Today's patient traffic by hour
    today_rows = db.execute(
        f"""
        SELECT CAST(strftime('%H', arrival_time) AS INTEGER) AS hr,
               COUNT(*) AS arrivals
        FROM tokens
        WHERE hospital_id = ?
          AND operating_date = date('now', 'localtime')
          {svc_filter}
        GROUP BY hr
        ORDER BY hr ASC
        """,
        params,
    ).fetchall()
    today_hourly = {r["hr"]: r["arrivals"] for r in today_rows}

    # 2. Distinct operating days & total completed/historical records
    hist_meta = db.execute(
        f"""
        SELECT COUNT(DISTINCT operating_date) AS num_days,
               COUNT(*) AS total_records
        FROM tokens
        WHERE hospital_id = ?
          {svc_filter}
        """,
        params,
    ).fetchone()
    num_days = hist_meta["num_days"] or 0
    total_records = hist_meta["total_records"] or 0

    # Require at least 2 distinct operating days or 10 records to declare historical busy patterns
    has_sufficient_history = (num_days >= 2 and total_records >= 6) or total_records >= 15

    typical_busy_hours = []
    wait_trends = []
    recommendation = None

    if has_sufficient_history:
        busy_rows = db.execute(
            f"""
            SELECT hr, ROUND(AVG(cnt), 1) AS avg_arrivals
            FROM (
                SELECT operating_date,
                       CAST(strftime('%H', arrival_time) AS INTEGER) AS hr,
                       COUNT(*) AS cnt
                FROM tokens
                WHERE hospital_id = ?
                  {svc_filter}
                GROUP BY operating_date, hr
            )
            GROUP BY hr
            ORDER BY hr ASC
            """,
            params,
        ).fetchall()
        typical_busy_hours = [{"hour": r["hr"], "avg_arrivals": r["avg_arrivals"]} for r in busy_rows]

        wait_rows = db.execute(
            f"""
            SELECT CAST(strftime('%H', arrival_time) AS INTEGER) AS hr,
                   ROUND(AVG((julianday(consultation_started_at) - julianday(arrival_time)) * 1440.0), 1) AS avg_wait
            FROM tokens
            WHERE hospital_id = ?
              AND status = 'Completed'
              AND consultation_started_at IS NOT NULL
              {svc_filter}
            GROUP BY hr
            ORDER BY hr ASC
            """,
            params,
        ).fetchall()
        wait_trends = [{"hour": r["hr"], "avg_wait_mins": max(0.0, r["avg_wait"] or 0.0)} for r in wait_rows]

        if typical_busy_hours:
            quietest = min(typical_busy_hours, key=lambda x: x["avg_arrivals"])
            busiest = max(typical_busy_hours, key=lambda x: x["avg_arrivals"])
            q_hr = quietest["hour"]
            q_next = (q_hr + 2) % 24
            def _fmt_hr(h):
                ampm = "AM" if h < 12 else "PM"
                h12 = h % 12 or 12
                return f"{h12} {ampm}"
            recommendation = (
                f"Based on {num_days} day(s) of records, this service is usually less crowded around "
                f"{_fmt_hr(q_hr)} – {_fmt_hr(q_next)} and busiest around {_fmt_hr(busiest['hour'])}."
            )

    return {
        "today_hourly": [{"hour": h, "arrivals": today_hourly[h]} for h in sorted(today_hourly.keys())],
        "has_sufficient_history": has_sufficient_history,
        "num_days": num_days,
        "total_records": total_records,
        "typical_busy_hours": typical_busy_hours,
        "wait_trends": wait_trends,
        "recommendation": recommendation,
    }
