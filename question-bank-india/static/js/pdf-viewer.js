/* Interactive PDF.js + Graceful Official Resource Previewer */

document.addEventListener("DOMContentLoaded", async () => {
  const root = document.getElementById("pdf-viewer-root");
  if (!root) return;

  const hasLocalPdf = root.getAttribute("data-has-local") === "true";
  const streamUrl = root.getAttribute("data-stream-url");
  const directUrl = root.getAttribute("data-direct-url");
  const stage = document.getElementById("pdf-stage");
  const canvas = document.getElementById("pdf-canvas");
  const statusBox = document.getElementById("pdf-status");
  const pageInfo = document.getElementById("pdf-page-info");
  const zoomLabel = document.getElementById("pdf-zoom-label");
  const prevBtn = document.getElementById("pdf-prev");
  const nextBtn = document.getElementById("pdf-next");
  const zoomInBtn = document.getElementById("pdf-zoom-in");
  const zoomOutBtn = document.getElementById("pdf-zoom-out");
  const fitWidthBtn = document.getElementById("pdf-fit-width");
  const fullscreenBtn = document.getElementById("pdf-fullscreen");
  const printBtn = document.getElementById("pdf-print");

  let pdfDoc = null;
  let currentPage = 1;
  let currentScale = 1.15;
  let rendering = false;

  function showDirectResourceFallback(reason) {
    if (canvas) canvas.style.display = "none";
    statusBox.innerHTML = `
      <div class="card" style="max-width:620px;margin:24px auto;color:#1E293B;text-align:center;">
        <h3 style="margin-bottom:8px;color:#0F172A;">Direct Official PDF Resource</h3>
        <p class="muted text-sm" style="margin-bottom:16px;">${reason}</p>
        ${
          directUrl
            ? `<div style="display:flex;gap:10px;justify-content:center;flex-wrap:wrap;">
                 <a href="${directUrl}" target="_blank" rel="noopener noreferrer" class="btn btn-primary">
                   Open Official PDF / Portal
                 </a>
                 <a href="${streamUrl}&mode=download" class="btn btn-secondary">
                   Track &amp; Launch Resource
                 </a>
               </div>
               <p class="text-xs muted mt-2" style="word-break:break-all;">Source: ${directUrl}</p>`
            : `<p class="muted text-sm">No PDF URL attached yet.</p>`
        }
      </div>`;
    statusBox.style.display = "block";
  }

  async function renderPage(num) {
    if (!pdfDoc || rendering) return;
    rendering = true;
    try {
      const page = await pdfDoc.getPage(num);
      const viewport = page.getViewport({ scale: currentScale });
      const ctx = canvas.getContext("2d");
      canvas.height = viewport.height;
      canvas.width = viewport.width;
      await page.render({ canvasContext: ctx, viewport }).promise;
      pageInfo.textContent = `Page ${currentPage} of ${pdfDoc.numPages}`;
      zoomLabel.textContent = `${Math.round(currentScale * 100)}%`;
      prevBtn.disabled = currentPage <= 1;
      nextBtn.disabled = currentPage >= pdfDoc.numPages;
    } finally {
      rendering = false;
    }
  }

  if (fullscreenBtn) {
    fullscreenBtn.addEventListener("click", () => {
      if (!document.fullscreenElement) {
        root.requestFullscreen?.();
      } else {
        document.exitFullscreen?.();
      }
    });
  }

  if (printBtn) {
    printBtn.addEventListener("click", () => {
      if (hasLocalPdf) {
        const w = window.open(streamUrl, "_blank");
        if (w) w.addEventListener("load", () => w.print());
      } else if (directUrl) {
        window.open(directUrl, "_blank", "noopener,noreferrer");
      }
    });
  }

  if (!hasLocalPdf) {
    // External original resource URL: embed iframe if possible, or show direct official link
    if (directUrl && directUrl.toLowerCase().endsWith(".pdf")) {
      if (canvas) canvas.style.display = "none";
      statusBox.innerHTML = `
        <div style="width:100%;max-width:960px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px;background:#1E293B;padding:10px 14px;border-radius:8px;">
            <span class="text-sm" style="color:#E2E8F0;">Viewing direct official resource. If blocked by the host website's security policy, open directly:</span>
            <a href="${directUrl}" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-primary">Open Direct PDF</a>
          </div>
          <iframe class="pdf-iframe-fallback" src="${directUrl}" title="Official Question Paper PDF"></iframe>
        </div>`;
      statusBox.style.display = "block";
    } else {
      showDirectResourceFallback(
        "This question paper links directly to its original official examination portal so you always get the authentic document."
      );
    }
    return;
  }

  // Local PDF: load via PDF.js if available, else native iframe
  if (typeof window.pdfjsLib === "undefined") {
    if (canvas) canvas.style.display = "none";
    statusBox.innerHTML = `<iframe class="pdf-iframe-fallback" src="${streamUrl}" title="PDF Preview"></iframe>`;
    statusBox.style.display = "block";
    return;
  }

  try {
    window.pdfjsLib.GlobalWorkerOptions.workerSrc =
      "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";
    const loadingTask = window.pdfjsLib.getDocument(streamUrl);
    pdfDoc = await loadingTask.promise;
    statusBox.style.display = "none";
    canvas.style.display = "block";
    await renderPage(currentPage);

    prevBtn?.addEventListener("click", () => {
      if (currentPage > 1) {
        currentPage -= 1;
        renderPage(currentPage);
      }
    });
    nextBtn?.addEventListener("click", () => {
      if (currentPage < pdfDoc.numPages) {
        currentPage += 1;
        renderPage(currentPage);
      }
    });
    zoomInBtn?.addEventListener("click", () => {
      currentScale = Math.min(2.6, currentScale + 0.2);
      renderPage(currentPage);
    });
    zoomOutBtn?.addEventListener("click", () => {
      currentScale = Math.max(0.5, currentScale - 0.2);
      renderPage(currentPage);
    });
    fitWidthBtn?.addEventListener("click", async () => {
      const page = await pdfDoc.getPage(currentPage);
      const vp = page.getViewport({ scale: 1 });
      const avail = Math.max(320, stage.clientWidth - 48);
      currentScale = avail / vp.width;
      renderPage(currentPage);
    });
  } catch {
    if (canvas) canvas.style.display = "none";
    statusBox.innerHTML = `<iframe class="pdf-iframe-fallback" src="${streamUrl}" title="PDF Preview"></iframe>`;
    statusBox.style.display = "block";
  }
});
