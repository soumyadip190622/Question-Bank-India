"""Reusable query and hydration services for question papers, search, and taxonomies."""

from __future__ import annotations

import math
import re
import sqlite3
from typing import Any


def format_file_size(num_bytes: int | None) -> str:
    if not num_bytes or num_bytes <= 0:
        return "External PDF"
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024.0:
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{size:.1f} TB"


def _build_fts_query(raw_query: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9]+", raw_query.strip())
    if not tokens:
        return ""
    return " AND ".join(f'"{tok}"*' for tok in tokens[:8])


def hydrate_papers(conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    if not rows:
        return []
    papers = [dict(r) for r in rows]
    pids = [p["id"] for p in papers]
    placeholders = ",".join("?" for _ in pids)

    cats_map: dict[str, list[dict[str, str]]] = {pid: [] for pid in pids}
    for r in conn.execute(
        f"""
        SELECT pc.paper_id, c.id, c.name, c.slug
        FROM paper_categories pc
        JOIN categories c ON c.id = pc.category_id
        WHERE pc.paper_id IN ({placeholders}) AND c.deleted_at IS NULL
        """,
        pids,
    ).fetchall():
        cats_map[r["paper_id"]].append({"id": r["id"], "name": r["name"], "slug": r["slug"]})

    subjs_map: dict[str, list[dict[str, str]]] = {pid: [] for pid in pids}
    for r in conn.execute(
        f"""
        SELECT ps.paper_id, s.id, s.name, s.slug
        FROM paper_subjects ps
        JOIN subjects s ON s.id = ps.subject_id
        WHERE ps.paper_id IN ({placeholders}) AND s.deleted_at IS NULL
        """,
        pids,
    ).fetchall():
        subjs_map[r["paper_id"]].append({"id": r["id"], "name": r["name"], "slug": r["slug"]})

    langs_map: dict[str, list[dict[str, str]]] = {pid: [] for pid in pids}
    for r in conn.execute(
        f"""
        SELECT pl.paper_id, l.id, l.name, l.code
        FROM paper_languages pl
        JOIN languages l ON l.id = pl.language_id
        WHERE pl.paper_id IN ({placeholders})
        """,
        pids,
    ).fetchall():
        langs_map[r["paper_id"]].append({"id": r["id"], "name": r["name"], "code": r["code"]})

    files_map: dict[str, list[dict[str, Any]]] = {pid: [] for pid in pids}
    for r in conn.execute(
        f"""
        SELECT pf.*, l.name AS language_name
        FROM paper_files pf
        LEFT JOIN languages l ON l.id = pf.language_id
        WHERE pf.paper_id IN ({placeholders})
        ORDER BY pf.is_primary DESC, pf.created_at ASC
        """,
        pids,
    ).fetchall():
        item = dict(r)
        item["file_size_label"] = format_file_size(item.get("file_size"))
        files_map[r["paper_id"]].append(item)

    for p in papers:
        p["categories"] = cats_map.get(p["id"], [])
        p["subjects"] = subjs_map.get(p["id"], [])
        p["languages"] = langs_map.get(p["id"], [])
        p["files"] = files_map.get(p["id"], [])
        primary = p["files"][0] if p["files"] else None
        p["primary_file"] = primary
        p["file_size"] = primary["file_size"] if primary else 0
        p["file_size_label"] = (
            primary["file_size_label"]
            if primary
            else ("Direct Resource Link" if p.get("source_url") else "Pending PDF")
        )
        p["has_pdf"] = bool(
            (primary and (primary.get("storage_key") or primary.get("external_url")))
            or p.get("source_url")
        )
        p["has_local_pdf"] = bool(primary and primary.get("storage_key"))
        p["direct_resource_url"] = (
            (primary.get("external_url") if primary else None) or p.get("source_url")
        )
    return papers


def search_papers(
    conn: sqlite3.Connection,
    *,
    q: str = "",
    category: str = "",
    exam: str = "",
    year: str = "",
    state: str = "",
    subject: str = "",
    language: str = "",
    class_level: str = "",
    semester: str = "",
    stage: str = "",
    paper_type: str = "",
    university: str = "",
    pdf_only: str = "",
    verification_status: str = "",
    publication_status: str = "published",
    sort: str = "latest",
    page: int = 1,
    per_page: int = 12,
    include_all_statuses: bool = False,
) -> dict[str, Any]:
    conditions: list[str] = ["p.deleted_at IS NULL"]
    params: list[Any] = []
    joins: list[str] = [
        "LEFT JOIN exams e ON e.id = p.exam_id",
        "LEFT JOIN states s ON s.id = p.state_id",
        "LEFT JOIN universities u ON u.id = p.university_id",
    ]

    fts_query = _build_fts_query(q)
    if fts_query:
        joins.append("JOIN papers_fts fts ON fts.paper_id = p.id")
        conditions.append("papers_fts MATCH ?")
        params.append(fts_query)

    if not include_all_statuses:
        conditions.append("p.publication_status = 'published'")
    elif publication_status and publication_status != "all":
        conditions.append("p.publication_status = ?")
        params.append(publication_status)

    if verification_status and verification_status != "all":
        conditions.append("p.verification_status = ?")
        params.append(verification_status)

    if category:
        conditions.append(
            """
            EXISTS (
                SELECT 1 FROM paper_categories pc
                JOIN categories c ON c.id = pc.category_id
                WHERE pc.paper_id = p.id AND (c.slug = ? OR c.id = ? OR LOWER(c.name) = LOWER(?))
            )
            """
        )
        params.extend([category, category, category])

    if exam:
        conditions.append("(e.slug = ? OR e.id = ? OR LOWER(e.name) = LOWER(?))")
        params.extend([exam, exam, exam])

    if year:
        try:
            conditions.append("p.year = ?")
            params.append(int(year))
        except ValueError:
            pass

    if state:
        conditions.append("(s.slug = ? OR s.id = ? OR LOWER(s.name) = LOWER(?))")
        params.extend([state, state, state])

    if subject:
        conditions.append(
            """
            EXISTS (
                SELECT 1 FROM paper_subjects ps
                JOIN subjects sub ON sub.id = ps.subject_id
                WHERE ps.paper_id = p.id AND (sub.slug = ? OR sub.id = ? OR LOWER(sub.name) = LOWER(?))
            )
            """
        )
        params.extend([subject, subject, subject])

    if language:
        conditions.append(
            """
            EXISTS (
                SELECT 1 FROM paper_languages pl
                JOIN languages l ON l.id = pl.language_id
                WHERE pl.paper_id = p.id AND (l.code = ? OR l.id = ? OR LOWER(l.name) = LOWER(?))
            )
            """
        )
        params.extend([language, language, language])

    if class_level:
        conditions.append("LOWER(COALESCE(p.class_level, '')) = LOWER(?)")
        params.append(class_level)

    if semester:
        conditions.append("LOWER(COALESCE(p.semester, '')) = LOWER(?)")
        params.append(semester)

    if stage:
        conditions.append("LOWER(COALESCE(p.stage, '')) = LOWER(?)")
        params.append(stage)

    if paper_type:
        conditions.append("LOWER(COALESCE(p.paper_type, '')) = LOWER(?)")
        params.append(paper_type)

    if university:
        conditions.append("(u.slug = ? OR u.id = ? OR LOWER(u.name) = LOWER(?))")
        params.extend([university, university, university])

    if pdf_only in ("1", "true", "yes"):
        conditions.append(
            """
            (COALESCE(p.source_url, '') != '' OR EXISTS (
                SELECT 1 FROM paper_files pf WHERE pf.paper_id = p.id
            ))
            """
        )

    where_sql = " AND ".join(conditions)
    join_sql = "\n".join(joins)

    sort_map = {
        "latest": "p.year DESC, p.created_at DESC",
        "oldest": "p.year ASC, p.created_at ASC",
        "downloads": "p.download_count DESC, p.year DESC",
        "popular": "(p.download_count + p.view_count) DESC, p.year DESC",
        "title": "p.title ASC",
    }
    order_sql = sort_map.get(sort, sort_map["latest"])
    if fts_query and sort == "relevance":
        order_sql = "bm25(papers_fts), p.year DESC"

    total = conn.execute(
        f"SELECT COUNT(DISTINCT p.id) AS cnt FROM papers p {join_sql} WHERE {where_sql}",
        params,
    ).fetchone()["cnt"]

    page = max(1, page)
    per_page = max(1, min(per_page, 100))
    total_pages = max(1, math.ceil(total / per_page)) if total > 0 else 1
    if page > total_pages:
        page = total_pages
    offset = (page - 1) * per_page

    rows = conn.execute(
        f"""
        SELECT DISTINCT
            p.*,
            e.name AS exam_name,
            e.slug AS exam_slug,
            e.short_name AS exam_short_name,
            s.name AS state_name,
            s.slug AS state_slug,
            u.name AS university_name,
            u.slug AS university_slug
        FROM papers p
        {join_sql}
        WHERE {where_sql}
        ORDER BY {order_sql}
        LIMIT ? OFFSET ?
        """,
        [*params, per_page, offset],
    ).fetchall()

    return {
        "items": hydrate_papers(conn, rows),
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": total_pages,
    }


def get_paper_detail(
    conn: sqlite3.Connection, slug_or_id: str, include_unpublished: bool = False
) -> dict[str, Any] | None:
    pub_clause = "" if include_unpublished else "AND p.publication_status = 'published'"
    row = conn.execute(
        f"""
        SELECT
            p.*,
            e.name AS exam_name,
            e.slug AS exam_slug,
            e.short_name AS exam_short_name,
            e.conducting_body,
            e.official_website AS exam_website,
            s.name AS state_name,
            s.slug AS state_slug,
            u.name AS university_name,
            u.slug AS university_slug,
            u.university_type
        FROM papers p
        LEFT JOIN exams e ON e.id = p.exam_id
        LEFT JOIN states s ON s.id = p.state_id
        LEFT JOIN universities u ON u.id = p.university_id
        WHERE (p.slug = ? OR p.id = ?) AND p.deleted_at IS NULL {pub_clause}
        """,
        (slug_or_id, slug_or_id),
    ).fetchone()
    if not row:
        return None
    return hydrate_papers(conn, [row])[0]


def get_related_papers(
    conn: sqlite3.Connection, paper: dict[str, Any], limit: int = 4
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    same_exam_rows = []
    if paper.get("exam_id"):
        same_exam_rows = conn.execute(
            """
            SELECT p.*, e.name AS exam_name, e.slug AS exam_slug,
                   s.name AS state_name, s.slug AS state_slug,
                   u.name AS university_name, u.slug AS university_slug
            FROM papers p
            LEFT JOIN exams e ON e.id = p.exam_id
            LEFT JOIN states s ON s.id = p.state_id
            LEFT JOIN universities u ON u.id = p.university_id
            WHERE p.exam_id = ? AND p.id != ? AND p.deleted_at IS NULL
              AND p.publication_status = 'published'
            ORDER BY p.year DESC, p.download_count DESC
            LIMIT ?
            """,
            (paper["exam_id"], paper["id"], limit),
        ).fetchall()

    prev_year_rows = []
    if paper.get("exam_id"):
        prev_year_rows = conn.execute(
            """
            SELECT p.*, e.name AS exam_name, e.slug AS exam_slug,
                   s.name AS state_name, s.slug AS state_slug,
                   u.name AS university_name, u.slug AS university_slug
            FROM papers p
            LEFT JOIN exams e ON e.id = p.exam_id
            LEFT JOIN states s ON s.id = p.state_id
            LEFT JOIN universities u ON u.id = p.university_id
            WHERE p.exam_id = ? AND p.id != ? AND p.year < ?
              AND p.deleted_at IS NULL AND p.publication_status = 'published'
            ORDER BY p.year DESC
            LIMIT ?
            """,
            (paper["exam_id"], paper["id"], paper["year"], limit),
        ).fetchall()

    return hydrate_papers(conn, same_exam_rows), hydrate_papers(conn, prev_year_rows)


def get_search_suggestions(conn: sqlite3.Connection, q: str, limit: int = 8) -> list[dict[str, str]]:
    query = q.strip()
    if len(query) < 2:
        return []
    like_pattern = f"%{query}%"
    results: list[dict[str, str]] = []

    exams = conn.execute(
        """
        SELECT name, slug FROM exams
        WHERE deleted_at IS NULL AND is_active = 1
          AND (name LIKE ? OR short_name LIKE ?)
        ORDER BY is_popular DESC, name ASC LIMIT 4
        """,
        (like_pattern, like_pattern),
    ).fetchall()
    for ex in exams:
        results.append(
            {"label": ex["name"], "type": "Exam", "url": f"/exam/{ex['slug']}"}
        )

    fts_q = _build_fts_query(query)
    if fts_q:
        papers = conn.execute(
            """
            SELECT p.title, p.slug, p.year, COALESCE(e.short_name, e.name, '') AS exam_label
            FROM papers p
            JOIN papers_fts fts ON fts.paper_id = p.id
            LEFT JOIN exams e ON e.id = p.exam_id
            WHERE papers_fts MATCH ? AND p.deleted_at IS NULL AND p.publication_status = 'published'
            ORDER BY p.download_count DESC
            LIMIT ?
            """,
            (fts_q, limit),
        ).fetchall()
        for pr in papers:
            results.append(
                {
                    "label": pr["title"],
                    "type": f"{pr['exam_label']} • {pr['year']}".strip(" •"),
                    "url": f"/paper/{pr['slug']}",
                }
            )
    return results[:limit]


def get_filter_options(conn: sqlite3.Connection) -> dict[str, Any]:
    categories = [
        dict(r)
        for r in conn.execute(
            "SELECT id, name, slug FROM categories WHERE deleted_at IS NULL AND is_active = 1 ORDER BY display_order, name"
        ).fetchall()
    ]
    exams = [
        dict(r)
        for r in conn.execute(
            "SELECT id, name, slug, short_name, category_id FROM exams WHERE deleted_at IS NULL AND is_active = 1 ORDER BY is_popular DESC, name"
        ).fetchall()
    ]
    states = [
        dict(r)
        for r in conn.execute(
            "SELECT id, name, slug, code, type FROM states ORDER BY name"
        ).fetchall()
    ]
    subjects = [
        dict(r)
        for r in conn.execute(
            "SELECT id, name, slug FROM subjects WHERE deleted_at IS NULL ORDER BY name"
        ).fetchall()
    ]
    languages = [
        dict(r)
        for r in conn.execute("SELECT id, name, code FROM languages ORDER BY name").fetchall()
    ]
    universities = [
        dict(r)
        for r in conn.execute(
            "SELECT id, name, slug, short_name, university_type FROM universities WHERE deleted_at IS NULL AND is_active = 1 ORDER BY name"
        ).fetchall()
    ]
    years = [
        r["year"]
        for r in conn.execute(
            "SELECT DISTINCT year FROM papers WHERE deleted_at IS NULL ORDER BY year DESC"
        ).fetchall()
    ]
    if not years:
        years = list(range(2026, 2009, -1))
    stages = [
        r["stage"]
        for r in conn.execute(
            "SELECT DISTINCT stage FROM papers WHERE deleted_at IS NULL AND COALESCE(stage, '') != '' ORDER BY stage"
        ).fetchall()
    ]
    classes = [
        r["class_level"]
        for r in conn.execute(
            "SELECT DISTINCT class_level FROM papers WHERE deleted_at IS NULL AND COALESCE(class_level, '') != '' ORDER BY class_level"
        ).fetchall()
    ]
    semesters = [
        r["semester"]
        for r in conn.execute(
            "SELECT DISTINCT semester FROM papers WHERE deleted_at IS NULL AND COALESCE(semester, '') != '' ORDER BY semester"
        ).fetchall()
    ]
    paper_types = [
        "Question Paper",
        "Official Answer Key",
        "Sample Paper",
        "Solved Paper",
    ]
    return {
        "categories": categories,
        "exams": exams,
        "states": states,
        "subjects": subjects,
        "languages": languages,
        "universities": universities,
        "years": years,
        "stages": stages,
        "classes": classes,
        "semesters": semesters,
        "paper_types": paper_types,
    }


def get_categories_with_counts(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            c.*,
            COUNT(DISTINCT CASE
                WHEN p.id IS NOT NULL AND p.deleted_at IS NULL AND p.publication_status = 'published'
                THEN p.id
            END) AS paper_count
        FROM categories c
        LEFT JOIN paper_categories pc ON pc.category_id = c.id
        LEFT JOIN papers p ON p.id = pc.paper_id
        WHERE c.deleted_at IS NULL AND c.is_active = 1
        GROUP BY c.id
        ORDER BY c.display_order ASC, c.name ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def get_exams_with_counts(
    conn: sqlite3.Connection, popular_only: bool = False
) -> list[dict[str, Any]]:
    pop_clause = "AND e.is_popular = 1" if popular_only else ""
    rows = conn.execute(
        f"""
        SELECT
            e.*,
            c.name AS category_name,
            c.slug AS category_slug,
            s.name AS state_name,
            s.slug AS state_slug,
            COUNT(DISTINCT CASE
                WHEN p.id IS NOT NULL AND p.deleted_at IS NULL AND p.publication_status = 'published'
                THEN p.id
            END) AS paper_count
        FROM exams e
        LEFT JOIN categories c ON c.id = e.category_id
        LEFT JOIN states s ON s.id = e.state_id
        LEFT JOIN papers p ON p.exam_id = e.id
        WHERE e.deleted_at IS NULL AND e.is_active = 1 {pop_clause}
        GROUP BY e.id
        ORDER BY e.is_popular DESC, paper_count DESC, e.name ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def get_states_with_counts(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            s.*,
            COUNT(DISTINCT CASE
                WHEN p.id IS NOT NULL AND p.deleted_at IS NULL AND p.publication_status = 'published'
                THEN p.id
            END) AS paper_count
        FROM states s
        LEFT JOIN papers p ON p.state_id = s.id
        GROUP BY s.id
        ORDER BY s.name ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def get_universities_with_counts(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            u.*,
            s.name AS state_name,
            s.slug AS state_slug,
            COUNT(DISTINCT CASE
                WHEN p.id IS NOT NULL AND p.deleted_at IS NULL AND p.publication_status = 'published'
                THEN p.id
            END) AS paper_count
        FROM universities u
        LEFT JOIN states s ON s.id = u.state_id
        LEFT JOIN papers p ON p.university_id = u.id
        WHERE u.deleted_at IS NULL AND u.is_active = 1
        GROUP BY u.id
        ORDER BY paper_count DESC, u.name ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]
