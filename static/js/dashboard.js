/* ============================================================================
   QueueLess 2.0 – Operations Command Center Dashboard
   ============================================================================ */

let dailyChart = null;
let serviceChart = null;
let peakChart = null;
let counterWorkloadChart = null;
let lastDashboardCharts = null;
let lastDashboardCounters = [];

async function loadServiceFilterOptions() {
    try {
        const data = await apiFetch("/api/services?active_only=1");
        const sel = document.getElementById("dashServiceFilter");
        if (!sel) return;
        const current = sel.value;
        sel.innerHTML = `<option value="">All Service Categories</option>` +
            (data.services || []).map(s =>
                `<option value="${s.service_id}">${escapeHtml(s.service_name)}</option>`
            ).join("");
        if (current) sel.value = current;
    } catch (_) {
        // Ignore silent filter load errors
    }
}

async function loadDashboard() {
    const dateVal = document.getElementById("dashDateFilter")?.value || "";
    const svcVal = document.getElementById("dashServiceFilter")?.value || "";
    const params = new URLSearchParams();
    if (dateVal) params.set("date", dateVal);
    if (svcVal) params.set("service_id", svcVal);

    try {
        const data = await apiFetch(`/api/dashboard?${params.toString()}`);
        const k = data.kpis;

        // Top KPIs
        document.getElementById("kpiWaiting").textContent = k.currently_waiting;
        document.getElementById("kpiServing").textContent = k.currently_serving;
        document.getElementById("kpiServedToday").textContent = k.served_tokens_today;
        document.getElementById("kpiTotalTodaySub").textContent = `of ${k.total_tokens_today} generated`;
        document.getElementById("kpiAvgWait").textContent = `${k.avg_waiting_time}m`;
        document.getElementById("kpiPeakHourSub").textContent = `Peak Hour: ${k.peak_hour || "N/A"}`;
        document.getElementById("kpiActiveCounters").textContent = k.active_counters;
        document.getElementById("kpiCounterSplitSub").textContent = `${k.busy_counters} busy • ${k.idle_counters} idle`;

        if (k.longest_waiting) {
            document.getElementById("kpiLongestWaitSub").textContent =
                `Longest: ${k.longest_waiting.token_number} (${k.longest_waiting.waiting_minutes}m)`;
        } else {
            document.getElementById("kpiLongestWaitSub").textContent = "Longest: None waiting";
        }

        // Bottom Operational Summary
        document.getElementById("kpiTotalToday").textContent = k.total_tokens_today;
        document.getElementById("kpiMissed").textContent = k.missed_tokens_today;
        document.getElementById("kpiCancelledSub").textContent = `${k.cancelled_today} cancelled`;
        document.getElementById("kpiAppointments").textContent = k.active_appointments;
        document.getElementById("kpiApptToday").textContent = `${k.today_upcoming_appointments} upcoming (${k.total_appointments} total)`;
        document.getElementById("kpiSatisfaction").textContent = `${k.avg_satisfaction} / 5`;
        document.getElementById("kpiFeedbackCountSub").textContent = `${k.feedback_count} verified reviews`;
        document.getElementById("mostRequestedSub").textContent = `Most requested: ${k.most_requested_service}`;

        const syncEl = document.getElementById("dashLastSync");
        if (syncEl) syncEl.textContent = `Synced ${new Date().toLocaleTimeString()} • Auto 5s`;

        const myBox = document.getElementById("myActiveTokensBox");
        if (myBox) {
            if (!data.my_active_tokens || data.my_active_tokens.length === 0) {
                myBox.innerHTML = "You have no active walk-in tokens right now.";
            } else {
                myBox.innerHTML = data.my_active_tokens
                    .map(t => `<span style="margin-right:14px;"><strong>${escapeHtml(t.token_number)}</strong> (${escapeHtml(t.service_name)}) ${statusBadge(t.status)}</span>`)
                    .join("");
            }
        }

        renderLiveQueueSnapshot(data.live_queue || []);
        renderServiceDemandPills(data.charts?.by_service || []);
        renderStaffLeaderboard(data.staff_performance || []);
        renderCounterIntelligence(data.counter_intelligence || {});
        lastDashboardCharts = data.charts || {};
        lastDashboardCounters = data.counter_intelligence?.counters || [];
        renderCharts(lastDashboardCharts, lastDashboardCounters);
    } catch (err) {
        showToast(err.message, "error");
    }
}

function renderLiveQueueSnapshot(rows) {
    const tbody = document.getElementById("dashLiveQueueBody");
    if (!rows.length) {
        tbody.innerHTML = `<tr><td colspan="7" class="empty-state">No active tokens in queue.</td></tr>`;
        return;
    }
    tbody.innerHTML = rows.map(r => `
        <tr>
            <td><strong>${escapeHtml(r.token_number)}</strong></td>
            <td>${escapeHtml(r.customer_name)}</td>
            <td>${escapeHtml(r.service_name)}</td>
            <td>${r.queue_position ? `#${r.queue_position}` : "—"}</td>
            <td>${escapeHtml(r.counter_name || "Unassigned")}</td>
            <td>${r.waiting_minutes ?? 0} min</td>
            <td>${statusBadge(r.status)}</td>
        </tr>
    `).join("");
}

function renderServiceDemandPills(services) {
    const box = document.getElementById("serviceDemandList");
    if (!box) return;
    if (!services.length) {
        box.innerHTML = `<span style="font-size:12px; color:var(--text-muted);">No active services.</span>`;
        return;
    }
    box.innerHTML = services.map(s => `
        <span class="badge badge-skipped" style="font-weight:500;">
            ${escapeHtml(s.service_code)}: ${s.waiting_count} waiting • ~${s.estimated_duration_mins}m
        </span>
    `).join("");
}

function renderStaffLeaderboard(staff) {
    const tbody = document.getElementById("staffLeaderboardBody");
    if (!staff.length) {
        tbody.innerHTML = `<tr><td colspan="7" class="empty-state">No active staff records found.</td></tr>`;
        return;
    }
    tbody.innerHTML = staff.map(s => {
        const availCls = s.availability === "SERVING"
            ? "badge-serving"
            : (s.availability === "AVAILABLE" ? "badge-active" : "badge-inactive");
        return `
            <tr>
                <td><strong>#${s.rank}</strong></td>
                <td>${escapeHtml(s.full_name)}</td>
                <td>${escapeHtml(s.assigned_counter || "Unassigned")}</td>
                <td><strong>${s.customers_served}</strong></td>
                <td>${s.avg_service_duration != null ? `${s.avg_service_duration}m` : "—"}</td>
                <td>${s.avg_rating != null ? `${s.avg_rating} / 5` : "—"}</td>
                <td><span class="badge ${availCls}">${escapeHtml(s.availability)}</span></td>
            </tr>
        `;
    }).join("");
}

function renderCounterIntelligence(ci) {
    const recBox = document.getElementById("counterRecommendationsBox");
    const recs = ci.recommendations || [];
    if (recs.length) {
        recBox.innerHTML = recs.map(msg => `
            <div class="alert alert-error show" style="margin-bottom:8px; background:var(--amber-dim); color:var(--amber); border-color:rgba(245,185,66,0.35);">
                <strong>Attention:</strong> ${escapeHtml(msg)}
            </div>
        `).join("");
    } else {
        recBox.innerHTML = "";
    }

    const tbody = document.getElementById("counterIntelBody");
    const counters = ci.counters || [];
    if (!counters.length) {
        tbody.innerHTML = `<tr><td colspan="6" class="empty-state">No counters configured.</td></tr>`;
        return;
    }
    tbody.innerHTML = counters.map(c => {
        const stateBadge = c.operational_state === "ACTIVE"
            ? '<span class="badge badge-called">ACTIVE</span>'
            : (c.operational_state === "IDLE"
                ? '<span class="badge badge-active">IDLE</span>'
                : '<span class="badge badge-inactive">INACTIVE</span>');
        return `
            <tr>
                <td><strong>${escapeHtml(c.counter_name)}</strong></td>
                <td>${escapeHtml(c.assigned_staff_name || "Unassigned")}</td>
                <td>${c.current_token_number ? `<strong>${escapeHtml(c.current_token_number)}</strong>` : "—"}</td>
                <td>${c.total_tokens_handled || 0} (${c.completed_tokens || 0} done)</td>
                <td style="min-width:95px;">
                    <div style="font-size:11.5px;">${c.utilization_pct}%</div>
                    <div class="util-bar-bg"><div class="util-bar-fill" style="width:${Math.min(100, c.utilization_pct)}%;"></div></div>
                </td>
                <td>${stateBadge}</td>
            </tr>
        `;
    }).join("");
}

function renderCharts(charts, counters = []) {
    const isLight = document.documentElement.getAttribute("data-theme") === "light";
    const donutBorder = isLight ? "rgba(255, 255, 255, 0.9)" : "rgba(22, 24, 54, 0.75)";
    const daily = charts.daily_trends || [];
    if (dailyChart) dailyChart.destroy();
    dailyChart = new Chart(document.getElementById("dailyTrendChart"), {
        type: "line",
        data: {
            labels: daily.length ? daily.map(d => d.token_date) : ["No Data"],
            datasets: [
                {
                    label: "Total Tokens",
                    data: daily.length ? daily.map(d => d.total_tokens) : [0],
                    borderColor: "#A98BC8",
                    backgroundColor: "rgba(169, 139, 200, 0.18)",
                    tension: 0.35,
                    fill: true,
                },
                {
                    label: "Completed",
                    data: daily.length ? daily.map(d => d.completed_tokens) : [0],
                    borderColor: "#5EEAD4",
                    backgroundColor: "rgba(94, 234, 212, 0.12)",
                    tension: 0.35,
                    fill: true,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { position: "bottom" } },
            scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
        },
    });

    const svc = charts.by_service || [];
    if (serviceChart) serviceChart.destroy();
    serviceChart = new Chart(document.getElementById("serviceDoughnutChart"), {
        type: "doughnut",
        data: {
            labels: svc.length ? svc.map(s => s.service_name) : ["No Services"],
            datasets: [{
                data: svc.length ? svc.map(s => s.total_tokens) : [0],
                backgroundColor: ["#8B5CF6", "#34D399", "#F472B6", "#38BDF8", "#FBBF24", "#A78BFA"],
                borderColor: donutBorder,
                borderWidth: 2,
            }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: "62%",
            plugins: { legend: { position: "bottom" } },
        },
    });

    const ctrCanvas = document.getElementById("counterWorkloadChart");
    if (ctrCanvas) {
        if (counterWorkloadChart) counterWorkloadChart.destroy();
        counterWorkloadChart = new Chart(ctrCanvas, {
            type: "bar",
            data: {
                labels: counters.length ? counters.map(c => c.counter_name) : ["No Counters"],
                datasets: [
                    {
                        label: "Total Handled",
                        data: counters.length ? counters.map(c => c.total_tokens_handled || 0) : [0],
                        backgroundColor: "#A98BC8",
                        borderRadius: 6,
                    },
                    {
                        label: "Completed",
                        data: counters.length ? counters.map(c => c.completed_tokens || 0) : [0],
                        backgroundColor: "#5EEAD4",
                        borderRadius: 6,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { position: "bottom" } },
                scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
            },
        });
    }

    const peak = charts.peak_hours || [];
    if (peakChart) peakChart.destroy();
    peakChart = new Chart(document.getElementById("peakHoursChart"), {
        type: "bar",
        data: {
            labels: peak.length ? peak.map(p => p.hour_label) : ["No Data"],
            datasets: [
                {
                    label: "Arrivals",
                    data: peak.length ? peak.map(p => p.token_count) : [0],
                    backgroundColor: "rgba(169, 139, 200, 0.85)",
                    borderRadius: 6,
                    yAxisID: "y",
                },
                {
                    label: "Avg Wait (min)",
                    data: peak.length ? peak.map(p => p.avg_wait_minutes || 0) : [0],
                    type: "line",
                    borderColor: "#F472B6",
                    backgroundColor: "rgba(244, 114, 182, 0.16)",
                    tension: 0.35,
                    yAxisID: "y1",
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { position: "bottom" } },
            scales: {
                y: { beginAtZero: true, position: "left", ticks: { precision: 0 } },
                y1: { beginAtZero: true, position: "right", grid: { drawOnChartArea: false } },
            },
        },
    });
}

window.addEventListener("queueless:themechange", () => {
    if (lastDashboardCharts) {
        renderCharts(lastDashboardCharts, lastDashboardCounters);
    }
});

document.addEventListener("DOMContentLoaded", () => {
    loadServiceFilterOptions();
    loadDashboard();
    setInterval(loadDashboard, 5000);

    document.getElementById("dashDateFilter")?.addEventListener("change", loadDashboard);
    document.getElementById("dashServiceFilter")?.addEventListener("change", loadDashboard);
    document.getElementById("dashResetFilters")?.addEventListener("click", () => {
        const df = document.getElementById("dashDateFilter");
        const sf = document.getElementById("dashServiceFilter");
        if (df) df.value = "";
        if (sf) sf.value = "";
        loadDashboard();
    });
});
