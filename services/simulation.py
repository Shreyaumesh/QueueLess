import random
import statistics


def _percentile(sorted_vals, pct):
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return round(sorted_vals[f], 1)
    return round(sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f), 1)


def _simulate_strategy(arrivals, num_counters, sim_duration_mins, strategy):
    counter_free_at = [0.0] * num_counters
    counter_busy_mins = [0.0] * num_counters
    counter_served = [0] * num_counters

    waits = []
    completed = 0
    remaining = 0

    for idx, (arr_min, dur, pref_counter) in enumerate(arrivals):
        if strategy == "BASELINE_FIFO":
            chosen = pref_counter if pref_counter is not None else (idx % num_counters)
        else:
            chosen = pref_counter if pref_counter is not None else min(range(num_counters), key=lambda d: counter_free_at[d])

        start_min = max(arr_min, counter_free_at[chosen])
        if start_min >= sim_duration_mins:
            remaining += 1
            continue

        wait = round(start_min - arr_min, 2)
        counter_free_at[chosen] = start_min + dur
        counter_busy_mins[chosen] += min(dur, sim_duration_mins - start_min)
        counter_served[chosen] += 1
        waits.append(wait)
        completed += 1

    waits_sorted = sorted(waits)
    avg_wait = round(statistics.mean(waits), 1) if waits else 0.0
    med_wait = round(statistics.median(waits), 1) if waits else 0.0
    p95_wait = _percentile(waits_sorted, 95)
    max_wait = round(max(waits), 1) if waits else 0.0
    avg_q_len = round(sum(waits) / max(1, sim_duration_mins), 2)
    util_pct = round((sum(counter_busy_mins) / max(1.0, num_counters * sim_duration_mins)) * 100.0, 1)

    return {
        "strategy": strategy,
        "avg_wait_mins": avg_wait,
        "median_wait_mins": med_wait,
        "p95_wait_mins": p95_wait,
        "max_wait_mins": max_wait,
        "avg_queue_length": avg_q_len,
        "tokens_completed": completed,
        "tokens_remaining": remaining,
        "counter_utilization_pct": min(100.0, util_pct),
        "details": {"counter_served": counter_served},
    }


def run_queue_simulation(
    num_patients=120,
    num_counters=4,
    avg_service_mins=12.0,
    arrival_rate_per_hr=22.0,
    priority_pct=25.0,
    sim_duration_mins=360,
    random_seed=42,
):
    """Compare Baseline Fixed-Counter FIFO vs Optimized Least-Workload Counter Allocation."""
    rng = random.Random(int(random_seed))
    arrivals = []
    cur_t = 0.0
    mean_interarrival = 60.0 / max(1.0, float(arrival_rate_per_hr))

    for _ in range(int(num_patients)):
        cur_t += rng.expovariate(1.0 / mean_interarrival)
        if cur_t >= sim_duration_mins:
            break
        dur = max(4.0, round(rng.gauss(float(avg_service_mins), float(avg_service_mins) * 0.28), 1))
        has_pref = rng.random() < (float(priority_pct) / 100.0)
        pref_ctr = rng.choices(range(int(num_counters)), weights=[3 if d == 0 else 1 for d in range(int(num_counters))])[0] if has_pref else None
        arrivals.append((round(cur_t, 2), dur, pref_ctr))

    baseline = _simulate_strategy(arrivals, int(num_counters), int(sim_duration_mins), "BASELINE_FIFO")
    optimized = _simulate_strategy(arrivals, int(num_counters), int(sim_duration_mins), "OPTIMIZED_LEAST_WORKLOAD")

    def _pct(b_val, o_val):
        return round(((b_val - o_val) / b_val) * 100.0, 1) if b_val > 0 else 0.0

    return {
        "arrivals_simulated": len(arrivals),
        "baseline": baseline,
        "optimized": optimized,
        "improvements": {
            "avg_wait_reduction_pct": _pct(baseline["avg_wait_mins"], optimized["avg_wait_mins"]),
            "p95_wait_reduction_pct": _pct(baseline["p95_wait_mins"], optimized["p95_wait_mins"]),
            "queue_length_reduction_pct": _pct(baseline["avg_queue_length"], optimized["avg_queue_length"]),
        },
    }
