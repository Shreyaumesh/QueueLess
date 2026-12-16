/* ============================================================================
   QueueLess – Shared Frontend Utilities
   ============================================================================ */

function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function showToast(message, type = "info") {
    const container = document.getElementById("toastContainer");
    if (!container) return;
    const toast = document.createElement("div");
    toast.className = `toast ${type === "error" ? "toast-error" : type === "success" ? "toast-success" : ""}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
        toast.remove();
    }, 3600);
}

async function apiFetch(url, options = {}) {
    const opts = {
        headers: { "Content-Type": "application/json", ...(options.headers || {}) },
        ...options,
    };
    const res = await fetch(url, opts);
    let data = {};
    try {
        data = await res.json();
    } catch (_) {
        data = {};
    }
    if (res.status === 401) {
        window.location.href = "/login";
        throw new Error("Session expired.");
    }
    if (!res.ok) {
        throw new Error(data.error || `Request failed (${res.status})`);
    }
    return data;
}

function statusBadge(status) {
    const s = String(status || "").toUpperCase();
    const cls = `badge-${s.toLowerCase()}`;
    return `<span class="badge ${cls}">${escapeHtml(s.replace("_", " "))}</span>`;
}

function getUserRole() {
    return document.body.dataset.userRole || "";
}

async function refreshNotifCount() {
    const badge = document.getElementById("notifBadge");
    if (!badge) return;
    try {
        const data = await apiFetch("/api/notifications");
        const count = data.unread_count || 0;
        badge.textContent = count > 99 ? "99+" : String(count);
        if (count > 0) badge.classList.add("show");
        else badge.classList.remove("show");
    } catch (_) {
        // Ignore silent badge refresh errors
    }
}

function applyChartTheme() {
    if (typeof Chart === "undefined") return;
    const isLight = document.documentElement.getAttribute("data-theme") === "light";
    Chart.defaults.color = isLight ? "#584973" : "#B8B2D8";
    Chart.defaults.borderColor = isLight ? "rgba(124, 58, 237, 0.12)" : "rgba(186, 174, 255, 0.12)";
    Chart.defaults.font.family = "'Plus Jakarta Sans', 'Manrope', 'Inter', sans-serif";
    Chart.defaults.font.size = 12.5;
    Chart.defaults.plugins.legend.labels.color = isLight ? "#1F1235" : "#F5F3FF";
    Chart.defaults.plugins.legend.labels.padding = 16;
    Chart.defaults.plugins.tooltip.backgroundColor = isLight ? "rgba(255, 255, 255, 0.96)" : "rgba(18, 20, 46, 0.94)";
    Chart.defaults.plugins.tooltip.titleColor = isLight ? "#1F1235" : "#F5F3FF";
    Chart.defaults.plugins.tooltip.bodyColor = isLight ? "#584973" : "#B8B2D8";
    Chart.defaults.plugins.tooltip.borderColor = isLight ? "rgba(124, 58, 237, 0.25)" : "rgba(167, 139, 250, 0.35)";
    Chart.defaults.plugins.tooltip.borderWidth = 1;
    Chart.defaults.plugins.tooltip.padding = 10;
}

function updateThemeIcons(theme) {
    const sun = document.getElementById("themeIconSun");
    const moon = document.getElementById("themeIconMoon");
    if (!sun || !moon) return;
    if (theme === "light") {
        sun.style.display = "none";
        moon.style.display = "block";
    } else {
        sun.style.display = "block";
        moon.style.display = "none";
    }
}

document.addEventListener("DOMContentLoaded", () => {
    const currentTheme = localStorage.getItem("queueless-theme") || "dark";
    document.documentElement.setAttribute("data-theme", currentTheme);
    updateThemeIcons(currentTheme);
    applyChartTheme();

    const themeBtn = document.getElementById("themeToggleBtn");
    if (themeBtn) {
        themeBtn.addEventListener("click", () => {
            const active = document.documentElement.getAttribute("data-theme") || "dark";
            const next = active === "dark" ? "light" : "dark";
            document.documentElement.setAttribute("data-theme", next);
            localStorage.setItem("queueless-theme", next);
            updateThemeIcons(next);
            applyChartTheme();
            window.dispatchEvent(new CustomEvent("queueless:themechange", { detail: { theme: next } }));
        });
    }

    const quickSearch = document.getElementById("globalQuickSearch");
    if (quickSearch) {
        quickSearch.addEventListener("keydown", (e) => {
            if (e.key === "Enter") {
                const q = quickSearch.value.trim();
                if (q) {
                    window.location.href = `/tokens?search=${encodeURIComponent(q)}`;
                }
            }
        });
    }

    const dateEl = document.getElementById("liveDateDisplay");
    if (dateEl) {
        const now = new Date();
        dateEl.textContent = now.toLocaleDateString(undefined, {
            weekday: "short",
            year: "numeric",
            month: "short",
            day: "numeric",
        });
    }

    const menuBtn = document.getElementById("mobileMenuBtn");
    const sidebar = document.getElementById("sidebar");
    if (menuBtn && sidebar) {
        menuBtn.addEventListener("click", () => {
            sidebar.classList.toggle("open");
        });
    }

    const logoutBtn = document.getElementById("logoutBtn");
    if (logoutBtn) {
        logoutBtn.addEventListener("click", async () => {
            try {
                await apiFetch("/api/auth/logout", { method: "POST" });
            } finally {
                window.location.href = "/login";
            }
        });
    }

    if (document.body.dataset.userId) {
        refreshNotifCount();
    }
});
