"""Authenticated Student API endpoints: bookmarks, download history, and paper submissions."""

from __future__ import annotations

import sqlite3
import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel

from app.core.config import SUBMISSIONS_STORAGE_DIR
from app.core.deps import enforce_api_rate_limit, get_db, require_user
from app.core.security import is_safe_http_url, validate_pdf_bytes
from app.services.papers_service import hydrate_papers

router = APIRouter(
    prefix="/api", tags=["Student API"], dependencies=[Depends(enforce_api_rate_limit)]
)


class BookmarkPayload(BaseModel):
    paper_id: str


@router.get("/bookmarks")
def list_bookmarks(
    user: dict[str, Any] = Depends(require_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        """
        SELECT p.*, e.name AS exam_name, e.slug AS exam_slug,
               s.name AS state_name, s.slug AS state_slug,
               u.name AS university_name, u.slug AS university_slug,
               b.created_at AS bookmarked_at
        FROM bookmarks b
        JOIN papers p ON p.id = b.paper_id
        LEFT JOIN exams e ON e.id = p.exam_id
        LEFT JOIN states s ON s.id = p.state_id
        LEFT JOIN universities u ON u.id = p.university_id
        WHERE b.user_id = ? AND p.deleted_at IS NULL
        ORDER BY b.created_at DESC
        """,
        (user["id"],),
    ).fetchall()
    return {"bookmarks": hydrate_papers(conn, rows)}


@router.post("/bookmarks", status_code=status.HTTP_201_CREATED)
def add_bookmark(
    payload: BookmarkPayload,
    user: dict[str, Any] = Depends(require_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    paper = conn.execute(
        "SELECT id FROM papers WHERE id = ? AND deleted_at IS NULL", (payload.paper_id,)
    ).fetchone()
    if not paper:
        raise HTTPException(status_code=404, detail="Question paper not found.")
    conn.execute(
        """
        INSERT OR IGNORE INTO bookmarks (id, user_id, paper_id)
        VALUES (?, ?, ?)
        """,
        (str(uuid.uuid4()), user["id"], payload.paper_id),
    )
    return {"message": "Paper saved to bookmarks.", "bookmarked": True}


@router.delete("/bookmarks/{paper_id}")
def remove_bookmark(
    paper_id: str,
    user: dict[str, Any] = Depends(require_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    conn.execute(
        "DELETE FROM bookmarks WHERE user_id = ? AND paper_id = ?",
        (user["id"], paper_id),
    )
    return {"message": "Bookmark removed.", "bookmarked": False}


@router.get("/downloads")
def list_downloads(
    user: dict[str, Any] = Depends(require_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        """
        SELECT
            dl.id AS log_id,
            dl.action_type,
            dl.created_at AS downloaded_at,
            p.id AS paper_id,
            p.title,
            p.slug,
            p.year,
            e.name AS exam_name
        FROM download_logs dl
        JOIN papers p ON p.id = dl.paper_id
        LEFT JOIN exams e ON e.id = p.exam_id
        WHERE dl.user_id = ? AND p.deleted_at IS NULL
        ORDER BY dl.created_at DESC
        LIMIT 50
        """,
        (user["id"],),
    ).fetchall()
    return {"downloads": [dict(r) for r in rows]}


@router.get("/submissions")
def list_my_submissions(
    user: dict[str, Any] = Depends(require_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        """
        SELECT * FROM submissions
        WHERE user_id = ?
        ORDER BY created_at DESC
        """,
        (user["id"],),
    ).fetchall()
    return {"submissions": [dict(r) for r in rows]}


@router.post("/submissions", status_code=status.HTTP_201_CREATED)
async def submit_paper(
    title: str = Form(..., min_length=4, max_length=240),
    exam_name: str = Form(..., min_length=2, max_length=120),
    year: int = Form(..., ge=1990, le=2035),
    category_name: str = Form(default=""),
    subject_name: str = Form(default=""),
    language_name: str = Form(default="English"),
    source_url: str = Form(default=""),
    notes: str = Form(default=""),
    file: UploadFile | None = File(default=None),
    user: dict[str, Any] = Depends(require_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    clean_url = source_url.strip()
    if clean_url and not is_safe_http_url(clean_url):
        raise HTTPException(status_code=400, detail="Source URL must begin with http:// or https://")

    stored_path = None
    orig_name = None
    file_size = 0
    checksum = None

    if file and file.filename:
        raw = await file.read()
        ok, err, checksum = validate_pdf_bytes(raw, file.filename)
        if not ok:
            raise HTTPException(status_code=400, detail=err)
        SUBMISSIONS_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        unique_name = f"{uuid.uuid4().hex}.pdf"
        (SUBMISSIONS_STORAGE_DIR / unique_name).write_bytes(raw)
        stored_path = unique_name
        orig_name = file.filename
        file_size = len(raw)

    if not clean_url and not stored_path:
        raise HTTPException(
            status_code=400,
            detail="Provide either a direct official PDF URL or upload a PDF document.",
        )

    sub_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO submissions (
            id, user_id, submitter_name, submitter_email, title, exam_name,
            category_name, subject_name, year, language_name, source_url,
            file_path, file_name, file_size, checksum, notes, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
        """,
        (
            sub_id,
            user["id"],
            user["full_name"],
            user["email"],
            title.strip(),
            exam_name.strip(),
            category_name.strip() or None,
            subject_name.strip() or None,
            year,
            language_name.strip() or "English",
            clean_url or None,
            stored_path,
            orig_name,
            file_size,
            checksum,
            notes.strip() or None,
        ),
    )
    return {
        "id": sub_id,
        "message": "Submission received! Our editorial team will verify and publish it shortly.",
    }
