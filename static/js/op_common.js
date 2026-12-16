/* QueueLess Operational Platform – Shared Frontend Utilities */
(function () {
    "use strict";

    window.getOpCsrfToken = function () {
        var meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.getAttribute("content") : "";
    };

    window.opFetch = async function (url, options) {
        var opts = Object.assign({}, options || {});
        var headers = Object.assign({}, opts.headers || {});
        if (opts.body && typeof opts.body === "object" && !(opts.body instanceof FormData)) {
            headers["Content-Type"] = "application/json";
            opts.body = JSON.stringify(opts.body);
        }
        var method = (opts.method || "GET").toUpperCase();
        if (method !== "GET" && method !== "HEAD") {
            headers["X-CSRF-Token"] = window.getOpCsrfToken();
        }
        opts.headers = headers;
        var res = await fetch(url, opts);
        var data = null;
        try {
            data = await res.json();
        } catch (e) {
            data = {};
        }
        if (!res.ok) {
            var err = new Error((data && data.error) || "Request failed");
            err.status = res.status;
            err.data = data;
            throw err;
        }
        return data;
    };

    window.escapeHtml = function (str) {
        if (str === null || str === undefined) return "";
        return String(str)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    };

    window.showOpToast = function (message, type) {
        var container = document.getElementById("toastContainer");
        if (!container) return;
        var toast = document.createElement("div");
        toast.className = "toast toast-" + (type || "info");
        toast.textContent = message;
        container.appendChild(toast);
        setTimeout(function () {
            toast.style.opacity = "0";
            setTimeout(function () {
                toast.remove();
            }, 250);
        }, 3400);
    };

    window.statusBadgeClass = function (status) {
        switch (status) {
            case "Waiting":
                return "badge-amber";
            case "Called":
                return "badge-blue";
            case "In Consultation":
                return "badge-purple";
            case "Completed":
            case "Available":
                return "badge-green";
            case "On Break":
                return "badge-amber";
            case "Missed":
            case "Cancelled":
            case "Unavailable":
                return "badge-red";
            default:
                return "badge-muted";
        }
    };

    document.addEventListener("DOMContentLoaded", function () {
        var themeBtn = document.getElementById("themeToggleBtn");
        var sun = document.getElementById("themeIconSun");
        var moon = document.getElementById("themeIconMoon");

        function syncIcons() {
            var theme = document.documentElement.getAttribute("data-theme") || "dark";
            if (sun && moon) {
                sun.style.display = theme === "light" ? "inline-block" : "none";
                moon.style.display = theme === "dark" ? "inline-block" : "none";
            }
        }
        syncIcons();

        if (themeBtn) {
            themeBtn.addEventListener("click", function () {
                var next = document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light";
                document.documentElement.setAttribute("data-theme", next);
                localStorage.setItem("queueless-theme", next);
                syncIcons();
                window.dispatchEvent(new CustomEvent("queueless-theme-changed", { detail: { theme: next } }));
            });
        }

        var dateEl = document.getElementById("liveDateDisplay");
        if (dateEl) {
            var now = new Date();
            dateEl.textContent = now.toLocaleDateString(undefined, {
                weekday: "short",
                month: "short",
                day: "numeric",
            });
        }

        var mobileBtn = document.getElementById("mobileMenuBtn");
        var sidebar = document.getElementById("sidebar");
        if (mobileBtn && sidebar) {
            mobileBtn.addEventListener("click", function () {
                sidebar.classList.toggle("open");
            });
        }
    });
})();
