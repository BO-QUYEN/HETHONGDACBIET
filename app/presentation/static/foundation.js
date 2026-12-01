"use strict";

const loginForm = document.querySelector("#login-form");

if (loginForm) {
  const username = loginForm.elements.username;
  const remember = loginForm.elements.remember_login;
  const submit = loginForm.querySelector("[type=submit]");
  const toggle = loginForm.querySelector(".login-password-control");
  const password = loginForm.elements.password;
  const storageKey = "admin-foundation-username";

  try {
    const saved = localStorage.getItem(storageKey);
    if (saved) {
      username.value = saved;
      remember.checked = true;
    }
  } catch {
    remember.checked = false;
  }

  toggle.hidden = false;
  toggle.addEventListener("click", () => {
    const show = password.type === "password";
    password.type = show ? "text" : "password";
    toggle.setAttribute("aria-pressed", String(show));
    toggle.textContent = show ? "Ẩn mật khẩu" : "Hiện mật khẩu";
  });

  loginForm.addEventListener("submit", event => {
    if (submit.disabled) {
      event.preventDefault();
      return;
    }
    submit.disabled = true;
    submit.querySelector(".button-label").textContent = "Đang đăng nhập…";
    submit.classList.add("foundation-loading");
    try {
      if (remember.checked) localStorage.setItem(storageKey, username.value.trim());
      else localStorage.removeItem(storageKey);
    } catch {
      remember.checked = false;
    }
  });

  window.addEventListener("pageshow", () => {
    submit.disabled = false;
    submit.classList.remove("foundation-loading");
    submit.querySelector(".button-label").textContent = "Đăng nhập";
  });
}

const menuButton = document.querySelector("#menu-button");
if (menuButton) {
  const sidebar = document.querySelector("#sidebar");
  const desktop = matchMedia("(min-width: 1024px)");
  const key = "admin-foundation-sidebar";
  const displayMenu = open => {
    sidebar.classList.toggle("menu-open", open);
    menuButton.setAttribute("aria-expanded", String(open));
  };
  const restoreMenu = () => {
    try {
      displayMenu(desktop.matches && localStorage.getItem(key) === "open");
    } catch {
      displayMenu(false);
    }
  };
  restoreMenu();
  desktop.addEventListener("change", restoreMenu);
  menuButton.addEventListener("click", () => {
    const open = !sidebar.classList.contains("menu-open");
    displayMenu(open);
    if (desktop.matches) {
      try {
        localStorage.setItem(key, open ? "open" : "closed");
      } catch {
        // The menu still works when browser storage is unavailable.
      }
    }
  });
}

const clock = document.querySelector("[data-clock]");
if (clock) {
  const format = new Intl.DateTimeFormat("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh", dateStyle: "short", timeStyle: "medium"
  });
  const start = Date.parse(clock.dateTime);
  const origin = performance.now();
  setInterval(() => {
    clock.textContent = format.format(start + performance.now() - origin);
  }, 1000);
}

const auditFilter = document.querySelector("[data-audit-filter]");
if (auditFilter) {
  const loading = document.querySelector("#audit-loading");
  const results = document.querySelector("#audit-results");
  const showLoading = active => {
    results.hidden = active;
    loading.hidden = !active;
  };
  auditFilter.addEventListener("submit", () => showLoading(true));
  window.addEventListener("pageshow", () => showLoading(false));
}

const dialog = document.querySelector("#audit-dialog");
if (dialog && typeof dialog.showModal === "function") {
  const preview = document.querySelector("#audit-preview");
  let pending;
  dialog.addEventListener("close", () => pending?.abort());

  document.querySelectorAll("[data-audit-detail]").forEach(link => {
    link.addEventListener("click", async event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      pending?.abort();
      const controller = new AbortController();
      pending = controller;
      const title = document.createElement("h2");
      title.id = "detail-title";
      title.textContent = "Đang tải nhật ký…";
      const loading = document.createElement("div");
      loading.className = "foundation-skeleton";
      loading.setAttribute("aria-hidden", "true");
      preview.replaceChildren(title, loading);
      dialog.showModal();
      try {
        const response = await fetch(link.href, {signal: controller.signal});
        if (response.redirected || !response.ok) {
          window.location.assign(link.href);
          return;
        }
        const page = new DOMParser().parseFromString(await response.text(), "text/html");
        const details = page.querySelector("#event-details");
        if (!details) throw new Error("Missing audit details");
        if (!controller.signal.aborted) preview.replaceChildren(details);
      } catch {
        if (!controller.signal.aborted) {
          title.textContent = "Không thể tải chi tiết.";
          loading.remove();
        }
      }
    });
  });
}
