"""Admin Dashboard HTML routes (14 protected admin views)."""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.deps import get_current_user_optional, get_db
from app.core.templates import base_context, templates
from app.services.papers_service import (
    get_categories_with_counts,
    get_exams_with_counts,
    get_filter_options,
    get_paper_detail,
    get_states_with_counts,
    get_universities_with_counts,
)

router = APIRouter(prefix="/admin", tags=["Admin Pages"])


def _guard_admin(
    request: Request, user: dict[str, Any] | None
) -> RedirectResponse | None:
    if not user:
        return RedirectResponse(url=f"/login?next={request.url.path}", status_code=302)
    if user["role"] not in ("ADMIN", "SUPER_ADMIN"):
        raise HTTPException(
            status_code=403,
            detail="Administrator privileges are required to access this page.",
        )
    return None


@router.get("", response_class=HTMLResponse)
def admin_dashboard(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
):
    redir = _guard_admin(request, user)
    if redir:
        return redir
    return templates.TemplateResponse(
        request,
        "admin/dashboard.html",
        base_context(
            request,
            user=user,
            active_nav="dashboard",
            title="Admin Dashboard – Question Bank India",
        ),
    )


@router.get("/papers", response_class=HTMLResponse)
def admin_papers(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    redir = _guard_admin(request, user)
    if redir:
        return redir
    return templates.TemplateResponse(
        request,
        "admin/papers.html",
        base_context(
            request,
            user=user,
            active_nav="papers",
            title="Manage Question Papers – Admin",
            filters=get_filter_options(conn),
        ),
    )


@router.get("/papers/upload", response_class=HTMLResponse)
def admin_paper_upload(
    request: Request,
    edit: str = "",
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    redir = _guard_admin(request, user)
    if redir:
        return redir
    editing_paper = (
        get_paper_detail(conn, edit, include_unpublished=True) if edit else None
    )
    return templates.TemplateResponse(
        request,
        "admin/paper_upload.html",
        base_context(
            request,
            user=user,
            active_nav="upload",
            title=("Edit Paper" if editing_paper else "Add New Paper") + " – Admin",
            filters=get_filter_options(conn),
            editing_paper=editing_paper,
        ),
    )


@router.get("/bulk-upload", response_class=HTMLResponse)
def admin_bulk_upload(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    redir = _guard_admin(request, user)
    if redir:
        return redir
    return templates.TemplateResponse(
        request,
        "admin/bulk_upload.html",
        base_context(
            request,
            user=user,
            active_nav="bulk-upload",
            title="Bulk PDF Upload – Admin",
            filters=get_filter_options(conn),
        ),
    )


@router.get("/categories", response_class=HTMLResponse)
def admin_categories(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    redir = _guard_admin(request, user)
    if redir:
        return redir
    return templates.TemplateResponse(
        request,
        "admin/taxonomy.html",
        base_context(
            request,
            user=user,
            active_nav="categories",
            title="Manage Categories – Admin",
            entity="categories",
            entity_title="Categories",
            items=get_categories_with_counts(conn),
            filters=get_filter_options(conn),
        ),
    )


@router.get("/exams", response_class=HTMLResponse)
def admin_exams(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    redir = _guard_admin(request, user)
    if redir:
        return redir
    return templates.TemplateResponse(
        request,
        "admin/taxonomy.html",
        base_context(
            request,
            user=user,
            active_nav="exams",
            title="Manage Examinations – Admin",
            entity="exams",
            entity_title="Examinations",
            items=get_exams_with_counts(conn),
            filters=get_filter_options(conn),
        ),
    )


@router.get("/subjects", response_class=HTMLResponse)
def admin_subjects(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    redir = _guard_admin(request, user)
    if redir:
        return redir
    rows = [
        dict(r)
        for r in conn.execute(
            """
            SELECT s.*, COUNT(ps.paper_id) AS paper_count
            FROM subjects s
            LEFT JOIN paper_subjects ps ON ps.subject_id = s.id
            WHERE s.deleted_at IS NULL
            GROUP BY s.id ORDER BY s.name
            """
        ).fetchall()
    ]
    return templates.TemplateResponse(
        request,
        "admin/taxonomy.html",
        base_context(
            request,
            user=user,
            active_nav="subjects",
            title="Manage Subjects – Admin",
            entity="subjects",
            entity_title="Subjects",
            items=rows,
            filters=get_filter_options(conn),
        ),
    )


@router.get("/states", response_class=HTMLResponse)
def admin_states(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    redir = _guard_admin(request, user)
    if redir:
        return redir
    return templates.TemplateResponse(
        request,
        "admin/taxonomy.html",
        base_context(
            request,
            user=user,
            active_nav="states",
            title="Manage States & UTs – Admin",
            entity="states",
            entity_title="States & Union Territories",
            items=get_states_with_counts(conn),
            filters=get_filter_options(conn),
        ),
    )


@router.get("/universities", response_class=HTMLResponse)
def admin_universities(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    redir = _guard_admin(request, user)
    if redir:
        return redir
    return templates.TemplateResponse(
        request,
        "admin/taxonomy.html",
        base_context(
            request,
            user=user,
            active_nav="universities",
            title="Manage Universities – Admin",
            entity="universities",
            entity_title="Universities",
            items=get_universities_with_counts(conn),
            filters=get_filter_options(conn),
        ),
    )


@router.get("/users", response_class=HTMLResponse)
def admin_users(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
):
    redir = _guard_admin(request, user)
    if redir:
        return redir
    return templates.TemplateResponse(
        request,
        "admin/users.html",
        base_context(
            request,
            user=user,
            active_nav="users",
            title="Manage Users – Admin",
        ),
    )


@router.get("/submissions", response_class=HTMLResponse)
def admin_submissions(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
):
    redir = _guard_admin(request, user)
    if redir:
        return redir
    return templates.TemplateResponse(
        request,
        "admin/submissions.html",
        base_context(
            request,
            user=user,
            active_nav="submissions",
            title="Manage Submissions – Admin",
        ),
    )


@router.get("/analytics", response_class=HTMLResponse)
def admin_analytics(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
):
    redir = _guard_admin(request, user)
    if redir:
        return redir
    return templates.TemplateResponse(
        request,
        "admin/analytics.html",
        base_context(
            request,
            user=user,
            active_nav="analytics",
            title="Platform Analytics – Admin",
        ),
    )


@router.get("/reports", response_class=HTMLResponse)
def admin_reports(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
):
    redir = _guard_admin(request, user)
    if redir:
        return redir
    return templates.TemplateResponse(
        request,
        "admin/reports.html",
        base_context(
            request,
            user=user,
            active_nav="reports",
            title="Manage Reports & Takedowns – Admin",
        ),
    )


@router.get("/settings", response_class=HTMLResponse)
def admin_settings(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
):
    redir = _guard_admin(request, user)
    if redir:
        return redir
    return templates.TemplateResponse(
        request,
        "admin/settings.html",
        base_context(
            request,
            user=user,
            active_nav="settings",
            title="Platform Settings & Audit Logs – Admin",
        ),
    )
