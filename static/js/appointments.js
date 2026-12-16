/* ============================================================================
   QueueLess – Dynamic Service-Based Appointment Booking & Management
   ============================================================================ */

const apptRole = getUserRole();
const apptUserId = Number(document.body.dataset.userId || 0);
let allActiveServices = [];
let allActiveCounters = [];

async function initAppointmentForm() {
    const todayStr = new Date().toISOString().slice(0, 10);
    const dateInput = document.getElementById("apptDateInput");
    dateInput.value = todayStr;
    dateInput.min = todayStr;

    try {
        const [svcData, ctrData] = await Promise.all([
            apiFetch("/api/services?active_only=1"),
            apiFetch("/api/counters"),
        ]);
        allActiveServices = svcData.services || [];
        allActiveCounters = (ctrData.counters || []).filter(c => c.is_active === 1);

        document.getElementById("apptServiceSelect").innerHTML = allActiveServices
            .map(s => `<option value="${s.service_id}">${escapeHtml(s.service_name)} (${s.estimated_duration_mins} min)</option>`)
            .join("");

        updateEligibleCounters();
    } catch (err) {
        showToast(err.message, "error");
    }
}

function updateEligibleCounters() {
    const serviceId = Number(document.getElementById("apptServiceSelect").value || 0);
    const counterSel = document.getElementById("apptCounterSelect");

    const eligible = allActiveCounters.filter(
        c => c.service_id === null || Number(c.service_id) === serviceId
    );

    if (!eligible.length) {
        counterSel.innerHTML = `<option value="">No active counter assigned to this service</option>`;
        counterSel.disabled = true;
    } else {
        counterSel.disabled = false;
        counterSel.innerHTML = eligible
            .map(c => `<option value="${c.counter_id}">${escapeHtml(c.counter_name)}${c.location_label ? " (" + escapeHtml(c.location_label) + ")" : ""}</option>`)
            .join("");
    }

    loadAvailableSlots();
}

async function loadAvailableSlots() {
    const serviceId = document.getElementById("apptServiceSelect").value;
    const counterId = document.getElementById("apptCounterSelect").value;
    const date = document.getElementById("apptDateInput").value;
    const grid = document.getElementById("slotsGrid");
    const labelEl = document.getElementById("slotsGridLabel");
    document.getElementById("selectedTimeSlot").value = "";

    if (!serviceId || !counterId || !date) {
        if (labelEl) labelEl.textContent = "Available Time Slots";
        grid.innerHTML = `<div style="color:var(--text-secondary); font-size:12px;">Select an eligible service, counter, and date to view slots.</div>`;
        return;
    }

    try {
        const params = new URLSearchParams({
            service_id: serviceId,
            counter_id: counterId,
            date: date,
        });
        const data = await apiFetch(`/api/appointments/slots?${params.toString()}`);
        if (labelEl) {
            labelEl.textContent = `Available Time Slots (${data.duration_mins} min each • ${data.open_time}–${data.close_time})`;
        }

        const slots = data.slots || [];
        if (!slots.length) {
            grid.innerHTML = `<div style="color:var(--text-secondary); font-size:12px;">No slots fit within operating hours.</div>`;
            return;
        }

        grid.innerHTML = slots.map(s => `
            <button type="button" class="slot-btn" ${s.available ? "" : "disabled"} data-slot="${escapeHtml(s.time_slot)}">
                ${escapeHtml(s.time_slot)}
            </button>
        `).join("");

        grid.querySelectorAll(".slot-btn:not(:disabled)").forEach(btn => {
            btn.addEventListener("click", () => {
                grid.querySelectorAll(".slot-btn").forEach(b => b.classList.remove("selected"));
                btn.classList.add("selected");
                document.getElementById("selectedTimeSlot").value = btn.dataset.slot;
            });
        });
    } catch (err) {
        grid.innerHTML = `<div style="color:var(--red); font-size:12px;">${escapeHtml(err.message)}</div>`;
    }
}

async function loadAppointments() {
    const status = document.getElementById("apptStatusFilter").value;
    const date = document.getElementById("apptFilterDate").value;
    const params = new URLSearchParams();
    if (status && status !== "ALL") params.set("status", status);
    if (date) params.set("date", date);

    try {
        const data = await apiFetch(`/api/appointments?${params.toString()}`);
        const rows = data.appointments || [];
        const tbody = document.getElementById("appointmentsTableBody");
        if (!rows.length) {
            tbody.innerHTML = `<tr><td colspan="8" class="empty-state">No appointments found.</td></tr>`;
            return;
        }
        tbody.innerHTML = rows.map(a => {
            let actions = "";
            if (apptRole === "ADMIN" || apptRole === "STAFF") {
                if (a.status === "PENDING") {
                    actions += `<button class="btn btn-primary btn-sm" onclick="updateApptStatus(${a.appointment_id}, 'CONFIRMED')">Confirm</button> `;
                }
                if (a.status === "PENDING" || a.status === "CONFIRMED") {
                    actions += `<button class="btn btn-success btn-sm" onclick="updateApptStatus(${a.appointment_id}, 'COMPLETED')">Complete</button> `;
                    actions += `<button class="btn btn-danger btn-sm" onclick="updateApptStatus(${a.appointment_id}, 'CANCELLED')">Cancel</button>`;
                }
            } else if (a.customer_id === apptUserId && (a.status === "PENDING" || a.status === "CONFIRMED")) {
                actions = `<button class="btn btn-danger btn-sm" onclick="updateApptStatus(${a.appointment_id}, 'CANCELLED')">Cancel</button>`;
            }
            return `
                <tr>
                    <td>#${a.appointment_id}</td>
                    <td>${escapeHtml(a.customer_name)}</td>
                    <td>${escapeHtml(a.service_name)}</td>
                    <td>${escapeHtml(a.counter_name)}</td>
                    <td>${escapeHtml(a.appointment_date)}</td>
                    <td><strong>${escapeHtml(a.time_slot)}</strong></td>
                    <td>${statusBadge(a.status)}</td>
                    <td>${actions || "—"}</td>
                </tr>
            `;
        }).join("");
    } catch (err) {
        showToast(err.message, "error");
    }
}

async function updateApptStatus(apptId, status) {
    try {
        const res = await apiFetch(`/api/appointments/${apptId}/status`, {
            method: "PUT",
            body: JSON.stringify({ status }),
        });
        showToast(res.message, "success");
        await Promise.all([loadAppointments(), loadAvailableSlots()]);
        refreshNotifCount();
    } catch (err) {
        showToast(err.message, "error");
    }
}

document.addEventListener("DOMContentLoaded", () => {
    initAppointmentForm();
    loadAppointments();

    document.getElementById("apptServiceSelect").addEventListener("change", updateEligibleCounters);
    document.getElementById("apptCounterSelect").addEventListener("change", loadAvailableSlots);
    document.getElementById("apptDateInput").addEventListener("change", loadAvailableSlots);
    document.getElementById("apptStatusFilter").addEventListener("change", loadAppointments);
    document.getElementById("apptFilterDate").addEventListener("change", loadAppointments);

    document.getElementById("bookAppointmentForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const errEl = document.getElementById("apptAlert");
        const okEl = document.getElementById("apptSuccess");
        errEl.classList.remove("show");
        okEl.classList.remove("show");

        const counterId = document.getElementById("apptCounterSelect").value;
        const timeSlot = document.getElementById("selectedTimeSlot").value;
        if (!counterId) {
            errEl.textContent = "No eligible counter is available for this service.";
            errEl.classList.add("show");
            return;
        }
        if (!timeSlot) {
            errEl.textContent = "Please select an available time slot.";
            errEl.classList.add("show");
            return;
        }

        try {
            const res = await apiFetch("/api/appointments", {
                method: "POST",
                body: JSON.stringify({
                    service_id: Number(document.getElementById("apptServiceSelect").value),
                    counter_id: Number(counterId),
                    appointment_date: document.getElementById("apptDateInput").value,
                    time_slot: timeSlot,
                    notes: document.getElementById("apptNotesInput").value.trim(),
                }),
            });
            okEl.textContent = res.message;
            okEl.classList.add("show");
            document.getElementById("apptNotesInput").value = "";
            await Promise.all([loadAppointments(), loadAvailableSlots()]);
        } catch (err) {
            errEl.textContent = err.message;
            errEl.classList.add("show");
        }
    });
});
