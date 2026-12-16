from datetime import datetime, timedelta
import statistics
from routes.auth_utils import create_notification


def _get_service_median_duration(db, service_id, default_mins):
    """Compute historical median service duration from completed tokens, falling back to default."""
    rows = db.execute(
        """
        SELECT (julianday(completed_at) - julianday(serving_started_at)) * 1440.0 AS dur
        FROM tokens
        WHERE service_id = ?
          AND status = 'COMPLETED'
          AND serving_started_at IS NOT NULL
          AND completed_at IS NOT NULL
        """,
        (service_id,),
    ).fetchall()
    durs = [r["dur"] for r in rows if r["dur"] is not None and 1.0 <= r["dur"] <= 90.0]
    is_baseline = len(durs) < 3
    median_dur = round(statistics.median(durs), 1) if not is_baseline else float(default_mins)
    return median_dur, is_baseline


def estimate_queue_wait(db, service_id, target_token_id=None):
    """
    Multi-counter capacity-aware waiting-time estimation:
    Simulates assigning priority-ordered WAITING tokens across active eligible counters,
    accounting for remaining service durations of currently SERVING/CALLED tokens.
    """
    svc = db.execute(
        "SELECT service_id, service_name, estimated_duration_mins FROM services WHERE service_id = ?",
        (service_id,),
    ).fetchone()
    if not svc:
        return None

    median_dur, is_baseline = _get_service_median_duration(db, service_id, svc["estimated_duration_mins"])
    now = datetime.now()

    counters = db.execute(
        """
        SELECT c.counter_id, c.counter_name, c.service_id
        FROM counters c
        WHERE c.is_active = 1 AND (c.service_id = ? OR c.service_id IS NULL)
        ORDER BY c.counter_id ASC
        """,
        (service_id,),
    ).fetchall()

    # Fallback to any active counter if no dedicated counter exists
    if not counters:
        counters = db.execute(
            "SELECT counter_id, counter_name, service_id FROM counters WHERE is_active = 1 ORDER BY counter_id ASC"
        ).fetchall()

    if not counters:
        return {
            "predicted_wait_mins": None,
            "people_ahead": 0,
            "eligible_counters": 0,
            "recommended_counter_id": None,
            "recommended_counter_name": None,
            "expected_start_time": None,
            "arrival_guidance": "No active counters available right now.",
            "is_baseline": is_baseline,
            "explanation": "All service counters are currently inactive.",
        }

    counter_free_at = {}
    counter_names = {}
    for c in counters:
        cid = c["counter_id"]
        counter_names[cid] = c["counter_name"]
        active = db.execute(
            """
            SELECT serving_started_at, called_at
            FROM tokens
            WHERE counter_id = ? AND status IN ('CALLED', 'SERVING')
            LIMIT 1
            """,
            (cid,),
        ).fetchone()
        if active:
            ref = active["serving_started_at"] or active["called_at"]
            elapsed = 0.0
            if ref:
                try:
                    dt = datetime.strptime(ref, "%Y-%m-%d %H:%M:%S")
                    elapsed = max(0.0, (now - dt).total_seconds() / 60.0)
                except ValueError:
                    elapsed = 0.0
            counter_free_at[cid] = max(2.0, round(median_dur - elapsed, 1))
        else:
            counter_free_at[cid] = 0.0

    waiting = db.execute(
        """
        SELECT token_id, service_id
        FROM tokens
        WHERE token_date = date('now', 'localtime')
          AND status = 'WAITING'
        ORDER BY priority_level DESC, created_at ASC, token_id ASC
        """
    ).fetchall()

    sim_free = dict(counter_free_at)
    people_ahead = 0
    for w in waiting:
        if target_token_id and w["token_id"] == int(target_token_id):
            break
        if w["service_id"] == int(service_id):
            people_ahead += 1
        chosen = min(sim_free, key=lambda k: sim_free[k])
        sim_free[chosen] = round(sim_free[chosen] + median_dur, 1)

    best_cid = min(sim_free, key=lambda k: sim_free[k])
    predicted_wait = max(0, round(sim_free[best_cid]))
    expected_dt = now + timedelta(minutes=predicted_wait)
    arrive_dt = now + timedelta(minutes=max(0, predicted_wait - 5))

    return {
        "predicted_wait_mins": predicted_wait,
        "people_ahead": people_ahead,
        "eligible_counters": len(counters),
        "recommended_counter_id": best_cid,
        "recommended_counter_name": counter_names[best_cid],
        "expected_start_time": expected_dt.strftime("%I:%M %p"),
        "arrival_guidance": f"Recommended arrival by {arrive_dt.strftime('%I:%M %p')} (estimates update live).",
        "is_baseline": is_baseline,
        "explanation": (
            f"Calculated across {len(counters)} active counter(s) with {people_ahead} ahead "
            f"using {'configured' if is_baseline else 'historical median'} duration (~{median_dur}m)."
        ),
    }


def recalculate_waiting_queue(db, service_id=None, notify_approaching=True):
    """Recalculate estimated_wait_mins for all active waiting tokens and notify approaching turns."""
    query = """
        SELECT token_id, token_number, customer_id, service_id
        FROM tokens
        WHERE token_date = date('now', 'localtime') AND status = 'WAITING'
    """
    params = []
    if service_id:
        query += " AND service_id = ?"
        params.append(int(service_id))
    query += " ORDER BY priority_level DESC, created_at ASC, token_id ASC"

    rows = db.execute(query, params).fetchall()
    for idx, row in enumerate(rows):
        est = estimate_queue_wait(db, row["service_id"], target_token_id=row["token_id"])
        if est and est["predicted_wait_mins"] is not None:
            db.execute(
                "UPDATE tokens SET estimated_wait_mins = ? WHERE token_id = ?",
                (est["predicted_wait_mins"], row["token_id"]),
            )
        if notify_approaching and idx in (0, 2):
            ahead_msg = "You are next in line!" if idx == 0 else "Only 3 tokens ahead of you."
            existing = db.execute(
                """
                SELECT 1 FROM notifications
                WHERE related_token_id = ? AND notif_type = 'QUEUE_REMINDER' AND title = ?
                """,
                (row["token_id"], f"Queue Alert – {row['token_number']}"),
            ).fetchone()
            if not existing:
                create_notification(
                    db,
                    row["customer_id"],
                    f"Queue Alert – {row['token_number']}",
                    f"Token {row['token_number']}: {ahead_msg} Please be ready near the counter.",
                    "SYSTEM",
                    related_token_id=row["token_id"],
                )


def recommend_least_workload_counter(db):
    """Return active counters ranked by lowest estimated current workload in minutes."""
    counters = db.execute(
        """
        SELECT c.counter_id, c.counter_name, c.service_id, s.service_name, s.estimated_duration_mins
        FROM counters c
        LEFT JOIN services s ON c.service_id = s.service_id
        WHERE c.is_active = 1
        ORDER BY c.counter_id ASC
        """
    ).fetchall()

    ranked = []
    for c in counters:
        active = db.execute(
            "SELECT token_number, status FROM tokens WHERE counter_id = ? AND status IN ('CALLED', 'SERVING') LIMIT 1",
            (c["counter_id"],),
        ).fetchone()
        est_dur = c["estimated_duration_mins"] or 10
        workload = round(est_dur * 0.6, 1) if active else 0.0
        ranked.append({
            "counter_id": c["counter_id"],
            "counter_name": c["counter_name"],
            "service_name": c["service_name"] or "General",
            "estimated_workload_mins": workload,
            "is_idle": active is None,
        })
    ranked.sort(key=lambda x: x["estimated_workload_mins"])
    return ranked
