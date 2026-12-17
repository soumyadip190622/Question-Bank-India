/* Admin Dashboard Controllers for Question Bank India */

const { apiFetch, showToast } = window.QBI || {};

function esc(val) {
  const div = document.createElement("div");
  div.textContent = val ?? "";
  return div.innerHTML;
}

function initAdminSidebar() {
  const toggle = document.getElementById("admin-sidebar-toggle");
  const sidebar = document.getElementById("admin-sidebar");
  if (!toggle || !sidebar) return;
  toggle.addEventListener("click", () => sidebar.classList.toggle("open"));
}

async function initAdminDashboard() {
  const root = document.getElementById("admin-dashboard-root");
  if (!root) return;
  try {
    const data = await window.QBI.apiFetch("/api/admin/analytics");
    const s = data.summary;
    const set = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.textContent = val;
    };
    set("kpi-total-papers", s.total_papers);
    set("kpi-published", s.published_papers);
    set("kpi-drafts", s.draft_papers);
    set("kpi-pending", s.pending_verification);
    set("kpi-downloads", Number(s.total_downloads).toLocaleString("en-IN"));
    set("kpi-students", s.registered_students);
    set("kpi-storage", s.storage_label);
    set("kpi-reports", s.open_reports);

    const recentBody = document.getElementById("recent-papers-body");
    if (recentBody) {
      recentBody.innerHTML = data.recent_papers
        .map(
          (p) => `
          <tr>
            <td><a href="/paper/${esc(p.slug)}" style="font-weight:600;color:#2563EB;">${esc(p.title)}</a></td>
            <td>${esc(p.exam_name || "—")}</td>
            <td>${esc(p.year)}</td>
            <td><span class="badge ${p.publication_status === "published" ? "badge-green" : "badge-amber"}">${esc(p.publication_status)}</span></td>
            <td>${Number(p.download_count).toLocaleString("en-IN")}</td>
          </tr>`
        )
        .join("");
    }

    const topBody = document.getElementById("top-papers-body");
    if (topBody) {
      topBody.innerHTML = data.top_papers
        .map(
          (p) => `
          <tr>
            <td><a href="/paper/${esc(p.slug)}" style="font-weight:600;">${esc(p.title)}</a></td>
            <td>${esc(p.exam_name || "—")}</td>
            <td><strong>${Number(p.download_count).toLocaleString("en-IN")}</strong></td>
          </tr>`
        )
        .join("");
    }

    const examBars = document.getElementById("exam-chart-bars");
    if (examBars && data.top_exams.length) {
      const maxVal = Math.max(1, ...data.top_exams.map((x) => x.downloads));
      examBars.innerHTML = data.top_exams
        .slice(0, 7)
        .map((ex) => {
          const pct = Math.max(8, Math.round((ex.downloads / maxVal) * 100));
          return `
            <div class="chart-bar-col" title="${esc(ex.name)}: ${ex.downloads} downloads">
              <span class="text-xs muted">${Number(ex.downloads).toLocaleString("en-IN")}</span>
              <div class="chart-bar-fill" style="height:${pct}%;"></div>
              <span class="text-xs" style="text-align:center;max-width:72px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(ex.name)}</span>
            </div>`;
        })
        .join("");
    }
  } catch (err) {
    window.QBI.showToast(err.message, "error");
  }
}

async function initAdminPapers() {
  const tbody = document.getElementById("admin-papers-tbody");
  if (!tbody) return;
  const qInput = document.getElementById("admin-paper-search");
  const pubSelect = document.getElementById("admin-pub-filter");
  const verSelect = document.getElementById("admin-ver-filter");
  let currentPage = 1;

  async function loadPapers() {
    const params = new URLSearchParams({
      q: qInput?.value.trim() || "",
      publication_status: pubSelect?.value || "all",
      verification_status: verSelect?.value || "all",
      page: String(currentPage),
      per_page: "15",
    });
    tbody.innerHTML = `<tr><td colspan="7" class="muted">Loading papers...</td></tr>`;
    try {
      const data = await window.QBI.apiFetch(`/api/admin/papers?${params.toString()}`);
      if (!data.items.length) {
        tbody.innerHTML = `<tr><td colspan="7" class="muted">No papers match the selected filters.</td></tr>`;
        return;
      }
      tbody.innerHTML = data.items
        .map(
          (p) => `
          <tr>
            <td>
              <div style="font-weight:600;color:#0F172A;">${esc(p.title)}</div>
              <div class="text-xs muted">${esc(p.exam_name || "General")} • ${esc(p.paper_type)}</div>
            </td>
            <td>${esc(p.year)}</td>
            <td><span class="badge ${p.publication_status === "published" ? "badge-green" : "badge-amber"}">${esc(p.publication_status)}</span></td>
            <td><span class="badge ${p.verification_status === "verified" ? "badge-blue" : "badge-slate"}">${esc(p.verification_status)}</span></td>
            <td>${Number(p.download_count).toLocaleString("en-IN")}</td>
            <td>${p.direct_resource_url ? `<a href="${esc(p.direct_resource_url)}" target="_blank" rel="noopener noreferrer" class="text-xs" style="color:#2563EB;">Official Link</a>` : esc(p.file_size_label)}</td>
            <td>
              <div style="display:flex;gap:6px;flex-wrap:wrap;">
                <a href="/admin/papers/upload?edit=${esc(p.id)}" class="btn btn-sm btn-secondary">Edit</a>
                <button class="btn btn-sm btn-secondary" data-toggle-pub="${esc(p.id)}" data-next-pub="${p.publication_status === "published" ? "draft" : "published"}">
                  ${p.publication_status === "published" ? "Unpublish" : "Publish"}
                </button>
                <button class="btn btn-sm btn-secondary" data-verify-paper="${esc(p.id)}">Verify</button>
                <button class="btn btn-sm btn-danger" data-delete-paper="${esc(p.id)}">Archive</button>
              </div>
            </td>
          </tr>`
        )
        .join("");
      const pager = document.getElementById("admin-papers-pager");
      if (pager) {
        pager.innerHTML = `Showing page ${data.page} of ${data.total_pages} (${data.total} total)`;
      }
    } catch (err) {
      window.QBI.showToast(err.message, "error");
    }
  }

  tbody.addEventListener("click", async (e) => {
    const pubBtn = e.target.closest("[data-toggle-pub]");
    const verBtn = e.target.closest("[data-verify-paper]");
    const delBtn = e.target.closest("[data-delete-paper]");
    try {
      if (pubBtn) {
        await window.QBI.apiFetch(`/api/admin/papers/${pubBtn.dataset.togglePub}`, {
          method: "PATCH",
          body: JSON.stringify({ publication_status: pubBtn.dataset.nextPub }),
        });
        window.QBI.showToast("Publication status updated.", "success");
        loadPapers();
      } else if (verBtn) {
        await window.QBI.apiFetch(`/api/admin/papers/${verBtn.dataset.verifyPaper}`, {
          method: "PATCH",
          body: JSON.stringify({ verification_status: "verified" }),
        });
        window.QBI.showToast("Paper marked as verified.", "success");
        loadPapers();
      } else if (delBtn) {
        if (!confirm("Archive this question paper?")) return;
        await window.QBI.apiFetch(`/api/admin/papers/${delBtn.dataset.deletePaper}`, {
          method: "DELETE",
        });
        window.QBI.showToast("Paper archived.", "success");
        loadPapers();
      }
    } catch (err) {
      window.QBI.showToast(err.message, "error");
    }
  });

  [qInput, pubSelect, verSelect].forEach((el) => {
    if (el) {
      el.addEventListener("change", () => {
        currentPage = 1;
        loadPapers();
      });
    }
  });
  document.getElementById("admin-paper-search-btn")?.addEventListener("click", () => {
    currentPage = 1;
    loadPapers();
  });

  loadPapers();
}

function initPaperUploadForm() {
  const form = document.getElementById("admin-paper-form");
  if (!form) return;

  const pdfInput = document.getElementById("pdf-file-input");
  const uploadStatus = document.getElementById("pdf-upload-status");
  let uploadedFileMeta = null;

  if (pdfInput) {
    pdfInput.addEventListener("change", async () => {
      const file = pdfInput.files?.[0];
      if (!file) return;
      uploadStatus.textContent = "Uploading and validating PDF...";
      const fd = new FormData();
      fd.append("file", file);
      try {
        uploadedFileMeta = await window.QBI.apiFetch("/api/admin/upload", {
          method: "POST",
          body: fd,
        });
        uploadStatus.textContent = `Uploaded: ${uploadedFileMeta.file_name} (${uploadedFileMeta.file_size_label})`;
        window.QBI.showToast("PDF validated & uploaded.", "success");
      } catch (err) {
        uploadedFileMeta = null;
        uploadStatus.textContent = `Upload error: ${err.message}`;
        window.QBI.showToast(err.message, "error");
      }
    });
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const editingId = form.getAttribute("data-editing-id");
    const fd = new FormData(form);
    const getChecked = (name) =>
      Array.from(form.querySelectorAll(`input[name="${name}"]:checked`)).map((x) => x.value);

    const payload = {
      title: fd.get("title"),
      description: fd.get("description") || null,
      exam_id: fd.get("exam_id") || null,
      year: Number(fd.get("year")),
      stage: fd.get("stage") || null,
      class_level: fd.get("class_level") || null,
      semester: fd.get("semester") || null,
      paper_type: fd.get("paper_type") || "Question Paper",
      state_id: fd.get("state_id") || null,
      university_id: fd.get("university_id") || null,
      source_url: (fd.get("source_url") || "").trim() || null,
      source_type: fd.get("source_type") || "Official Portal",
      source_attribution: fd.get("source_attribution") || null,
      verification_status: fd.get("verification_status") || "verified",
      publication_status: fd.get("publication_status") || "published",
      category_ids: getChecked("category_ids"),
      subject_ids: getChecked("subject_ids"),
      language_ids: getChecked("language_ids"),
    };
    if (uploadedFileMeta) {
      payload.uploaded_file_token = uploadedFileMeta.storage_key;
      payload.uploaded_file_name = uploadedFileMeta.file_name;
      payload.uploaded_file_size = uploadedFileMeta.file_size;
      payload.uploaded_file_checksum = uploadedFileMeta.checksum;
    }

    try {
      if (editingId) {
        await window.QBI.apiFetch(`/api/admin/papers/${editingId}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        window.QBI.showToast("Question paper updated!", "success");
      } else {
        await window.QBI.apiFetch("/api/admin/papers", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        window.QBI.showToast("Question paper created!", "success");
      }
      setTimeout(() => {
        window.location.href = "/admin/papers";
      }, 700);
    } catch (err) {
      window.QBI.showToast(err.message, "error");
    }
  });
}

function initBulkUpload() {
  const form = document.getElementById("bulk-upload-form");
  if (!form) return;
  const filesInput = document.getElementById("bulk-files-input");
  const previewBody = document.getElementById("bulk-preview-tbody");
  const resultsBox = document.getElementById("bulk-results-box");
  const dropzone = document.getElementById("bulk-dropzone");

  function renderSelectedFiles(fileList) {
    if (!previewBody) return;
    const files = Array.from(fileList || []);
    if (!files.length) {
      previewBody.innerHTML = `<tr><td colspan="3" class="muted">No PDF files selected yet. You can also import direct official links via CSV below.</td></tr>`;
      return;
    }
    previewBody.innerHTML = files
      .map(
        (f) => `
        <tr>
          <td>${esc(f.name)}</td>
          <td>${(f.size / 1024).toFixed(1)} KB</td>
          <td><span class="badge ${f.name.toLowerCase().endsWith(".pdf") ? "badge-green" : "badge-red"}">${f.name.toLowerCase().endsWith(".pdf") ? "Valid PDF" : "Invalid Ext"}</span></td>
        </tr>`
      )
      .join("");
  }

  filesInput?.addEventListener("change", () => renderSelectedFiles(filesInput.files));
  if (dropzone && filesInput) {
    dropzone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
      filesInput.files = e.dataTransfer.files;
      renderSelectedFiles(filesInput.files);
    });
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(form);
    resultsBox.innerHTML = `<p class="muted">Processing bulk upload...</p>`;
    try {
      const res = await window.QBI.apiFetch("/api/admin/bulk-upload", {
        method: "POST",
        body: fd,
      });
      window.QBI.showToast(`Created ${res.created_count} papers!`, "success");
      resultsBox.innerHTML = `
        <div class="card">
          <h4>Upload Summary (${res.created_count} created)</h4>
          <ul>
            ${res.results
              .map(
                (r) =>
                  `<li><strong>${esc(r.file)}</strong>: <span class="badge ${r.status === "created" ? "badge-green" : "badge-amber"}">${esc(r.status)}</span> ${esc(r.message || r.title || "")}</li>`
              )
              .join("")}
          </ul>
        </div>`;
    } catch (err) {
      resultsBox.innerHTML = "";
      window.QBI.showToast(err.message, "error");
    }
  });
}

function initTaxonomyCrud() {
  const form = document.getElementById("taxonomy-create-form");
  if (form) {
    const endpoint = form.getAttribute("data-endpoint");
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(form);
      const payload = Object.fromEntries(fd.entries());
      if ("is_popular" in payload) {
        payload.is_popular = form.querySelector("[name='is_popular']")?.checked || false;
      }
      if ("display_order" in payload) {
        payload.display_order = Number(payload.display_order || 0);
      }
      try {
        await window.QBI.apiFetch(endpoint, {
          method: "POST",
          body: JSON.stringify(payload),
        });
        window.QBI.showToast("Item added successfully!", "success");
        window.location.reload();
      } catch (err) {
        window.QBI.showToast(err.message, "error");
      }
    });
  }

  document.querySelectorAll("[data-tax-delete]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!confirm("Delete this item?")) return;
      try {
        await window.QBI.apiFetch(btn.getAttribute("data-tax-delete"), { method: "DELETE" });
        window.QBI.showToast("Item removed.", "success");
        window.location.reload();
      } catch (err) {
        window.QBI.showToast(err.message, "error");
      }
    });
  });
}

async function initAdminUsers() {
  const tbody = document.getElementById("admin-users-tbody");
  if (!tbody) return;
  try {
    const data = await window.QBI.apiFetch("/api/admin/users");
    tbody.innerHTML = data.users
      .map(
        (u) => `
        <tr>
          <td><strong>${esc(u.full_name)}</strong><div class="text-xs muted">${esc(u.email)}</div></td>
          <td>
            <select class="form-control" style="max-width:150px;" data-user-role="${esc(u.id)}">
              <option value="STUDENT" ${u.role === "STUDENT" ? "selected" : ""}>STUDENT</option>
              <option value="ADMIN" ${u.role === "ADMIN" ? "selected" : ""}>ADMIN</option>
              <option value="SUPER_ADMIN" ${u.role === "SUPER_ADMIN" ? "selected" : ""}>SUPER_ADMIN</option>
            </select>
          </td>
          <td><span class="badge ${u.is_active ? "badge-green" : "badge-red"}">${u.is_active ? "Active" : "Suspended"}</span></td>
          <td>${esc(u.target_exam || "—")}</td>
          <td>
            <button class="btn btn-sm btn-secondary" data-user-toggle="${esc(u.id)}" data-active="${u.is_active ? "0" : "1"}">
              ${u.is_active ? "Suspend" : "Activate"}
            </button>
          </td>
        </tr>`
      )
      .join("");

    tbody.addEventListener("change", async (e) => {
      const sel = e.target.closest("[data-user-role]");
      if (!sel) return;
      try {
        await window.QBI.apiFetch(`/api/admin/users/${sel.dataset.userRole}`, {
          method: "PATCH",
          body: JSON.stringify({ role: sel.value }),
        });
        window.QBI.showToast("Role updated.", "success");
      } catch (err) {
        window.QBI.showToast(err.message, "error");
      }
    });

    tbody.addEventListener("click", async (e) => {
      const btn = e.target.closest("[data-user-toggle]");
      if (!btn) return;
      try {
        await window.QBI.apiFetch(`/api/admin/users/${btn.dataset.userToggle}`, {
          method: "PATCH",
          body: JSON.stringify({ is_active: btn.dataset.active === "1" }),
        });
        window.QBI.showToast("Account status updated.", "success");
        initAdminUsers();
      } catch (err) {
        window.QBI.showToast(err.message, "error");
      }
    });
  } catch (err) {
    window.QBI.showToast(err.message, "error");
  }
}

async function initAdminSubmissions() {
  const tbody = document.getElementById("admin-submissions-tbody");
  if (!tbody) return;
  try {
    const data = await window.QBI.apiFetch("/api/admin/submissions");
    if (!data.submissions.length) {
      tbody.innerHTML = `<tr><td colspan="6" class="muted">No submissions yet.</td></tr>`;
      return;
    }
    tbody.innerHTML = data.submissions
      .map(
        (s) => `
        <tr>
          <td><strong>${esc(s.title)}</strong><div class="text-xs muted">${esc(s.submitter_name)} (${esc(s.submitter_email)})</div></td>
          <td>${esc(s.exam_name)}</td>
          <td>${esc(s.year)}</td>
          <td>${s.source_url ? `<a href="${esc(s.source_url)}" target="_blank" rel="noopener noreferrer" style="color:#2563EB;">Direct Link</a>` : esc(s.file_name || "PDF")}</td>
          <td><span class="badge ${s.status === "approved" ? "badge-green" : s.status === "rejected" ? "badge-red" : "badge-amber"}">${esc(s.status)}</span></td>
          <td>
            ${
              s.status === "pending"
                ? `<div style="display:flex;gap:6px;">
                     <button class="btn btn-sm btn-success" data-sub-approve="${esc(s.id)}">Approve &amp; Publish</button>
                     <button class="btn btn-sm btn-danger" data-sub-reject="${esc(s.id)}">Reject</button>
                   </div>`
                : `<span class="text-xs muted">Reviewed</span>`
            }
          </td>
        </tr>`
      )
      .join("");

    tbody.addEventListener("click", async (e) => {
      const appBtn = e.target.closest("[data-sub-approve]");
      const rejBtn = e.target.closest("[data-sub-reject]");
      try {
        if (appBtn) {
          await window.QBI.apiFetch(`/api/admin/submissions/${appBtn.dataset.subApprove}/approve`, {
            method: "POST",
          });
          window.QBI.showToast("Submission approved and published!", "success");
          initAdminSubmissions();
        } else if (rejBtn) {
          await window.QBI.apiFetch(`/api/admin/submissions/${rejBtn.dataset.subReject}/reject`, {
            method: "POST",
          });
          window.QBI.showToast("Submission rejected.", "info");
          initAdminSubmissions();
        }
      } catch (err) {
        window.QBI.showToast(err.message, "error");
      }
    });
  } catch (err) {
    window.QBI.showToast(err.message, "error");
  }
}

async function initAdminReports() {
  const tbody = document.getElementById("admin-reports-tbody");
  if (!tbody) return;
  try {
    const data = await window.QBI.apiFetch("/api/admin/reports");
    if (!data.reports.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="muted">No reports or takedown requests.</td></tr>`;
      return;
    }
    tbody.innerHTML = data.reports
      .map(
        (r) => `
        <tr>
          <td><strong>${esc(r.reason)}</strong><div class="text-xs muted">${esc(r.details)}</div></td>
          <td>${r.paper_slug ? `<a href="/paper/${esc(r.paper_slug)}" style="color:#2563EB;">${esc(r.paper_title)}</a>` : "General"}</td>
          <td>${esc(r.reporter_name || "Guest")}<div class="text-xs muted">${esc(r.reporter_email || "")}</div></td>
          <td><span class="badge ${r.status === "resolved" ? "badge-green" : r.status === "open" ? "badge-red" : "badge-amber"}">${esc(r.status)}</span></td>
          <td>
            <div style="display:flex;gap:6px;">
              <button class="btn btn-sm btn-primary" data-rep-status="resolved" data-rep-id="${esc(r.id)}">Resolve</button>
              <button class="btn btn-sm btn-secondary" data-rep-status="dismissed" data-rep-id="${esc(r.id)}">Dismiss</button>
            </div>
          </td>
        </tr>`
      )
      .join("");

    tbody.addEventListener("click", async (e) => {
      const btn = e.target.closest("[data-rep-id]");
      if (!btn) return;
      try {
        await window.QBI.apiFetch(`/api/admin/reports/${btn.dataset.repId}`, {
          method: "PATCH",
          body: JSON.stringify({ status: btn.dataset.repStatus }),
        });
        window.QBI.showToast("Report status updated.", "success");
        initAdminReports();
      } catch (err) {
        window.QBI.showToast(err.message, "error");
      }
    });
  } catch (err) {
    window.QBI.showToast(err.message, "error");
  }
}

async function initAdminSettings() {
  const form = document.getElementById("admin-settings-form");
  const auditBody = document.getElementById("admin-audit-tbody");
  if (!form && !auditBody) return;

  try {
    if (form) {
      const data = await window.QBI.apiFetch("/api/admin/settings");
      const box = document.getElementById("settings-fields-box");
      box.innerHTML = data.settings
        .map(
          (s) => `
          <div class="form-group">
            <label class="form-label">${esc(s.key)}</label>
            <input class="form-control" name="${esc(s.key)}" value="${esc(s.value)}">
            <span class="text-xs muted">${esc(s.description || "")}</span>
          </div>`
        )
        .join("");
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(form);
        const settingsObj = Object.fromEntries(fd.entries());
        try {
          await window.QBI.apiFetch("/api/admin/settings", {
            method: "PATCH",
            body: JSON.stringify({ settings: settingsObj }),
          });
          window.QBI.showToast("Settings saved!", "success");
        } catch (err) {
          window.QBI.showToast(err.message, "error");
        }
      });
    }

    if (auditBody) {
      const logs = await window.QBI.apiFetch("/api/admin/audit-logs");
      auditBody.innerHTML = logs.audit_logs
        .map(
          (l) => `
          <tr>
            <td><strong>${esc(l.action)}</strong></td>
            <td>${esc(l.actor_email || "System")}</td>
            <td>${esc(l.entity_type)}</td>
            <td class="text-xs muted">${esc(l.details || "")}</td>
            <td class="text-xs muted">${esc(l.created_at)}</td>
          </tr>`
        )
        .join("");
    }
  } catch (err) {
    window.QBI.showToast(err.message, "error");
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initAdminSidebar();
  initAdminDashboard();
  initAdminPapers();
  initPaperUploadForm();
  initBulkUpload();
  initTaxonomyCrud();
  initAdminUsers();
  initAdminSubmissions();
  initAdminReports();
  initAdminSettings();
});
