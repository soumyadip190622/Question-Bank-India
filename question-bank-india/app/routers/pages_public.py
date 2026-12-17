"""Public HTML routes, auth pages, student dashboard, and SEO sitemap/robots."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.config import settings
from app.core.deps import get_current_user_optional, get_db
from app.core.templates import base_context, templates
from app.services.papers_service import (
    get_categories_with_counts,
    get_exams_with_counts,
    get_filter_options,
    get_paper_detail,
    get_related_papers,
    get_states_with_counts,
    get_universities_with_counts,
    hydrate_papers,
    search_papers,
)

router = APIRouter(tags=["Public Pages"])


@router.get("/", response_class=HTMLResponse)
def homepage(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    categories = get_categories_with_counts(conn)
    popular_exams = get_exams_with_counts(conn, popular_only=True)[:14]
    states = get_states_with_counts(conn)
    universities = get_universities_with_counts(conn)[:8]
    latest_result = search_papers(conn, sort="latest", page=1, per_page=6)
    total_papers = conn.execute(
        "SELECT COUNT(*) AS cnt FROM papers WHERE deleted_at IS NULL AND publication_status = 'published'"
    ).fetchone()["cnt"]
    total_exams = conn.execute(
        "SELECT COUNT(*) AS cnt FROM exams WHERE deleted_at IS NULL AND is_active = 1"
    ).fetchone()["cnt"]

    return templates.TemplateResponse(
        request,
        "public/home.html",
        base_context(
            request,
            user=user,
            active_nav="home",
            categories=categories,
            popular_exams=popular_exams,
            states=states,
            universities=universities,
            latest_papers=latest_result["items"],
            total_papers=total_papers,
            total_exams=total_exams,
        ),
    )


@router.get("/exams", response_class=HTMLResponse)
def all_exams(
    request: Request,
    category: str = "",
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    exams = get_exams_with_counts(conn)
    if category:
        exams = [e for e in exams if e.get("category_slug") == category]
    categories = get_categories_with_counts(conn)
    return templates.TemplateResponse(
        request,
        "public/exams.html",
        base_context(
            request,
            user=user,
            active_nav="exams",
            title="All Examinations – Question Bank India",
            description="Browse previous-year question papers for UPSC, SSC, JEE, NEET, GATE, CBSE, State PSC and University examinations.",
            exams=exams,
            categories=categories,
            selected_category=category,
        ),
    )


@router.get("/categories", response_class=HTMLResponse)
def all_categories(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    categories = get_categories_with_counts(conn)
    return templates.TemplateResponse(
        request,
        "public/categories.html",
        base_context(
            request,
            user=user,
            active_nav="categories",
            title="Exam Categories – Question Bank India",
            description="Explore Competitive, School Board, Undergraduate, Postgraduate, State Government and University exam question papers.",
            categories=categories,
        ),
    )


@router.get("/category/{slug}", response_class=HTMLResponse)
def category_detail(
    slug: str,
    request: Request,
    page: int = Query(default=1, ge=1),
    sort: str = "latest",
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    cat = conn.execute(
        "SELECT * FROM categories WHERE slug = ? AND deleted_at IS NULL", (slug,)
    ).fetchone()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    cat_dict = dict(cat)
    exams = [
        e for e in get_exams_with_counts(conn) if e.get("category_id") == cat_dict["id"]
    ]
    papers_res = search_papers(conn, category=slug, sort=sort, page=page, per_page=12)
    return templates.TemplateResponse(
        request,
        "public/category_detail.html",
        base_context(
            request,
            user=user,
            active_nav="categories",
            title=f"{cat_dict['name']} Question Papers – Question Bank India",
            description=cat_dict.get("description") or f"Download {cat_dict['name']} previous-year question papers.",
            category=cat_dict,
            exams=exams,
            results=papers_res,
            sort=sort,
        ),
    )


def _render_exam_page(
    slug: str,
    year: int | None,
    request: Request,
    page: int,
    sort: str,
    user: dict[str, Any] | None,
    conn: sqlite3.Connection,
):
    exam = conn.execute(
        """
        SELECT e.*, c.name AS category_name, c.slug AS category_slug,
               s.name AS state_name, s.slug AS state_slug
        FROM exams e
        LEFT JOIN categories c ON c.id = e.category_id
        LEFT JOIN states s ON s.id = e.state_id
        WHERE e.slug = ? AND e.deleted_at IS NULL
        """,
        (slug,),
    ).fetchone()
    if not exam:
        raise HTTPException(status_code=404, detail="Examination not found.")
    exam_dict = dict(exam)
    years = [
        r["year"]
        for r in conn.execute(
            """
            SELECT DISTINCT year FROM papers
            WHERE exam_id = ? AND deleted_at IS NULL AND publication_status = 'published'
            ORDER BY year DESC
            """,
            (exam_dict["id"],),
        ).fetchall()
    ]
    results = search_papers(
        conn,
        exam=slug,
        year=str(year) if year else "",
        sort=sort,
        page=page,
        per_page=12,
    )
    year_suffix = f" ({year})" if year else ""
    return templates.TemplateResponse(
        request,
        "public/exam_detail.html",
        base_context(
            request,
            user=user,
            active_nav="exams",
            title=f"{exam_dict['name']}{year_suffix} Question Papers – Question Bank India",
            description=exam_dict.get("description")
            or f"Download {exam_dict['name']} previous-year question papers.",
            exam=exam_dict,
            years=years,
            selected_year=year,
            results=results,
            sort=sort,
        ),
    )


@router.get("/exam/{slug}", response_class=HTMLResponse)
def exam_detail(
    slug: str,
    request: Request,
    year: int | None = None,
    page: int = Query(default=1, ge=1),
    sort: str = "latest",
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    return _render_exam_page(slug, year, request, page, sort, user, conn)


@router.get("/exam/{slug}/{year}", response_class=HTMLResponse)
def exam_detail_year(
    slug: str,
    year: int,
    request: Request,
    page: int = Query(default=1, ge=1),
    sort: str = "latest",
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    return _render_exam_page(slug, year, request, page, sort, user, conn)


def _render_search_view(
    request: Request,
    template_name: str,
    active_nav: str,
    title: str,
    page_heading: str,
    page_subheading: str,
    q: str,
    category: str,
    exam: str,
    year: str,
    state: str,
    subject: str,
    language: str,
    class_level: str,
    semester: str,
    stage: str,
    paper_type: str,
    university: str,
    pdf_only: str,
    verification_status: str,
    sort: str,
    page: int,
    user: dict[str, Any] | None,
    conn: sqlite3.Connection,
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
        per_page=12,
    )
    filters = get_filter_options(conn)
    active_filters = {
        "q": q,
        "category": category,
        "exam": exam,
        "year": year,
        "state": state,
        "subject": subject,
        "language": language,
        "class": class_level,
        "semester": semester,
        "stage": stage,
        "paper_type": paper_type,
        "university": university,
        "pdf_only": pdf_only,
        "verification_status": verification_status,
        "sort": sort,
    }
    return templates.TemplateResponse(
        request,
        template_name,
        base_context(
            request,
            user=user,
            active_nav=active_nav,
            title=title,
            description=page_subheading,
            page_heading=page_heading,
            page_subheading=page_subheading,
            results=results,
            filters=filters,
            active_filters=active_filters,
        ),
    )


@router.get("/papers", response_class=HTMLResponse)
def all_papers(
    request: Request,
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
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    return _render_search_view(
        request,
        "public/search.html",
        "papers",
        "All Question Papers – Question Bank India",
        "All Question Papers",
        "Filter and explore verified previous-year question papers across Indian exams, boards and universities.",
        q,
        category,
        exam,
        year,
        state,
        subject,
        language,
        class_level,
        semester,
        stage,
        paper_type,
        university,
        pdf_only,
        verification_status,
        sort,
        page,
        user,
        conn,
    )


@router.get("/search", response_class=HTMLResponse)
def search_page(
    request: Request,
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
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    heading = f'Search Results for "{q}"' if q else "Search Question Papers"
    return _render_search_view(
        request,
        "public/search.html",
        "papers",
        f"{heading} – Question Bank India",
        heading,
        "Combine exam, year, subject, state, university and language filters for exact paper matches.",
        q,
        category,
        exam,
        year,
        state,
        subject,
        language,
        class_level,
        semester,
        stage,
        paper_type,
        university,
        pdf_only,
        verification_status,
        sort,
        page,
        user,
        conn,
    )


@router.get("/paper/{slug}", response_class=HTMLResponse)
def paper_detail(
    slug: str,
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    paper = get_paper_detail(conn, slug)
    if not paper:
        raise HTTPException(status_code=404, detail="Question paper not found.")

    same_exam, prev_years = get_related_papers(conn, paper)
    is_bookmarked = False
    if user:
        bm = conn.execute(
            "SELECT 1 FROM bookmarks WHERE user_id = ? AND paper_id = ?",
            (user["id"], paper["id"]),
        ).fetchone()
        is_bookmarked = bool(bm)

    structured_data = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "DigitalDocument",
            "name": paper["title"],
            "description": paper.get("description") or paper["title"],
            "datePublished": str(paper["year"]),
            "url": f"{settings.SITE_URL}/paper/{paper['slug']}",
            "publisher": {
                "@type": "Organization",
                "name": paper.get("source_attribution") or "Question Bank India",
            },
        }
    )

    return templates.TemplateResponse(
        request,
        "public/paper_detail.html",
        base_context(
            request,
            user=user,
            active_nav="papers",
            title=f"{paper['title']} – Question Bank India",
            description=paper.get("description")
            or f"Download and preview {paper['title']} question paper.",
            paper=paper,
            same_exam=same_exam,
            prev_years=prev_years,
            is_bookmarked=is_bookmarked,
            structured_data=structured_data,
        ),
    )


@router.get("/paper/{slug}/preview", response_class=HTMLResponse)
def paper_preview(
    slug: str,
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    paper = get_paper_detail(conn, slug)
    if not paper:
        raise HTTPException(status_code=404, detail="Question paper not found.")

    return templates.TemplateResponse(
        request,
        "public/paper_preview.html",
        base_context(
            request,
            user=user,
            active_nav="papers",
            title=f"Preview: {paper['title']} – Question Bank India",
            description=f"Online PDF viewer for {paper['title']}.",
            paper=paper,
        ),
    )


@router.get("/states", response_class=HTMLResponse)
def states_page(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    all_states = get_states_with_counts(conn)
    states_only = [s for s in all_states if s["type"] == "State"]
    uts_only = [s for s in all_states if s["type"] != "State"]
    return templates.TemplateResponse(
        request,
        "public/states.html",
        base_context(
            request,
            user=user,
            active_nav="states",
            title="State-wise & UT Question Papers – Question Bank India",
            description="Browse previous-year question papers across all 28 Indian states and 8 Union Territories.",
            states_list=states_only,
            uts_list=uts_only,
        ),
    )


@router.get("/state/{slug}", response_class=HTMLResponse)
def state_detail(
    slug: str,
    request: Request,
    page: int = Query(default=1, ge=1),
    sort: str = "latest",
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    st = conn.execute("SELECT * FROM states WHERE slug = ?", (slug,)).fetchone()
    if not st:
        raise HTTPException(status_code=404, detail="State or UT not found.")
    st_dict = dict(st)
    results = search_papers(conn, state=slug, sort=sort, page=page, per_page=12)
    state_exams = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM exams WHERE state_id = ? AND deleted_at IS NULL",
            (st_dict["id"],),
        ).fetchall()
    ]
    return templates.TemplateResponse(
        request,
        "public/state_detail.html",
        base_context(
            request,
            user=user,
            active_nav="states",
            title=f"{st_dict['name']} Question Papers – Question Bank India",
            description=st_dict.get("description")
            or f"State PSC, board and university question papers for {st_dict['name']}.",
            state=st_dict,
            state_exams=state_exams,
            results=results,
            sort=sort,
        ),
    )


@router.get("/ug", response_class=HTMLResponse)
def ug_papers(
    request: Request,
    page: int = Query(default=1, ge=1),
    sort: str = "latest",
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    exams = [
        e
        for e in get_exams_with_counts(conn)
        if e.get("category_slug") == "undergraduate-entrance"
    ]
    results = search_papers(
        conn, category="undergraduate-entrance", sort=sort, page=page, per_page=12
    )
    return templates.TemplateResponse(
        request,
        "public/level_hub.html",
        base_context(
            request,
            user=user,
            active_nav="ugpg",
            title="Undergraduate (UG) Entrance & Semester Papers – Question Bank India",
            description="JEE Main, JEE Advanced, NEET UG, CUET UG, CLAT and University UG question papers.",
            hub_title="Undergraduate (UG) Question Papers",
            hub_badge="UNDERGRADUATE HUB",
            hub_subtitle="Engineering, medical, law and central university undergraduate entrance and semester papers.",
            exams=exams,
            results=results,
            sort=sort,
            other_hub_label="Explore Postgraduate (PG) Papers",
            other_hub_url="/pg",
        ),
    )


@router.get("/pg", response_class=HTMLResponse)
def pg_papers(
    request: Request,
    page: int = Query(default=1, ge=1),
    sort: str = "latest",
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    exams = [
        e
        for e in get_exams_with_counts(conn)
        if e.get("category_slug") == "postgraduate-entrance"
    ]
    results = search_papers(
        conn, category="postgraduate-entrance", sort=sort, page=page, per_page=12
    )
    return templates.TemplateResponse(
        request,
        "public/level_hub.html",
        base_context(
            request,
            user=user,
            active_nav="ugpg",
            title="Postgraduate (PG) Entrance & Semester Papers – Question Bank India",
            description="GATE, CUET PG, CAT, UGC NET and University PG question papers.",
            hub_title="Postgraduate (PG) Question Papers",
            hub_badge="POSTGRADUATE HUB",
            hub_subtitle="GATE, UGC NET, CUET PG, CAT and university master's degree question papers.",
            exams=exams,
            results=results,
            sort=sort,
            other_hub_label="Explore Undergraduate (UG) Papers",
            other_hub_url="/ug",
        ),
    )


@router.get("/universities", response_class=HTMLResponse)
def universities_page(
    request: Request,
    type: str = "",
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    all_univs = get_universities_with_counts(conn)
    if type:
        all_univs = [
            u for u in all_univs if u["university_type"].lower() == type.lower()
        ]
    return templates.TemplateResponse(
        request,
        "public/universities.html",
        base_context(
            request,
            user=user,
            active_nav="universities",
            title="Indian Universities Question Paper Archive – Question Bank India",
            description="Central, State, Private and Deemed university semester and annual examination papers.",
            universities=all_univs,
            selected_type=type,
        ),
    )


@router.get("/university/{slug}", response_class=HTMLResponse)
def university_detail(
    slug: str,
    request: Request,
    page: int = Query(default=1, ge=1),
    sort: str = "latest",
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    univ = conn.execute(
        """
        SELECT u.*, s.name AS state_name, s.slug AS state_slug
        FROM universities u
        LEFT JOIN states s ON s.id = u.state_id
        WHERE u.slug = ? AND u.deleted_at IS NULL
        """,
        (slug,),
    ).fetchone()
    if not univ:
        raise HTTPException(status_code=404, detail="University not found.")
    univ_dict = dict(univ)
    results = search_papers(conn, university=slug, sort=sort, page=page, per_page=12)
    return templates.TemplateResponse(
        request,
        "public/university_detail.html",
        base_context(
            request,
            user=user,
            active_nav="universities",
            title=f"{univ_dict['name']} Question Papers – Question Bank India",
            description=univ_dict.get("description")
            or f"Semester & annual papers for {univ_dict['name']}.",
            university=univ_dict,
            results=results,
            sort=sort,
        ),
    )


@router.get("/about", response_class=HTMLResponse)
def about_page(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
):
    return templates.TemplateResponse(
        request,
        "public/static_info.html",
        base_context(
            request,
            user=user,
            title="About Us – Question Bank India",
            description="Learn about Question Bank India's mission to make previous-year question papers accessible across India.",
            page_section="about",
        ),
    )


@router.get("/contact", response_class=HTMLResponse)
def contact_page(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
):
    return templates.TemplateResponse(
        request,
        "public/contact.html",
        base_context(
            request,
            user=user,
            title="Contact Us & Takedown Requests – Question Bank India",
            description="Contact Question Bank India for support, partnership inquiries or copyright takedown notices.",
        ),
    )


@router.get("/privacy-policy", response_class=HTMLResponse)
def privacy_page(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
):
    return templates.TemplateResponse(
        request,
        "public/static_info.html",
        base_context(
            request,
            user=user,
            title="Privacy Policy – Question Bank India",
            description="Privacy Policy for Question Bank India.",
            page_section="privacy",
        ),
    )


@router.get("/terms", response_class=HTMLResponse)
def terms_page(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
):
    return templates.TemplateResponse(
        request,
        "public/static_info.html",
        base_context(
            request,
            user=user,
            title="Terms and Conditions – Question Bank India",
            description="Terms of Use and Copyright Policy for Question Bank India.",
            page_section="terms",
        ),
    )


# --- Auth & Student Dashboard ---
@router.get("/login", response_class=HTMLResponse)
def login_page(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
):
    if user:
        target = "/admin" if user["role"] in ("ADMIN", "SUPER_ADMIN") else "/dashboard"
        return RedirectResponse(url=target, status_code=302)
    return templates.TemplateResponse(
        request,
        "auth/login.html",
        base_context(
            request,
            title="Login – Question Bank India",
            description="Sign in to access bookmarks, download history and submissions on Question Bank India.",
        ),
    )


@router.get("/register", response_class=HTMLResponse)
def register_page(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    if user:
        return RedirectResponse(url="/dashboard", status_code=302)
    states = get_states_with_counts(conn)
    return templates.TemplateResponse(
        request,
        "auth/register.html",
        base_context(
            request,
            title="Create Student Account – Question Bank India",
            description="Register on Question Bank India to bookmark papers and track your exam preparation.",
            states=states,
        ),
    )


@router.get("/forgot-password", response_class=HTMLResponse)
def forgot_password_page(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
):
    return templates.TemplateResponse(
        request,
        "auth/forgot_password.html",
        base_context(
            request,
            user=user,
            title="Reset Password – Question Bank India",
            description="Reset your Question Bank India account password.",
        ),
    )


@router.get("/dashboard", response_class=HTMLResponse)
def student_dashboard(
    request: Request,
    user: dict[str, Any] | None = Depends(get_current_user_optional),
    conn: sqlite3.Connection = Depends(get_db),
):
    if not user:
        return RedirectResponse(url="/login?next=/dashboard", status_code=302)

    bm_rows = conn.execute(
        """
        SELECT p.*, e.name AS exam_name, e.slug AS exam_slug,
               s.name AS state_name, s.slug AS state_slug,
               u.name AS university_name, u.slug AS university_slug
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
    bookmarks = hydrate_papers(conn, bm_rows)

    downloads = [
        dict(r)
        for r in conn.execute(
            """
            SELECT dl.action_type, dl.created_at, p.title, p.slug, p.year, e.name AS exam_name
            FROM download_logs dl
            JOIN papers p ON p.id = dl.paper_id
            LEFT JOIN exams e ON e.id = p.exam_id
            WHERE dl.user_id = ? AND p.deleted_at IS NULL
            ORDER BY dl.created_at DESC LIMIT 20
            """,
            (user["id"],),
        ).fetchall()
    ]
    submissions = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM submissions WHERE user_id = ? ORDER BY created_at DESC",
            (user["id"],),
        ).fetchall()
    ]
    states = get_states_with_counts(conn)
    return templates.TemplateResponse(
        request,
        "auth/dashboard.html",
        base_context(
            request,
            user=user,
            title="Student Dashboard – Question Bank India",
            description="Your bookmarked question papers, download history, submissions and profile settings.",
            bookmarks=bookmarks,
            downloads=downloads,
            submissions=submissions,
            states=states,
        ),
    )


# --- SEO Sitemap & Robots ---
@router.get("/sitemap.xml")
def sitemap_xml(conn: sqlite3.Connection = Depends(get_db)):
    base = settings.SITE_URL.rstrip("/")
    urls = [
        "/",
        "/exams",
        "/categories",
        "/papers",
        "/search",
        "/states",
        "/ug",
        "/pg",
        "/universities",
        "/about",
        "/contact",
        "/privacy-policy",
        "/terms",
    ]
    for r in conn.execute("SELECT slug FROM categories WHERE deleted_at IS NULL").fetchall():
        urls.append(f"/category/{r['slug']}")
    for r in conn.execute("SELECT slug FROM exams WHERE deleted_at IS NULL").fetchall():
        urls.append(f"/exam/{r['slug']}")
    for r in conn.execute("SELECT slug FROM states").fetchall():
        urls.append(f"/state/{r['slug']}")
    for r in conn.execute("SELECT slug FROM universities WHERE deleted_at IS NULL").fetchall():
        urls.append(f"/university/{r['slug']}")
    for r in conn.execute(
        "SELECT slug FROM papers WHERE deleted_at IS NULL AND publication_status = 'published'"
    ).fetchall():
        urls.append(f"/paper/{r['slug']}")

    xml_items = "\n".join(
        f"  <url><loc>{base}{path}</loc></url>" for path in urls
    )
    xml_doc = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{xml_items}\n"
        "</urlset>"
    )
    return Response(content=xml_doc, media_type="application/xml")


@router.get("/robots.txt")
def robots_txt():
    base = settings.SITE_URL.rstrip("/")
    content = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /admin\n"
        "Disallow: /api/admin\n"
        f"Sitemap: {base}/sitemap.xml\n"
    )
    return Response(content=content, media_type="text/plain")
