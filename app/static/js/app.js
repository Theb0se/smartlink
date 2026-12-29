/* SmartLink – Client-side UI utilities */

(function () {
  "use strict";

  const THEME_KEY = "smartlink-theme";

  function applyTheme(theme) {
    const html = document.documentElement;
    html.setAttribute("data-theme", theme);
    html.setAttribute("data-bs-theme", theme);
    const icon = document.getElementById("themeToggleIcon");
    if (icon) {
      icon.className = theme === "dark" ? "bi bi-sun" : "bi bi-moon-stars";
    }
    window.dispatchEvent(new CustomEvent("smartlink:theme-changed", { detail: { theme } }));
  }

  function initThemeToggle() {
    const saved = localStorage.getItem(THEME_KEY) || "light";
    applyTheme(saved);

    const btn = document.getElementById("themeToggleBtn");
    if (!btn) return;
    btn.addEventListener("click", function () {
      const current = document.documentElement.getAttribute("data-theme") || "light";
      const next = current === "dark" ? "light" : "dark";
      localStorage.setItem(THEME_KEY, next);
      applyTheme(next);
    });
  }

  function initSidebar() {
    const sidebar = document.getElementById("appSidebar");
    const backdrop = document.getElementById("sidebarBackdrop");
    const toggleBtn = document.getElementById("sidebarToggleBtn");

    function close() {
      sidebar && sidebar.classList.remove("open");
      backdrop && backdrop.classList.remove("open");
    }

    if (toggleBtn && sidebar) {
      toggleBtn.addEventListener("click", function () {
        const opening = !sidebar.classList.contains("open");
        sidebar.classList.toggle("open", opening);
        backdrop && backdrop.classList.toggle("open", opening);
      });
    }

    if (backdrop) {
      backdrop.addEventListener("click", close);
    }
  }

  function showToast(message) {
    let container = document.getElementById("slToastContainer");
    if (!container) {
      container = document.createElement("div");
      container.id = "slToastContainer";
      container.className = "sl-toast-container";
      document.body.appendChild(container);
    }

    const toast = document.createElement("div");
    toast.className = "sl-toast";
    const icon = document.createElement("i");
    icon.className = "bi bi-check-circle-fill text-success";
    const text = document.createElement("span");
    text.textContent = message;
    toast.appendChild(icon);
    toast.appendChild(text);

    container.innerHTML = "";
    container.appendChild(toast);

    setTimeout(function () {
      toast.remove();
    }, 2400);
  }

  function copyText(text, triggerBtn) {
    const fallbackCopy = function () {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand("copy");
      } catch (_err) {
        // ignore
      }
      document.body.removeChild(ta);
    };

    const done = function () {
      showToast("Short URL copied to clipboard");
      if (triggerBtn) {
        const original = triggerBtn.innerHTML;
        triggerBtn.innerHTML = '<i class="bi bi-check-lg text-success"></i>';
        setTimeout(function () {
          triggerBtn.innerHTML = original;
        }, 1600);
      }
    };

    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done).catch(function () {
        fallbackCopy();
        done();
      });
    } else {
      fallbackCopy();
      done();
    }
  }

  function initCopyButtons() {
    document.addEventListener("click", function (event) {
      const btn = event.target.closest("[data-copy-url]");
      if (!btn) return;
      event.preventDefault();
      const url = btn.getAttribute("data-copy-url");
      if (url) copyText(url, btn);
    });
  }

  function initDeleteModal() {
    const modalEl = document.getElementById("deleteLinkModal");
    if (!modalEl) return;

    modalEl.addEventListener("show.bs.modal", function (event) {
      const trigger = event.relatedTarget;
      if (!trigger) return;
      const deleteUrl = trigger.getAttribute("data-delete-url");
      const code = trigger.getAttribute("data-link-code");
      const form = document.getElementById("deleteLinkForm");
      const codeEl = document.getElementById("deleteLinkCode");
      if (form && deleteUrl) form.action = deleteUrl;
      if (codeEl && code) codeEl.textContent = "/" + code;
    });
  }

  function initBootstrapTooltips() {
    if (typeof bootstrap === "undefined" || !bootstrap.Tooltip) return;
    document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(function (el) {
      new bootstrap.Tooltip(el);
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initThemeToggle();
    initSidebar();
    initCopyButtons();
    initDeleteModal();
    initBootstrapTooltips();
  });

  window.SmartLink = {
    copyText,
    showToast,
  };
})();
