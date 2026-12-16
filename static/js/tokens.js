/* ============================================================================
   QueueLess – Token Generation & History
   ============================================================================ */

let allTokens = [];
let currentPage = 1;
const PAGE_SIZE = 10;
const userRole = getUserRole();
const currentUserId = Number(document.body.dataset.userId || 0);

async function loadServiceOptions() {
    try {
        const data = await apiFetch("/api/services?active_only=1");
        const sel = document.getElementById("tokenServiceSelect");
        sel.innerHTML = (data.services || []).map(s =>
            `<option value="${s.service_id}">${escapeHtml(s.service_name)} (${escapeHtml(s.service_code)}) • ~${s.estimated_duration_mins}m</option>`
        ).join("");
    } catch (err) {
        showToast(err.message, "error");
    }
}

async function loadTokens() {
    const status = document.getElementById("tokenStatusFilter").value;
    const date = document.getElementById("tokenDateFilter").value;
    const search = document.getElementById("tokenSearchInput").value.trim();

    const params = new URLSearchParams();
    if (status && status !== "ALL") params.set("status", status);
    if (date) params.set("date", date);
    if (search) params.set("search", search);

    try {
        const data = await apiFetch(`/api/tokens?${params.toString()}`);
        allTokens = data.tokens || [];
        currentPage = 1;
        renderTokensTable();
    } catch (err) {
        showToast(err.message, "error");
    }
}

function renderTokensTable() {
    const tbody = document.getElementById("tokensTableBody");
    const total = allTokens.length;
    const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    const start = (currentPage - 1) * PAGE_SIZE;
    const slice = allTokens.slice(start, start + PAGE_SIZE);

    if (!slice.length) {
        tbody.innerHTML = `<tr><td colspan="8" class="empty-state">No tokens found matching your criteria.</td></tr>`;
        document.getElementById("tokensPagination").innerHTML = "";
        return;
    }

    tbody.innerHTML = slice.map(t => {
        const posText = t.status === "WAITING"
            ? `#${t.queue_position} (~${t.estimated_wait_mins} min)`
            : `${t.waiting_minutes ?? 0} min wait`;

        let actions = `<button class="btn btn-secondary btn-sm" onclick="viewTokenHistory(${t.token_id})">History</button> <a class="btn btn-secondary btn-sm" href="/track?token=${encodeURIComponent(t.token_number)}">Track</a>`;
        if ((t.status === "WAITING" || t.status === "CALLED") &&
            (userRole !== "CUSTOMER" || t.customer_id === currentUserId)) {
            actions += ` <button class="btn btn-danger btn-sm" onclick="cancelToken(${t.token_id})">Cancel</button>`;
        }
        if (t.status === "SKIPPED" && (userRole === "ADMIN" || userRole === "STAFF")) {
            actions += ` <button class="btn btn-primary btn-sm" onclick="recallToken(${t.token_id})">Recall</button>`;
        }

        return `
            <tr>
                <td><strong>${escapeHtml(t.token_number)}</strong></td>
                <td>${escapeHtml(t.token_date)}</td>
                <td>${escapeHtml(t.customer_name)}</td>
                <td>${escapeHtml(t.service_name)}</td>
                <td>${escapeHtml(t.counter_name || "—")}</td>
                <td>${escapeHtml(posText)}</td>
                <td>${statusBadge(t.status)}</td>
                <td style="display:flex; gap:6px; flex-wrap:wrap;">${actions}</td>
            </tr>
        `;
    }).join("");

    document.getElementById("tokensPagination").innerHTML = `
        <span>Showing ${start + 1}–${Math.min(start + PAGE_SIZE, total)} of ${total} tokens</span>
        <div class="pagination-btns">
            <button class="btn btn-secondary btn-sm" ${currentPage <= 1 ? "disabled" : ""} onclick="goTokenPage(${currentPage - 1})">Prev</button>
            <button class="btn btn-secondary btn-sm" ${currentPage >= totalPages ? "disabled" : ""} onclick="goTokenPage(${currentPage + 1})">Next</button>
        </div>
    `;
}

function goTokenPage(page) {
    currentPage = page;
    renderTokensTable();
}

async function cancelToken(tokenId) {
    try {
        const res = await apiFetch(`/api/tokens/${tokenId}/status`, {
            method: "PUT",
            body: JSON.stringify({ status: "CANCELLED" }),
        });
        showToast(res.message, "success");
        await loadTokens();
    } catch (err) {
        showToast(err.message, "error");
    }
}

async function recallToken(tokenId) {
    try {
        const res = await apiFetch(`/api/tokens/${tokenId}/status`, {
            method: "PUT",
            body: JSON.stringify({ status: "CALLED" }),
        });
        showToast(res.message, "success");
        await loadTokens();
    } catch (err) {
        showToast(err.message, "error");
    }
}

async function viewTokenHistory(tokenId) {
    try {
        const data = await apiFetch(`/api/tokens/${tokenId}`);
        const t = data.token;
        const hist = data.history || [];
        document.getElementById("historyModalTitle").textContent = `Token ${t.token_number} – Audit Trail`;
        document.getElementById("historyModalBody").innerHTML = hist.length
            ? `<ul style="list-style:none; display:flex; flex-direction:column; gap:10px;">
                ${hist.map(h => `
                    <li class="history-item">
                        <div><strong>${escapeHtml(h.old_status || "NEW")} &rarr; ${escapeHtml(h.new_status)}</strong></div>
                        <div style="color:var(--text-secondary); font-size:12px;">${escapeHtml(h.changed_at)} • ${escapeHtml(h.remarks || "")}</div>
                    </li>
                `).join("")}
               </ul>`
            : `<div class="empty-state">No history entries recorded.</div>`;
        document.getElementById("tokenHistoryModal").classList.add("open");
    } catch (err) {
        showToast(err.message, "error");
    }
}

document.addEventListener("DOMContentLoaded", () => {
    const urlSearch = new URLSearchParams(window.location.search).get("search");
    if (urlSearch) {
        const inp = document.getElementById("tokenSearchInput");
        if (inp) inp.value = urlSearch;
    }
    loadServiceOptions();
    loadTokens();

    document.getElementById("generateTokenForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const errEl = document.getElementById("tokenAlert");
        const okEl = document.getElementById("tokenSuccess");
        errEl.classList.remove("show");
        okEl.classList.remove("show");

        try {
            const serviceId = Number(document.getElementById("tokenServiceSelect").value);
            const priorityLevel = Number(document.getElementById("tokenPrioritySelect")?.value || 0);
            const notes = document.getElementById("tokenNotesInput").value.trim();
            const res = await apiFetch("/api/tokens", {
                method: "POST",
                body: JSON.stringify({ service_id: serviceId, priority_level: priorityLevel, notes }),
            });
            const t = res.token;
            okEl.innerHTML = `Generated <strong>${escapeHtml(t.token_number)}</strong> for ${escapeHtml(t.service_name)}. Queue Position: <strong>#${t.queue_position}</strong> (Est. wait: ~${t.estimated_wait_mins} min). <a href="/track?token=${encodeURIComponent(t.token_number)}"><strong>Track Live &rarr;</strong></a>`;
            okEl.classList.add("show");
            document.getElementById("tokenNotesInput").value = "";
            await loadTokens();
            refreshNotifCount();
        } catch (err) {
            errEl.textContent = err.message;
            errEl.classList.add("show");
        }
    });

    document.getElementById("tokenSearchInput").addEventListener("input", loadTokens);
    document.getElementById("tokenStatusFilter").addEventListener("change", loadTokens);
    document.getElementById("tokenDateFilter").addEventListener("change", loadTokens);
    document.getElementById("closeHistoryModal").addEventListener("click", () => {
        document.getElementById("tokenHistoryModal").classList.remove("open");
    });
});
