/* Search page multi-filter synchronization and mobile bottom sheet */

document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("search-filters-form");
  const sidebar = document.getElementById("filter-sidebar");
  const openFilterBtn = document.getElementById("open-mobile-filters");
  const closeFilterBtn = document.getElementById("close-mobile-filters");
  const sortSelect = document.getElementById("sort-select");
  const clearBtn = document.getElementById("clear-filters-btn");
  const resultsWrap = document.getElementById("search-results-wrap");

  if (openFilterBtn && sidebar) {
    openFilterBtn.addEventListener("click", () => {
      sidebar.classList.add("mobile-open");
    });
  }
  if (closeFilterBtn && sidebar) {
    closeFilterBtn.addEventListener("click", () => {
      sidebar.classList.remove("mobile-open");
    });
  }

  function submitFilters(resetPage = true) {
    if (!form) return;
    const params = new URLSearchParams();
    const fd = new FormData(form);
    for (const [k, v] of fd.entries()) {
      const val = String(v || "").trim();
      if (val) params.set(k, val);
    }
    const qTop = document.getElementById("search-page-query");
    if (qTop && qTop.value.trim()) {
      params.set("q", qTop.value.trim());
    }
    if (sortSelect && sortSelect.value) {
      params.set("sort", sortSelect.value);
    }
    if (!resetPage) {
      const curPage = new URLSearchParams(window.location.search).get("page");
      if (curPage) params.set("page", curPage);
    }
    if (resultsWrap) {
      resultsWrap.innerHTML = `
        <div class="grid-2">
          <div class="card"><div class="skeleton" style="height:140px;"></div></div>
          <div class="card"><div class="skeleton" style="height:140px;"></div></div>
        </div>`;
    }
    const base = window.location.pathname === "/papers" ? "/papers" : "/search";
    const qs = params.toString();
    window.location.href = qs ? `${base}?${qs}` : base;
  }

  if (form) {
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      submitFilters(true);
    });
    form.querySelectorAll("select, input[type='checkbox']").forEach((el) => {
      el.addEventListener("change", () => submitFilters(true));
    });
  }

  if (sortSelect) {
    sortSelect.addEventListener("change", () => submitFilters(true));
  }

  const topSearchForm = document.getElementById("search-top-form");
  if (topSearchForm) {
    topSearchForm.addEventListener("submit", (e) => {
      e.preventDefault();
      submitFilters(true);
    });
  }

  if (clearBtn) {
    clearBtn.addEventListener("click", () => {
      window.location.href = "/search";
    });
  }
});
