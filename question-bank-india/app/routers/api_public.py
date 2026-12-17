"""Public REST API endpoints for Question Bank India."""

from __future__ import annotations

import os
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.core.config import PDF_STORAGE_DIR
from app.core.deps import (
    enforce_api_rate_limit,
    get_client_ip,
    get_current_user_optional,
    get_db,
)
from app.core.security import hash_ip, is_safe_http_url
from app.services.papers_service import (
    get_categories_with_counts,
    get_exams_with_counts,
    get_filter_options,
    get_paper_detail,
    get_search_suggestions,
    get_states_with_counts,
    get_universities_with_counts,
    search_papers,
)

router = APIRouter(
    prefix="/api", tags=["Public API"], dependencies=[Depends(enforce_api_rate_limit)]
)


class ReportPayload(BaseModel):
    paper_id: str | None = None
    reporter_name: str | None = Field(default=None, max_length=120)
    reporter_email: str | None = Field(default=None, max_length=180)
    reason: str = Field(..., min_length=3, max_length=80)
    details: str = Field(..., min_length=8, max_length=2000)


@router.get("/papers")
def list_papers(
    q: str = "",
    category: str = "",
    exam: str = "",
    year: str = "",
    state: str = "",
    subject: str = "",
    language: str = "",
    class_level: str = Query(default="", alias="class"),
    semester: str = "",
    stage: str = "",
    paper_type: str = "",
    university: str = "",
    pdf_only: str = "",
    verification_status: str = "",
    sort: str = "latest",
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=12, ge=1, le=50),
    conn: sqlite3.Connection = Depends(get_db),
):
    return search_papers(
        conn,
        q=q,
        category=category,
        exam=exam,
        year=year,
        state=state,
        subject=subject,
        language=language,
        class_level=class_level,
        semester=semester,
        stage=stage,
        paper_type=paper_type,
        university=university,
        pdf_only=pdf_only,
        verification_status=verification_status,
        sort=sort,
        page=page,
        per_page=per_page,
    )


@router.get("/search")
def search_endpoint(
    q: str = "",
    category: str = "",
    exam: str = "",
    year: str = "",
    state: str = "",
    subject: str = "",
    language: str = "",
    class_level: str = Query(default="", alias="class"),
    semester: str = "",
    stage: str = "",
    paper_type: str = "",
    university: str = "",
    pdf_only: str = "",
    verification_status: str = "",
    sort: str = "latest",
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=12, ge=1, le=50),
    conn: sqlite3.Connection = Depends(get_db),
):
    results = search_papers(
        conn,
        q=q,
        category=category,
        exam=exam,
        year=year,
        state=state,
        subject=subject,
        language=language,
        class_level=class_level,
        semester=semester,
        stage=stage,
        paper_type=paper_type,
        university=university,
        pdf_only=pdf_only,
        verification_status=verification_status,
        sort=sort,
        page=page,
        per_page=per_page,
    )
    results["filters"] = get_filter_options(conn)
    return results


@router.get("/search/suggestions")
def search_suggestions(
    q: str = "",
    limit: int = Query(default=8, ge=1, le=15),
    conn: sqlite3.Connection = Depends(get_db),
):
    return {"suggestions": get_search_suggestions(conn, q=q, limit=limit)}


@router.get("/papers/{paper_id}")
def get_paper(paper_id: str, conn: sqlite3.Connection = Depends(get_db)):
    paper = get_paper_detail(conn, paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail="Question paper not found.")
    return {"paper": paper}


def _stream_file_range(path: Path, start: int, end: int, chunk_size: int = 64 * 1024):
    with path.open("rb") as fh:
        fh.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            chunk = fh.read(min(chunk_size, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


@router.get("/papers/{paper_id}/file")
def get_paper_file(
    paper_id: str,
    request: Request,
    mode: str = Query(default="preview"),  # preview | download
    file_id: str = "",
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    paper = get_paper_detail(conn, paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail="Question paper not found.")

    selected_file = None
    if file_id:
        selected_file = next(
            (f for f in paper["files"] if f["id"] == file_id), None
        )
    if not selected_file and paper["files"]:
        selected_file = paper["files"][0]

    # Record download or preview log
    action_type = "download" if mode == "download" else "preview"
    ip_hashed = hash_ip(get_client_ip(request))
    ua = (request.headers.get("user-agent") or "")[:200]
    conn.execute(
        """
        INSERT INTO download_logs (id, paper_id, user_id, ip_hash, user_agent, action_type)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            str(uuid.uuid4()),
            paper["id"],
            user["id"] if user else None,
            ip_hashed,
            ua,
            action_type,
        ),
    )
    if mode == "download":
        conn.execute(
            "UPDATE papers SET download_count = download_count + 1 WHERE id = ?",
            (paper["id"],),
        )
    else:
        conn.execute(
            "UPDATE papers SET view_count = view_count + 1 WHERE id = ?",
            (paper["id"],),
        )

    # Local stored PDF with byte-range streaming
    if selected_file and selected_file.get("storage_key"):
        safe_name = os.path.basename(selected_file["storage_key"])
        pdf_path = (PDF_STORAGE_DIR / safe_name).resolve()
        if not str(pdf_path).startswith(str(PDF_STORAGE_DIR.resolve())) or not pdf_path.exists():
            raise HTTPException(status_code=404, detail="Stored PDF file not found.")

        file_size = pdf_path.stat().st_size
        download_name = selected_file.get("file_name") or f"{paper['slug']}.pdf"
        disposition = "attachment" if mode == "download" else "inline"
        headers = {
            "Accept-Ranges": "bytes",
            "Content-Disposition": f'{disposition}; filename="{download_name}"',
            "X-Content-Type-Options": "nosniff",
        }

        range_header = request.headers.get("range")
        if range_header and range_header.startswith("bytes="):
            byte_range = range_header.replace("bytes=", "", 1).split(",")[0].strip()
            parts = byte_range.split("-", 1)
            try:
                start = int(parts[0]) if parts[0] else 0
                end = int(parts[1]) if parts[1] else file_size - 1
            except ValueError:
                raise HTTPException(status_code=416, detail="Invalid Range header.")
            if start >= file_size or end >= file_size or start > end:
                raise HTTPException(status_code=416, detail="Requested range not satisfiable.")
            headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"
            headers["Content-Length"] = str(end - start + 1)
            return StreamingResponse(
                _stream_file_range(pdf_path, start, end),
                status_code=206,
                media_type="application/pdf",
                headers=headers,
            )

        return FileResponse(
            path=pdf_path,
            media_type="application/pdf",
            filename=download_name if mode == "download" else None,
            headers=headers,
        )

    # Direct original resource URL
    external_url = (
        (selected_file.get("external_url") if selected_file else None)
        or paper.get("source_url")
    )
    if external_url and is_safe_http_url(external_url):
        return RedirectResponse(url=external_url, status_code=302)

    raise HTTPException(
        status_code=404, detail="No PDF file or official resource URL attached to this paper."
    )


@router.get("/categories")
def list_categories(conn: sqlite3.Connection = Depends(get_db)):
    return {"categories": get_categories_with_counts(conn)}


@router.get("/exams")
def list_exams(
    popular: bool = False, conn: sqlite3.Connection = Depends(get_db)
):
    return {"exams": get_exams_with_counts(conn, popular_only=popular)}


@router.get("/states")
def list_states(conn: sqlite3.Connection = Depends(get_db)):
    return {"states": get_states_with_counts(conn)}


@router.get("/universities")
def list_universities(conn: sqlite3.Connection = Depends(get_db)):
    return {"universities": get_universities_with_counts(conn)}


@router.post("/reports", status_code=201)
def create_report(
    payload: ReportPayload,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    if payload.paper_id:
        exists = conn.execute(
            "SELECT id FROM papers WHERE id = ? AND deleted_at IS NULL",
            (payload.paper_id,),
        ).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Referenced paper not found.")

    report_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO reports (
            id, paper_id, user_id, reporter_name, reporter_email, reason, details, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'open')
        """,
        (
            report_id,
            payload.paper_id,
            user["id"] if user else None,
            (payload.reporter_name or (user["full_name"] if user else "Guest")).strip(),
            (payload.reporter_email or (user["email"] if user else "")).strip() or None,
            payload.reason.strip(),
            payload.details.strip(),
        ),
    )
    return {
        "id": report_id,
        "message": "Thank you. Your report has been submitted for administrator review.",
    }
