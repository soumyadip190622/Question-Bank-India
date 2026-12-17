"""Administrator & Super-Administrator REST APIs with strict server-side RBAC."""

from __future__ import annotations

import csv
import io
import sqlite3
import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from pydantic import BaseModel, Field

from app.core.config import PDF_STORAGE_DIR
from app.core.deps import (
    enforce_api_rate_limit,
    get_client_ip,
    get_db,
    require_admin,
    require_super_admin,
)
from app.core.security import is_safe_http_url, slugify, validate_pdf_bytes
from app.db.database import record_audit_log, sync_paper_fts
from app.services.papers_service import format_file_size, get_paper_detail, search_papers

router = APIRouter(
    prefix="/api/admin",
    tags=["Admin API"],
    dependencies=[Depends(enforce_api_rate_limit)],
)


class PaperCreatePayload(BaseModel):
    title: str = Field(..., min_length=4, max_length=260)
    description: str | None = Field(default=None, max_length=2000)
    exam_id: str | None = None
    year: int = Field(..., ge=1990, le=2035)
    stage: str | None = Field(default=None, max_length=80)
    class_level: str | None = Field(default=None, max_length=60)
    semester: str | None = Field(default=None, max_length=40)
    paper_type: str = Field(default="Question Paper", max_length=60)
    state_id: str | None = None
    university_id: str | None = None
    source_url: str | None = Field(default=None, max_length=500)
    source_type: str = Field(default="Official Portal", max_length=80)
    source_attribution: str | None = Field(default=None, max_length=200)
    redistribution_allowed: bool = True
    verification_status: str = Field(default="verified")
    publication_status: str = Field(default="published")
    category_ids: list[str] = Field(default_factory=list)
    subject_ids: list[str] = Field(default_factory=list)
    language_ids: list[str] = Field(default_factory=list)
    uploaded_file_token: str | None = None
    uploaded_file_name: str | None = None
    uploaded_file_size: int = 0
    uploaded_file_checksum: str | None = None


class PaperUpdatePayload(BaseModel):
    title: str | None = Field(default=None, min_length=4, max_length=260)
    description: str | None = None
    exam_id: str | None = None
    year: int | None = Field(default=None, ge=1990, le=2035)
    stage: str | None = None
    class_level: str | None = None
    semester: str | None = None
    paper_type: str | None = None
    state_id: str | None = None
    university_id: str | None = None
    source_url: str | None = None
    source_type: str | None = None
    source_attribution: str | None = None
    verification_status: str | None = None
    publication_status: str | None = None
    category_ids: list[str] | None = None
    subject_ids: list[str] | None = None
    language_ids: list[str] | None = None


class CategoryPayload(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    description: str | None = None
    icon: str = "folder"
    display_order: int = 0


class ExamPayload(BaseModel):
    name: str = Field(..., min_length=2, max_length=140)
    short_name: str | None = None
    category_id: str | None = None
    state_id: str | None = None
    conducting_body: str | None = None
    level: str = "National"
    description: str | None = None
    official_website: str | None = None
    is_popular: bool = False


class SubjectPayload(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    description: str | None = None


class StatePayload(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    code: str = Field(..., min_length=2, max_length=6)
    type: str = "State"
    capital: str | None = None
    featured_exam: str | None = None


class UniversityPayload(BaseModel):
    name: str = Field(..., min_length=2, max_length=180)
    short_name: str | None = None
    university_type: str = "Central"
    state_id: str | None = None
    city: str | None = None
    official_website: str | None = None
    description: str | None = None


class UserUpdatePayload(BaseModel):
    role: str | None = None
    is_active: bool | None = None


class ReportUpdatePayload(BaseModel):
    status: str
    resolution_notes: str | None = None


class SettingsUpdatePayload(BaseModel):
    settings: dict[str, str]


def _unique_slug(conn: sqlite3.Connection, table: str, base_title: str) -> str:
    base = slugify(base_title)
    candidate = base
    idx = 2
    while conn.execute(
        f"SELECT 1 FROM {table} WHERE slug = ?", (candidate,)
    ).fetchone():
        candidate = f"{base}-{idx}"
        idx += 1
    return candidate


@router.get("/analytics")
def get_analytics(
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    counts = conn.execute(
        """
        SELECT
            COUNT(*) AS total_papers,
            SUM(CASE WHEN publication_status = 'published' THEN 1 ELSE 0 END) AS published_papers,
            SUM(CASE WHEN publication_status = 'draft' THEN 1 ELSE 0 END) AS draft_papers,
            SUM(CASE WHEN verification_status = 'pending' THEN 1 ELSE 0 END) AS pending_verification,
            COALESCE(SUM(download_count), 0) AS total_downloads
        FROM papers WHERE deleted_at IS NULL
        """
    ).fetchone()

    students_cnt = conn.execute(
        """
        SELECT COUNT(*) AS cnt FROM users u
        JOIN roles r ON r.id = u.role_id
        WHERE u.deleted_at IS NULL AND r.name = 'STUDENT'
        """
    ).fetchone()["cnt"]

    storage_bytes = conn.execute(
        "SELECT COALESCE(SUM(file_size), 0) AS total_bytes FROM paper_files"
    ).fetchone()["total_bytes"]

    open_reports = conn.execute(
        "SELECT COUNT(*) AS cnt FROM reports WHERE status IN ('open', 'reviewing')"
    ).fetchone()["cnt"]

    pending_submissions = conn.execute(
        "SELECT COUNT(*) AS cnt FROM submissions WHERE status = 'pending'"
    ).fetchone()["cnt"]

    recent_papers = [
        dict(r)
        for r in conn.execute(
            """
            SELECT p.id, p.title, p.slug, p.year, p.publication_status,
                   p.verification_status, p.download_count, p.created_at,
                   e.name AS exam_name
            FROM papers p
            LEFT JOIN exams e ON e.id = p.exam_id
            WHERE p.deleted_at IS NULL
            ORDER BY p.created_at DESC
            LIMIT 8
            """
        ).fetchall()
    ]

    top_papers = [
        dict(r)
        for r in conn.execute(
            """
            SELECT p.id, p.title, p.slug, p.year, p.download_count, e.name AS exam_name
            FROM papers p
            LEFT JOIN exams e ON e.id = p.exam_id
            WHERE p.deleted_at IS NULL AND p.publication_status = 'published'
            ORDER BY p.download_count DESC
            LIMIT 8
            """
        ).fetchall()
    ]

    top_exams = [
        dict(r)
        for r in conn.execute(
            """
            SELECT e.name, e.slug, COUNT(p.id) AS paper_count,
                   COALESCE(SUM(p.download_count), 0) AS downloads
            FROM exams e
            LEFT JOIN papers p ON p.exam_id = e.id AND p.deleted_at IS NULL
            WHERE e.deleted_at IS NULL
            GROUP BY e.id
            ORDER BY downloads DESC, paper_count DESC
            LIMIT 8
            """
        ).fetchall()
    ]

    daily_activity = [
        dict(r)
        for r in conn.execute(
            """
            SELECT date(created_at) AS day, COUNT(*) AS count
            FROM download_logs
            WHERE created_at >= datetime('now', '-14 days')
            GROUP BY date(created_at)
            ORDER BY day ASC
            """
        ).fetchall()
    ]

    category_breakdown = [
        dict(r)
        for r in conn.execute(
            """
            SELECT c.name, COUNT(DISTINCT pc.paper_id) AS count
            FROM categories c
            LEFT JOIN paper_categories pc ON pc.category_id = c.id
            LEFT JOIN papers p ON p.id = pc.paper_id AND p.deleted_at IS NULL
            WHERE c.deleted_at IS NULL
            GROUP BY c.id
            ORDER BY count DESC
            """
        ).fetchall()
    ]

    return {
        "summary": {
            "total_papers": counts["total_papers"] or 0,
            "published_papers": counts["published_papers"] or 0,
            "draft_papers": counts["draft_papers"] or 0,
            "pending_verification": counts["pending_verification"] or 0,
            "total_downloads": counts["total_downloads"] or 0,
            "registered_students": students_cnt,
            "storage_bytes": storage_bytes,
            "storage_label": format_file_size(storage_bytes),
            "open_reports": open_reports,
            "pending_submissions": pending_submissions,
        },
        "recent_papers": recent_papers,
        "top_papers": top_papers,
        "top_exams": top_exams,
        "daily_activity": daily_activity,
        "category_breakdown": category_breakdown,
    }


@router.get("/papers")
def admin_list_papers(
    q: str = "",
    publication_status: str = "all",
    verification_status: str = "all",
    category: str = "",
    exam: str = "",
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    return search_papers(
        conn,
        q=q,
        category=category,
        exam=exam,
        publication_status=publication_status,
        verification_status=verification_status,
        page=page,
        per_page=per_page,
        include_all_statuses=True,
    )


@router.post("/upload")
async def upload_pdf(
    file: UploadFile = File(...),
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    raw = await file.read()
    ok, err, checksum = validate_pdf_bytes(raw, file.filename or "document.pdf")
    if not ok:
        raise HTTPException(status_code=400, detail=err)

    dup = conn.execute(
        """
        SELECT pf.file_name, p.title, p.slug
        FROM paper_files pf
        JOIN papers p ON p.id = pf.paper_id
        WHERE pf.checksum = ? AND p.deleted_at IS NULL
        """,
        (checksum,),
    ).fetchone()
    if dup:
        raise HTTPException(
            status_code=409,
            detail=f"Duplicate PDF detected (matches existing paper: '{dup['title']}').",
        )

    PDF_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    storage_key = f"{uuid.uuid4().hex}.pdf"
    (PDF_STORAGE_DIR / storage_key).write_bytes(raw)
    return {
        "storage_key": storage_key,
        "file_name": file.filename,
        "file_size": len(raw),
        "file_size_label": format_file_size(len(raw)),
        "checksum": checksum,
    }


@router.post("/papers", status_code=status.HTTP_201_CREATED)
def create_paper(
    payload: PaperCreatePayload,
    request: Request,
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    if payload.source_url and not is_safe_http_url(payload.source_url):
        raise HTTPException(
            status_code=400, detail="Source URL must start with http:// or https://"
        )
    if not payload.source_url and not payload.uploaded_file_token:
        raise HTTPException(
            status_code=400,
            detail="Provide either a direct official resource URL or upload a PDF file.",
        )

    paper_id = str(uuid.uuid4())
    slug = _unique_slug(conn, "papers", payload.title)
    pub_at = "datetime('now')" if payload.publication_status == "published" else "NULL"

    conn.execute(
        f"""
        INSERT INTO papers (
            id, title, slug, description, exam_id, year, stage, class_level, semester,
            paper_type, state_id, university_id, source_url, source_type, source_attribution,
            redistribution_allowed, verification_status, publication_status, uploaded_by, published_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, {pub_at})
        """,
        (
            paper_id,
            payload.title.strip(),
            slug,
            (payload.description or "").strip() or None,
            payload.exam_id or None,
            payload.year,
            (payload.stage or "").strip() or None,
            (payload.class_level or "").strip() or None,
            (payload.semester or "").strip() or None,
            payload.paper_type,
            payload.state_id or None,
            payload.university_id or None,
            (payload.source_url or "").strip() or None,
            payload.source_type,
            (payload.source_attribution or "").strip() or None,
            1 if payload.redistribution_allowed else 0,
            payload.verification_status,
            payload.publication_status,
            admin["id"],
        ),
    )

    for cid in payload.category_ids:
        conn.execute(
            "INSERT OR IGNORE INTO paper_categories (paper_id, category_id) VALUES (?, ?)",
            (paper_id, cid),
        )
    for sid in payload.subject_ids:
        conn.execute(
            "INSERT OR IGNORE INTO paper_subjects (paper_id, subject_id) VALUES (?, ?)",
            (paper_id, sid),
        )
    for lid in payload.language_ids:
        conn.execute(
            "INSERT OR IGNORE INTO paper_languages (paper_id, language_id) VALUES (?, ?)",
            (paper_id, lid),
        )

    primary_lang = payload.language_ids[0] if payload.language_ids else None
    if payload.uploaded_file_token or payload.source_url:
        conn.execute(
            """
            INSERT INTO paper_files (
                id, paper_id, storage_key, external_url, file_name, file_size,
                mime_type, checksum, language_id, is_primary
            ) VALUES (?, ?, ?, ?, ?, ?, 'application/pdf', ?, ?, 1)
            """,
            (
                str(uuid.uuid4()),
                paper_id,
                payload.uploaded_file_token or None,
                (payload.source_url or "").strip() or None,
                payload.uploaded_file_name or f"{slug}.pdf",
                payload.uploaded_file_size or 0,
                payload.uploaded_file_checksum or None,
                primary_lang,
            ),
        )

    sync_paper_fts(conn, paper_id)
    record_audit_log(
        conn,
        actor_id=admin["id"],
        actor_email=admin["email"],
        action="PAPER_CREATE",
        entity_type="paper",
        entity_id=paper_id,
        details=payload.title.strip(),
        ip_address=get_client_ip(request),
    )
    return {
        "message": "Question paper created successfully.",
        "paper": get_paper_detail(conn, paper_id, include_unpublished=True),
    }


@router.patch("/papers/{paper_id}")
def update_paper(
    paper_id: str,
    payload: PaperUpdatePayload,
    request: Request,
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    existing = conn.execute(
        "SELECT * FROM papers WHERE id = ? AND deleted_at IS NULL", (paper_id,)
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="Paper not found.")

    if payload.source_url and not is_safe_http_url(payload.source_url):
        raise HTTPException(status_code=400, detail="Invalid source URL.")

    fields: list[str] = []
    values: list[Any] = []
    scalar_map = {
        "title": payload.title.strip() if payload.title else None,
        "description": payload.description,
        "exam_id": payload.exam_id,
        "year": payload.year,
        "stage": payload.stage,
        "class_level": payload.class_level,
        "semester": payload.semester,
        "paper_type": payload.paper_type,
        "state_id": payload.state_id,
        "university_id": payload.university_id,
        "source_url": payload.source_url,
        "source_type": payload.source_type,
        "source_attribution": payload.source_attribution,
        "verification_status": payload.verification_status,
        "publication_status": payload.publication_status,
    }
    sent_fields = payload.model_dump(exclude_unset=True)
    for col, val in scalar_map.items():
        if col in sent_fields:
            fields.append(f"{col} = ?")
            values.append(val if val != "" else None)

    if payload.publication_status == "published" and not existing["published_at"]:
        fields.append("published_at = datetime('now')")
    fields.append("updated_at = datetime('now')")

    if fields:
        conn.execute(
            f"UPDATE papers SET {', '.join(fields)} WHERE id = ?",
            [*values, paper_id],
        )

    if payload.source_url is not None:
        conn.execute(
            "UPDATE paper_files SET external_url = ? WHERE paper_id = ? AND is_primary = 1",
            (payload.source_url.strip() or None, paper_id),
        )

    if payload.category_ids is not None:
        conn.execute("DELETE FROM paper_categories WHERE paper_id = ?", (paper_id,))
        for cid in payload.category_ids:
            conn.execute(
                "INSERT OR IGNORE INTO paper_categories (paper_id, category_id) VALUES (?, ?)",
                (paper_id, cid),
            )
    if payload.subject_ids is not None:
        conn.execute("DELETE FROM paper_subjects WHERE paper_id = ?", (paper_id,))
        for sid in payload.subject_ids:
            conn.execute(
                "INSERT OR IGNORE INTO paper_subjects (paper_id, subject_id) VALUES (?, ?)",
                (paper_id, sid),
            )
    if payload.language_ids is not None:
        conn.execute("DELETE FROM paper_languages WHERE paper_id = ?", (paper_id,))
        for lid in payload.language_ids:
            conn.execute(
                "INSERT OR IGNORE INTO paper_languages (paper_id, language_id) VALUES (?, ?)",
                (paper_id, lid),
            )

    sync_paper_fts(conn, paper_id)
    record_audit_log(
        conn,
        actor_id=admin["id"],
        actor_email=admin["email"],
        action="PAPER_UPDATE",
        entity_type="paper",
        entity_id=paper_id,
        details=f"Updated fields: {', '.join(sent_fields.keys())}",
        ip_address=get_client_ip(request),
    )
    return {
        "message": "Paper updated successfully.",
        "paper": get_paper_detail(conn, paper_id, include_unpublished=True),
    }


@router.delete("/papers/{paper_id}")
def delete_paper(
    paper_id: str,
    request: Request,
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    existing = conn.execute(
        "SELECT title FROM papers WHERE id = ? AND deleted_at IS NULL", (paper_id,)
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="Paper not found.")
    conn.execute(
        "UPDATE papers SET deleted_at = datetime('now'), publication_status = 'archived' WHERE id = ?",
        (paper_id,),
    )
    sync_paper_fts(conn, paper_id)
    record_audit_log(
        conn,
        actor_id=admin["id"],
        actor_email=admin["email"],
        action="PAPER_DELETE",
        entity_type="paper",
        entity_id=paper_id,
        details=existing["title"],
        ip_address=get_client_ip(request),
    )
    return {"message": "Paper archived and removed from public listings."}


@router.post("/bulk-upload")
async def bulk_upload(
    files: list[UploadFile] = File(default=[]),
    csv_metadata: str = Form(default=""),
    default_category_id: str = Form(default=""),
    default_exam_id: str = Form(default=""),
    default_language_id: str = Form(default=""),
    publication_status: str = Form(default="published"),
    request: Request = None,  # type: ignore[assignment]
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    """Process bulk PDF files and/or CSV metadata rows with checksum deduplication."""
    results: list[dict[str, Any]] = []
    created_count = 0

    csv_rows_by_file: dict[str, dict[str, str]] = {}
    standalone_csv_rows: list[dict[str, str]] = []
    if csv_metadata.strip():
        reader = csv.DictReader(io.StringIO(csv_metadata.strip()))
        for row in reader:
            norm = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            fname = norm.get("file_name", "").lower()
            if fname:
                csv_rows_by_file[fname] = norm
            else:
                standalone_csv_rows.append(norm)

    exams_by_name = {
        r["name"].lower(): r["id"]
        for r in conn.execute("SELECT id, name FROM exams WHERE deleted_at IS NULL").fetchall()
    }
    cats_by_name = {
        r["name"].lower(): r["id"]
        for r in conn.execute("SELECT id, name FROM categories WHERE deleted_at IS NULL").fetchall()
    }

    PDF_STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    for up in files:
        fname = up.filename or "paper.pdf"
        raw = await up.read()
        ok, err, checksum = validate_pdf_bytes(raw, fname)
        if not ok:
            results.append({"file": fname, "status": "error", "message": err})
            continue
        dup = conn.execute(
            "SELECT file_name FROM paper_files WHERE checksum = ?", (checksum,)
        ).fetchone()
        if dup:
            results.append(
                {
                    "file": fname,
                    "status": "duplicate",
                    "message": f"Skipped duplicate PDF (matches {dup['file_name']}).",
                }
            )
            continue

        meta = csv_rows_by_file.get(fname.lower(), {})
        title = meta.get("title") or fname.rsplit(".", 1)[0].replace("_", " ").replace("-", " ").title()
        try:
            year = int(meta.get("year") or 2025)
        except ValueError:
            year = 2025
        exam_id = exams_by_name.get(meta.get("exam", "").lower()) or default_exam_id or None
        cat_id = cats_by_name.get(meta.get("category", "").lower()) or default_category_id or None
        source_url = meta.get("source_url") or None

        storage_key = f"{uuid.uuid4().hex}.pdf"
        (PDF_STORAGE_DIR / storage_key).write_bytes(raw)
        paper_id = str(uuid.uuid4())
        slug = _unique_slug(conn, "papers", title)
        conn.execute(
            """
            INSERT INTO papers (
                id, title, slug, description, exam_id, year, stage, paper_type,
                source_url, source_type, verification_status, publication_status,
                uploaded_by, published_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'Question Paper', ?, 'Official Portal', 'verified', ?, ?, datetime('now'))
            """,
            (
                paper_id,
                title,
                slug,
                meta.get("description") or f"Bulk uploaded question paper ({fname}).",
                exam_id,
                year,
                meta.get("stage") or None,
                source_url,
                publication_status,
                admin["id"],
            ),
        )
        conn.execute(
            """
            INSERT INTO paper_files (
                id, paper_id, storage_key, external_url, file_name, file_size,
                mime_type, checksum, language_id, is_primary
            ) VALUES (?, ?, ?, ?, ?, ?, 'application/pdf', ?, ?, 1)
            """,
            (
                str(uuid.uuid4()),
                paper_id,
                storage_key,
                source_url,
                fname,
                len(raw),
                checksum,
                default_language_id or None,
            ),
        )
        if cat_id:
            conn.execute(
                "INSERT OR IGNORE INTO paper_categories (paper_id, category_id) VALUES (?, ?)",
                (paper_id, cat_id),
            )
        if default_language_id:
            conn.execute(
                "INSERT OR IGNORE INTO paper_languages (paper_id, language_id) VALUES (?, ?)",
                (paper_id, default_language_id),
            )
        sync_paper_fts(conn, paper_id)
        created_count += 1
        results.append({"file": fname, "status": "created", "paper_id": paper_id, "title": title})

    for row in standalone_csv_rows:
        title = row.get("title", "")
        src = row.get("source_url", "")
        if not title or not is_safe_http_url(src):
            results.append(
                {
                    "file": title or "CSV Row",
                    "status": "error",
                    "message": "CSV row requires valid title and http(s) source_url.",
                }
            )
            continue
        try:
            year = int(row.get("year") or 2025)
        except ValueError:
            year = 2025
        paper_id = str(uuid.uuid4())
        slug = _unique_slug(conn, "papers", title)
        exam_id = exams_by_name.get(row.get("exam", "").lower()) or default_exam_id or None
        cat_id = cats_by_name.get(row.get("category", "").lower()) or default_category_id or None
        conn.execute(
            """
            INSERT INTO papers (
                id, title, slug, description, exam_id, year, stage, paper_type,
                source_url, source_type, verification_status, publication_status,
                uploaded_by, published_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'Question Paper', ?, 'Official Portal', 'verified', ?, ?, datetime('now'))
            """,
            (
                paper_id,
                title,
                slug,
                row.get("description") or f"Imported via CSV for {title}.",
                exam_id,
                year,
                row.get("stage") or None,
                src,
                publication_status,
                admin["id"],
            ),
        )
        conn.execute(
            """
            INSERT INTO paper_files (
                id, paper_id, storage_key, external_url, file_name, file_size,
                mime_type, language_id, is_primary
            ) VALUES (?, ?, NULL, ?, ?, 0, 'application/pdf', ?, 1)
            """,
            (str(uuid.uuid4()), paper_id, src, f"{slug}.pdf", default_language_id or None),
        )
        if cat_id:
            conn.execute(
                "INSERT OR IGNORE INTO paper_categories (paper_id, category_id) VALUES (?, ?)",
                (paper_id, cat_id),
            )
        sync_paper_fts(conn, paper_id)
        created_count += 1
        results.append({"file": title, "status": "created", "paper_id": paper_id, "title": title})

    record_audit_log(
        conn,
        actor_id=admin["id"],
        actor_email=admin["email"],
        action="BULK_UPLOAD",
        entity_type="paper",
        details=f"Created {created_count} papers via bulk upload.",
        ip_address=get_client_ip(request) if request else None,
    )
    return {"created_count": created_count, "results": results}


# --- Taxonomy CRUD ---
@router.post("/categories", status_code=201)
def create_category(
    payload: CategoryPayload,
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    cid = str(uuid.uuid4())
    slug = _unique_slug(conn, "categories", payload.name)
    conn.execute(
        """
        INSERT INTO categories (id, name, slug, description, icon, display_order)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (cid, payload.name.strip(), slug, payload.description, payload.icon, payload.display_order),
    )
    return {"id": cid, "slug": slug, "message": "Category created."}


@router.delete("/categories/{category_id}")
def delete_category(
    category_id: str,
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    conn.execute(
        "UPDATE categories SET deleted_at = datetime('now') WHERE id = ?",
        (category_id,),
    )
    return {"message": "Category removed."}


@router.post("/exams", status_code=201)
def create_exam(
    payload: ExamPayload,
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    eid = str(uuid.uuid4())
    slug = _unique_slug(conn, "exams", payload.name)
    conn.execute(
        """
        INSERT INTO exams (
            id, name, slug, short_name, category_id, state_id, conducting_body,
            level, description, official_website, is_popular
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            eid,
            payload.name.strip(),
            slug,
            payload.short_name,
            payload.category_id or None,
            payload.state_id or None,
            payload.conducting_body,
            payload.level,
            payload.description,
            payload.official_website,
            1 if payload.is_popular else 0,
        ),
    )
    return {"id": eid, "slug": slug, "message": "Exam created."}


@router.delete("/exams/{exam_id}")
def delete_exam(
    exam_id: str,
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    conn.execute("UPDATE exams SET deleted_at = datetime('now') WHERE id = ?", (exam_id,))
    return {"message": "Exam removed."}


@router.post("/subjects", status_code=201)
def create_subject(
    payload: SubjectPayload,
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    sid = str(uuid.uuid4())
    slug = _unique_slug(conn, "subjects", payload.name)
    conn.execute(
        "INSERT INTO subjects (id, name, slug, description) VALUES (?, ?, ?, ?)",
        (sid, payload.name.strip(), slug, payload.description),
    )
    return {"id": sid, "slug": slug, "message": "Subject created."}


@router.delete("/subjects/{subject_id}")
def delete_subject(
    subject_id: str,
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    conn.execute("UPDATE subjects SET deleted_at = datetime('now') WHERE id = ?", (subject_id,))
    return {"message": "Subject removed."}


@router.post("/states", status_code=201)
def create_state(
    payload: StatePayload,
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    sid = str(uuid.uuid4())
    slug = _unique_slug(conn, "states", payload.name)
    conn.execute(
        """
        INSERT INTO states (id, name, slug, code, type, capital, featured_exam)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            sid,
            payload.name.strip(),
            slug,
            payload.code.upper().strip(),
            payload.type,
            payload.capital,
            payload.featured_exam,
        ),
    )
    return {"id": sid, "slug": slug, "message": "State/UT added."}


@router.post("/universities", status_code=201)
def create_university(
    payload: UniversityPayload,
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    uid = str(uuid.uuid4())
    slug = _unique_slug(conn, "universities", payload.name)
    conn.execute(
        """
        INSERT INTO universities (
            id, name, slug, short_name, university_type, state_id, city, official_website, description
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            uid,
            payload.name.strip(),
            slug,
            payload.short_name,
            payload.university_type,
            payload.state_id or None,
            payload.city,
            payload.official_website,
            payload.description,
        ),
    )
    return {"id": uid, "slug": slug, "message": "University added."}


@router.delete("/universities/{university_id}")
def delete_university(
    university_id: str,
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    conn.execute(
        "UPDATE universities SET deleted_at = datetime('now') WHERE id = ?",
        (university_id,),
    )
    return {"message": "University removed."}


# --- Users, Submissions, Reports, Settings ---
@router.get("/users")
def list_users(
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        """
        SELECT u.id, u.full_name, u.email, u.is_active, u.target_exam,
               u.last_login_at, u.created_at, r.name AS role
        FROM users u
        JOIN roles r ON r.id = u.role_id
        WHERE u.deleted_at IS NULL
        ORDER BY u.created_at DESC
        """
    ).fetchall()
    return {"users": [dict(r) for r in rows]}


@router.patch("/users/{user_id}")
def update_user(
    user_id: str,
    payload: UserUpdatePayload,
    super_admin: dict[str, Any] = Depends(require_super_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    target = conn.execute(
        "SELECT id, email FROM users WHERE id = ? AND deleted_at IS NULL", (user_id,)
    ).fetchone()
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")

    if payload.role is not None:
        role_row = conn.execute(
            "SELECT id FROM roles WHERE name = ?", (payload.role,)
        ).fetchone()
        if not role_row:
            raise HTTPException(status_code=400, detail="Invalid role.")
        conn.execute(
            "UPDATE users SET role_id = ?, updated_at = datetime('now') WHERE id = ?",
            (role_row["id"], user_id),
        )
    if payload.is_active is not None:
        conn.execute(
            "UPDATE users SET is_active = ?, updated_at = datetime('now') WHERE id = ?",
            (1 if payload.is_active else 0, user_id),
        )

    record_audit_log(
        conn,
        actor_id=super_admin["id"],
        actor_email=super_admin["email"],
        action="USER_UPDATE",
        entity_type="user",
        entity_id=user_id,
        details=f"role={payload.role}, active={payload.is_active}",
    )
    return {"message": "User updated."}


@router.get("/submissions")
def list_submissions(
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        "SELECT * FROM submissions ORDER BY created_at DESC"
    ).fetchall()
    return {"submissions": [dict(r) for r in rows]}


@router.post("/submissions/{submission_id}/approve")
def approve_submission(
    submission_id: str,
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    sub = conn.execute(
        "SELECT * FROM submissions WHERE id = ?", (submission_id,)
    ).fetchone()
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found.")
    if sub["status"] == "approved":
        raise HTTPException(status_code=400, detail="Submission already approved.")

    exam_row = conn.execute(
        "SELECT id FROM exams WHERE LOWER(name) = LOWER(?) AND deleted_at IS NULL",
        (sub["exam_name"],),
    ).fetchone()
    paper_id = str(uuid.uuid4())
    slug = _unique_slug(conn, "papers", sub["title"])
    conn.execute(
        """
        INSERT INTO papers (
            id, title, slug, description, exam_id, year, paper_type,
            source_url, source_type, source_attribution, verification_status,
            publication_status, uploaded_by, published_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'Question Paper', ?, 'Verified Submission', ?, 'verified', 'published', ?, datetime('now'))
        """,
        (
            paper_id,
            sub["title"],
            slug,
            sub["notes"] or f"Community-submitted question paper for {sub['exam_name']}.",
            exam_row["id"] if exam_row else None,
            sub["year"],
            sub["source_url"],
            f"Submitted by {sub['submitter_name'] or 'Student'}",
            admin["id"],
        ),
    )
    if sub["source_url"] or sub["file_path"]:
        conn.execute(
            """
            INSERT INTO paper_files (
                id, paper_id, storage_key, external_url, file_name, file_size, mime_type, is_primary
            ) VALUES (?, ?, NULL, ?, ?, ?, 'application/pdf', 1)
            """,
            (
                str(uuid.uuid4()),
                paper_id,
                sub["source_url"],
                sub["file_name"] or f"{slug}.pdf",
                sub["file_size"] or 0,
            ),
        )
    sync_paper_fts(conn, paper_id)
    conn.execute(
        """
        UPDATE submissions
        SET status = 'approved', reviewed_by = ?, created_paper_id = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (admin["id"], paper_id, submission_id),
    )
    record_audit_log(
        conn,
        actor_id=admin["id"],
        actor_email=admin["email"],
        action="SUBMISSION_APPROVE",
        entity_type="submission",
        entity_id=submission_id,
        details=f"Published as paper {paper_id}",
    )
    return {"message": "Submission approved and published.", "paper_id": paper_id}


@router.post("/submissions/{submission_id}/reject")
def reject_submission(
    submission_id: str,
    notes: str = "",
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    conn.execute(
        """
        UPDATE submissions
        SET status = 'rejected', reviewed_by = ?, review_notes = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (admin["id"], notes or "Did not meet verification criteria.", submission_id),
    )
    return {"message": "Submission rejected."}


@router.get("/reports")
def list_reports(
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        """
        SELECT r.*, p.title AS paper_title, p.slug AS paper_slug
        FROM reports r
        LEFT JOIN papers p ON p.id = r.paper_id
        ORDER BY r.created_at DESC
        """
    ).fetchall()
    return {"reports": [dict(r) for r in rows]}


@router.patch("/reports/{report_id}")
def update_report(
    report_id: str,
    payload: ReportUpdatePayload,
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    conn.execute(
        """
        UPDATE reports
        SET status = ?, resolution_notes = ?, resolved_by = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (payload.status, payload.resolution_notes, admin["id"], report_id),
    )
    return {"message": "Report updated."}


@router.get("/settings")
def get_settings(
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute("SELECT * FROM platform_settings ORDER BY key").fetchall()
    return {"settings": [dict(r) for r in rows]}


@router.patch("/settings")
def update_settings(
    payload: SettingsUpdatePayload,
    super_admin: dict[str, Any] = Depends(require_super_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    for k, v in payload.settings.items():
        conn.execute(
            """
            INSERT INTO platform_settings (key, value, updated_at)
            VALUES (?, ?, datetime('now'))
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = datetime('now')
            """,
            (k.strip(), str(v).strip()),
        )
    record_audit_log(
        conn,
        actor_id=super_admin["id"],
        actor_email=super_admin["email"],
        action="SETTINGS_UPDATE",
        entity_type="settings",
        details=", ".join(payload.settings.keys()),
    )
    return {"message": "Platform settings saved."}


@router.get("/audit-logs")
def get_audit_logs(
    admin: dict[str, Any] = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        "SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT 100"
    ).fetchall()
    return {"audit_logs": [dict(r) for r in rows]}
