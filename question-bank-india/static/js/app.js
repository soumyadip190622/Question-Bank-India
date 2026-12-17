/* Global interactive behaviors for Question Bank India */

export function showToast(message, type = "info") {
  const container = document.getElementById("toast-container");
  if (!container) return;
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 3800);
}

export async function apiFetch(url, options = {}) {
  const res = await fetch(url, {
    credentials: "same-origin",
    headers: {
      ...(options.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(options.headers || {}),
    },
    ...options,
  });
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    const errMsg = (data && (data.detail || data.message)) || `Request failed (${res.status})`;
    throw new Error(errMsg);
  }
  return data;
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str ?? "";
  return div.innerHTML;
}

function initMobileMenu() {
  const btn = document.getElementById("mobile-menu-btn");
  const drawer = document.getElementById("mobile-drawer");
  if (!btn || !drawer) return;
  btn.addEventListener("click", () => {
    const open = drawer.classList.toggle("open");
    btn.setAttribute("aria-expanded", String(open));
  });
}

function initFaq() {
  document.querySelectorAll(".faq-trigger").forEach((trigger) => {
    trigger.addEventListener("click", () => {
      const item = trigger.closest(".faq-item");
      if (!item) return;
      item.classList.toggle("open");
    });
  });
}

function initLogout() {
  document.querySelectorAll("[data-logout-btn]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await apiFetch("/api/auth/logout", { method: "POST" });
        showToast("Signed out successfully.", "success");
        window.location.href = "/";
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });
}

function initSearchAutocomplete() {
  document.querySelectorAll("[data-smart-search]").forEach((wrap) => {
    const input = wrap.querySelector("input[name='q']");
    const dropdown = wrap.querySelector(".search-suggestions");
    if (!input || !dropdown) return;

    let timer = null;
    input.addEventListener("input", () => {
      clearTimeout(timer);
      const q = input.value.trim();
      if (q.length < 2) {
        dropdown.classList.remove("open");
        dropdown.innerHTML = "";
        return;
      }
      timer = setTimeout(async () => {
        try {
          const data = await apiFetch(`/api/search/suggestions?q=${encodeURIComponent(q)}`);
          if (!data.suggestions || !data.suggestions.length) {
            dropdown.classList.remove("open");
            return;
          }
          dropdown.innerHTML = data.suggestions
            .map(
              (s) => `
              <a href="${escapeHtml(s.url)}" class="suggestion-item">
                <span>${escapeHtml(s.label)}</span>
                <span class="badge badge-slate">${escapeHtml(s.type)}</span>
              </a>`
            )
            .join("");
          dropdown.classList.add("open");
        } catch {
          dropdown.classList.remove("open");
        }
      }, 220);
    });

    document.addEventListener("click", (e) => {
      if (!wrap.contains(e.target)) {
        dropdown.classList.remove("open");
      }
    });
  });
}

function initStateSearch() {
  const input = document.getElementById("state-quick-filter");
  const grid = document.getElementById("state-quick-grid");
  if (!input || !grid) return;
  const items = Array.from(grid.querySelectorAll("[data-state-name]"));
  input.addEventListener("input", () => {
    const q = input.value.trim().toLowerCase();
    items.forEach((el) => {
      const name = (el.getAttribute("data-state-name") || "").toLowerCase();
      const exam = (el.getAttribute("data-state-exam") || "").toLowerCase();
      el.style.display = !q || name.includes(q) || exam.includes(q) ? "" : "none";
    });
  });
}

function initBookmarks() {
  document.querySelectorAll("[data-bookmark-btn]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const paperId = btn.getAttribute("data-paper-id");
      const active = btn.getAttribute("data-bookmarked") === "true";
      try {
        if (active) {
          await apiFetch(`/api/bookmarks/${encodeURIComponent(paperId)}`, { method: "DELETE" });
          btn.setAttribute("data-bookmarked", "false");
          btn.innerHTML = "<span>Save Bookmark</span>";
          showToast("Removed from bookmarks.", "info");
        } else {
          await apiFetch("/api/bookmarks", {
            method: "POST",
            body: JSON.stringify({ paper_id: paperId }),
          });
          btn.setAttribute("data-bookmarked", "true");
          btn.innerHTML = "<span>Bookmarked</span>";
          showToast("Paper saved to your bookmarks!", "success");
        }
      } catch (err) {
        if (err.message.toLowerCase().includes("authentication")) {
          showToast("Please sign in to save bookmarks.", "warning");
          setTimeout(() => {
            window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
          }, 900);
        } else {
          showToast(err.message, "error");
        }
      }
    });
  });
}

function initShareButtons() {
  document.querySelectorAll("[data-share-btn]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const url = window.location.href;
      try {
        if (navigator.share) {
          await navigator.share({ title: document.title, url });
        } else if (navigator.clipboard) {
          await navigator.clipboard.writeText(url);
          showToast("Paper link copied to clipboard!", "success");
        }
      } catch {
        showToast("Share cancelled.", "info");
      }
    });
  });
}

function initReportModal() {
  const modal = document.getElementById("report-modal");
  const openBtn = document.getElementById("open-report-modal");
  const closeBtns = document.querySelectorAll("[data-close-modal]");
  const form = document.getElementById("report-form");

  if (openBtn && modal) {
    openBtn.addEventListener("click", () => modal.classList.add("open"));
  }
  closeBtns.forEach((b) =>
    b.addEventListener("click", () => {
      const parent = b.closest(".modal-backdrop");
      if (parent) parent.classList.remove("open");
    })
  );
  if (form) {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(form);
      const payload = Object.fromEntries(fd.entries());
      try {
        const res = await apiFetch("/api/reports", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        showToast(res.message, "success");
        form.reset();
        if (modal) modal.classList.remove("open");
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initMobileMenu();
  initFaq();
  initLogout();
  initSearchAutocomplete();
  initStateSearch();
  initBookmarks();
  initShareButtons();
  initReportModal();
});

window.QBI = { showToast, apiFetch };
