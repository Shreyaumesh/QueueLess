/* ============================================================================
   QueueLess – Live Queue Polling & Staff Dispatch
   ============================================================================ */

let allQueueRows = [];
let myCounter = null;
const role = getUserRole();
const myUserId = Number(document.body.dataset.userId || 0);

async function fetchLiveQueue() {
    try {
        const data = await apiFetch("/api/queue");
        allQueueRows = data.queue || [];
        myCounter = data.my_counter || null;

        renderCounterCards(data.counters || []);
        populateCounterSelect(data.counters || []);
        renderQueueTable();

        const lbl = document.getElementById("queueLastUpdated");
        if (lbl) lbl.textContent = `Last updated: ${new Date().toLocaleTimeString()} (auto 5s)`;
    } catch (err) {
        showToast(err.message, "error");
    }
}

function populateCounterSelect(counters) {
    const sel = document.getElementById("dispatchCounterSelect");
    if (!sel) return;
    const prev = sel.value;
    sel.innerHTML = counters.map(c =>
        `<option value="${c.counter_id}">${escapeHtml(c.counter_name)}${c.primary_service ? " (" + escapeHtml(c.primary_service) + ")" : ""}</option>`
    ).join("");
    if (prev && counters.some(c => String(c.counter_id) === prev)) {
        sel.value = prev;
    } else if (myCounter) {
        sel.value = String(myCounter.counter_id);
        const hint = document.getElementById("staffCounterLabel");
        if (hint) hint.textContent = `Your assigned counter: ${myCounter.counter_name}`;
    }
}

function renderCounterCards(counters) {
    const grid = document.getElementById("liveCounterCards");
    if (!counters.length) {
        grid.innerHTML = `<div class="card empty-state">No active counters configured.</div>`;
        return;
    }

    grid.innerHTML = counters.map(c => {
        const hasToken = Boolean(c.active_token_number);
        let actionsHtml = "";
        if ((role === "ADMIN" || role === "STAFF") && hasToken) {
            if (c.active_token_status === "CALLED") {
                actionsHtml = `
                    <div style="display:flex; gap:6px; flex-wrap:wrap; margin-top:4px;">
                        <button class="btn btn-primary btn-sm" onclick="changeTokenStatus(${c.active_token_id}, 'SERVING', ${c.counter_id})">Start Serving</button>
                        <button class="btn btn-secondary btn-sm" onclick="changeTokenStatus(${c.active_token_id}, 'SKIPPED', ${c.counter_id})">Skip</button>
                        <button class="btn btn-danger btn-sm" onclick="changeTokenStatus(${c.active_token_id}, 'NO_SHOW', ${c.counter_id})">No-Show</button>
                    </div>`;
            } else if (c.active_token_status === "SERVING") {
                actionsHtml = `
                    <div style="display:flex; gap:6px; flex-wrap:wrap; margin-top:4px;">
                        <button class="btn btn-success btn-sm" onclick="changeTokenStatus(${c.active_token_id}, 'COMPLETED', ${c.counter_id})">Complete</button>
                        <button class="btn btn-secondary btn-sm" onclick="changeTokenStatus(${c.active_token_id}, 'SKIPPED', ${c.counter_id})">Skip</button>
                    </div>`;
            }
        }
        return `
            <div class="counter-card">
                <div style="display:flex; justify-content:space-between; align-items:center;">
                    <strong>${escapeHtml(c.counter_name)}</strong>
                    ${hasToken ? statusBadge(c.active_token_status) : '<span class="badge badge-active">IDLE</span>'}
                </div>
                <div style="font-size:12px; color:var(--text-secondary);">
                    ${escapeHtml(c.primary_service || "General")} • Staff: ${escapeHtml(c.assigned_staff_name || "Unassigned")}
                </div>
                <div class="counter-token-display">
                    ${hasToken ? escapeHtml(c.active_token_number) : "—"}
                </div>
                ${hasToken ? `<div style="font-size:12px; color:var(--text-secondary); text-align:center;">Customer: ${escapeHtml(c.active_customer_name)}</div>` : ""}
                ${actionsHtml}
            </div>
        `;
    }).join("");
}

function renderQueueTable() {
    const tbody = document.getElementById("liveQueueTableBody");
    const search = (document.getElementById("queueSearchInput")?.value || "").toLowerCase();
    const statusFilter = document.getElementById("queueStatusFilter")?.value || "ALL";

    const filtered = allQueueRows.filter(r => {
        if (statusFilter !== "ALL" && r.status !== statusFilter) return false;
        if (search) {
            const hay = `${r.token_number} ${r.customer_name} ${r.service_name}`.toLowerCase();
            if (!hay.includes(search)) return false;
        }
        return true;
    });

    if (!filtered.length) {
        tbody.innerHTML = `<tr><td colspan="8" class="empty-state">No matching tokens in the active queue.</td></tr>`;
        return;
    }

    tbody.innerHTML = filtered.map(r => {
        let actions = "";
        if (role === "ADMIN" || role === "STAFF") {
            const selectedCounter = document.getElementById("dispatchCounterSelect")?.value || r.counter_id || "";
            if (r.status === "WAITING") {
                actions = `<button class="btn btn-primary btn-sm" onclick="changeTokenStatus(${r.token_id}, 'CALLED', ${selectedCounter || 'null'})">Call</button>
                           <button class="btn btn-danger btn-sm" onclick="changeTokenStatus(${r.token_id}, 'CANCELLED')">Cancel</button>`;
            } else if (r.status === "CALLED") {
                actions = `<button class="btn btn-primary btn-sm" onclick="changeTokenStatus(${r.token_id}, 'SERVING', ${r.counter_id})">Serve</button>
                           <button class="btn btn-secondary btn-sm" onclick="changeTokenStatus(${r.token_id}, 'SKIPPED', ${r.counter_id})">Skip</button>
                           <button class="btn btn-danger btn-sm" onclick="changeTokenStatus(${r.token_id}, 'NO_SHOW', ${r.counter_id})">No-Show</button>`;
            } else if (r.status === "SERVING") {
                actions = `<button class="btn btn-success btn-sm" onclick="changeTokenStatus(${r.token_id}, 'COMPLETED', ${r.counter_id})">Complete</button>`;
            }
        } else if (role === "CUSTOMER" && r.customer_id === myUserId && (r.status === "WAITING" || r.status === "CALLED")) {
            actions = `<button class="btn btn-danger btn-sm" onclick="changeTokenStatus(${r.token_id}, 'CANCELLED')">Cancel</button>`;
        }

        return `
            <tr>
                <td><strong>${escapeHtml(r.token_number)}</strong></td>
                <td>${escapeHtml(r.customer_name)}</td>
                <td>${escapeHtml(r.service_name)}</td>
                <td>${escapeHtml(r.counter_name || "—")}</td>
                <td>${escapeHtml(r.created_at)}</td>
                <td>${statusBadge(r.status)}</td>
                <td>${r.waiting_minutes ?? 0} min</td>
                <td style="display:flex; gap:6px; flex-wrap:wrap;">${actions || "—"}</td>
            </tr>
        `;
    }).join("");
}

async function changeTokenStatus(tokenId, status, counterId = null) {
    try {
        const body = { status };
        if (counterId) body.counter_id = Number(counterId);
        const res = await apiFetch(`/api/tokens/${tokenId}/status`, {
            method: "PUT",
            body: JSON.stringify(body),
        });
        showToast(res.message, "success");
        await fetchLiveQueue();
        refreshNotifCount();
    } catch (err) {
        showToast(err.message, "error");
    }
}

document.addEventListener("DOMContentLoaded", () => {
    fetchLiveQueue();
    setInterval(fetchLiveQueue, 5000);

    document.getElementById("queueSearchInput")?.addEventListener("input", renderQueueTable);
    document.getElementById("queueStatusFilter")?.addEventListener("change", renderQueueTable);
    document.getElementById("refreshQueueBtn")?.addEventListener("click", fetchLiveQueue);

    const callNextBtn = document.getElementById("callNextBtn");
    let audioEnabled = false;
    const audioBtn = document.getElementById("audioToggleBtn");
    if (audioBtn) {
        audioBtn.addEventListener("click", () => {
            audioEnabled = !audioEnabled;
            audioBtn.textContent = audioEnabled ? "Audio: On" : "Audio: Off";
        });
    }
    if (callNextBtn) {
        callNextBtn.addEventListener("click", async () => {
            const counterId = document.getElementById("dispatchCounterSelect")?.value;
            try {
                const res = await apiFetch("/api/queue/call-next", {
                    method: "POST",
                    body: JSON.stringify({ counter_id: counterId ? Number(counterId) : null }),
                });
                showToast(res.message, "success");
                if (audioEnabled && "speechSynthesis" in window && res.token_number) {
                    const utt = new SpeechSynthesisUtterance(`Token ${res.token_number}, please proceed to ${res.counter_name || "the counter"}`);
                    window.speechSynthesis.speak(utt);
                }
                await fetchLiveQueue();
            } catch (err) {
                showToast(err.message, "error");
            }
        });
    }
});
