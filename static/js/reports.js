/* ============================================================================
   QueueLess – Reports & Analytics (Chart.js + SQLite Aggregates)
   ============================================================================ */

let lastReportData = null;
let repDailyChart = null;
let repServiceChart = null;
let repCounterChart = null;
let repWaitChart = null;

async function loadReports() {
    try {
        const data = await apiFetch("/api/reports");
        lastReportData = data;
        const s = data.summary;

        document.getElementById("repTotalAll").textContent = s.total_tokens_all_time;
        document.getElementById("repCompleted").textContent = s.total_completed;
        document.getElementById("repCancelled").textContent = s.total_cancelled;
        document.getElementById("repAvgWait").textContent = `${s.avg_wait_minutes}m`;
        document.getElementById("repRating").textContent = `${s.avg_rating} / 5`;

        renderReportCharts(data);
        renderHeatmap(data.peak_heatmap || []);
        renderWeeklyTable(data.weekly_stats || []);
    } catch (err) {
        showToast(err.message, "error");
    }
}

function renderReportCharts(data) {
    const isLight = document.documentElement.getAttribute("data-theme") === "light";
    const donutBorder = isLight ? "rgba(255, 255, 255, 0.9)" : "rgba(22, 24, 54, 0.75)";
    const daily = data.daily_stats || [];
    if (repDailyChart) repDailyChart.destroy();
    repDailyChart = new Chart(document.getElementById("repDailyChart"), {
        type: "line",
        data: {
            labels: daily.length ? daily.map(d => d.token_date) : ["No Data"],
            datasets: [
                {
                    label: "Total",
                    data: daily.length ? daily.map(d => d.total_tokens) : [0],
                    borderColor: "#A98BC8",
                    backgroundColor: "rgba(169, 139, 200, 0.18)",
                    fill: true,
                    tension: 0.3,
                },
                {
                    label: "Completed",
                    data: daily.length ? daily.map(d => d.completed_tokens) : [0],
                    borderColor: "#5EEAD4",
                    tension: 0.3,
                },
            ],
        },
        options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
    });

    const svc = data.service_stats || [];
    if (repServiceChart) repServiceChart.destroy();
    repServiceChart = new Chart(document.getElementById("repServiceChart"), {
        type: "doughnut",
        data: {
            labels: svc.length ? svc.map(x => x.service_name) : ["No Data"],
            datasets: [{
                data: svc.length ? svc.map(x => x.total_tokens) : [0],
                backgroundColor: ["#8B5CF6", "#34D399", "#F472B6", "#38BDF8", "#FBBF24", "#A78BFA"],
                borderColor: donutBorder,
                borderWidth: 2,
            }],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "bottom" } } },
    });

    const ctr = data.counter_stats || [];
    if (repCounterChart) repCounterChart.destroy();
    repCounterChart = new Chart(document.getElementById("repCounterChart"), {
        type: "bar",
        data: {
            labels: ctr.length ? ctr.map(c => c.counter_name) : ["No Data"],
            datasets: [{
                label: "Completed Tokens",
                data: ctr.length ? ctr.map(c => c.completed_tokens) : [0],
                backgroundColor: "#5EEAD4",
                borderRadius: 5,
            }],
        },
        options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
    });

    if (repWaitChart) repWaitChart.destroy();
    repWaitChart = new Chart(document.getElementById("repWaitChart"), {
        type: "bar",
        data: {
            labels: svc.length ? svc.map(x => x.service_name) : ["No Data"],
            datasets: [{
                label: "Avg Wait (mins)",
                data: svc.length ? svc.map(x => x.avg_wait_minutes) : [0],
                backgroundColor: "#F472B6",
                borderRadius: 5,
            }],
        },
        options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true } } },
    });
}

function renderHeatmap(cells) {
    const box = document.getElementById("peakHeatmapBox");
    if (!cells.length) {
        box.innerHTML = `<div class="empty-state">No token activity recorded yet.</div>`;
        return;
    }
    const days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    const hours = [...new Set(cells.map(c => c.hour_num))].sort((a, b) => a - b);
    const map = {};
    let maxVal = 1;
    cells.forEach(c => {
        const key = `${c.weekday_num}-${c.hour_num}`;
        map[key] = c.token_count;
        if (c.token_count > maxVal) maxVal = c.token_count;
    });

    let html = `<table class="heatmap-table"><thead><tr><th>Day</th>${hours.map(h => `<th>${String(h).padStart(2, "0")}:00</th>`).join("")}</tr></thead><tbody>`;
    for (let d = 0; d < 7; d++) {
        html += `<tr><th>${days[d]}</th>`;
        for (const h of hours) {
            const val = map[`${d}-${h}`] || 0;
            const isLight = document.documentElement.getAttribute("data-theme") === "light";
            const alpha = val ? (0.18 + 0.72 * (val / maxVal)).toFixed(2) : 0.06;
            const textCol = val / maxVal > 0.5 ? "#FFFFFF" : (isLight ? "#1F1235" : "#F5F3FF");
            html += `<td class="heat-cell" style="background:rgba(124,58,237,${alpha}); color:${textCol};">${val || "·"}</td>`;
        }
        html += `</tr>`;
    }
    html += `</tbody></table>`;
    box.innerHTML = html;
}

function renderWeeklyTable(rows) {
    const tbody = document.getElementById("weeklyStatsBody");
    if (!rows.length) {
        tbody.innerHTML = `<tr><td colspan="4" class="empty-state">No weekly records found.</td></tr>`;
        return;
    }
    tbody.innerHTML = rows.map(w => `
        <tr>
            <td><strong>${escapeHtml(w.week_label)}</strong></td>
            <td>${w.total_tokens}</td>
            <td>${w.completed_tokens}</td>
            <td>${w.cancelled_tokens}</td>
        </tr>
    `).join("");
}

window.addEventListener("queueless:themechange", () => {
    if (lastReportData) {
        renderReportCharts(lastReportData);
        renderHeatmap(lastReportData.peak_heatmap || []);
    }
});

document.addEventListener("DOMContentLoaded", loadReports);
