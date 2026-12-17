"""SQLite database management, migrations, FTS5 indexing, and query helpers."""

from __future__ import annotations

import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.core.config import MIGRATIONS_DIR, settings


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    target = db_path or settings.DATABASE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


@contextmanager
def db_session(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def run_migrations(db_path: Path | None = None) -> None:
    migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    with db_session(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                filename TEXT PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            """
        )
        applied = {
            row["filename"]
            for row in conn.execute("SELECT filename FROM schema_migrations").fetchall()
        }
        for mig in migration_files:
            if mig.name in applied:
                continue
            sql_script = mig.read_text(encoding="utf-8")
            conn.executescript(sql_script)
            conn.execute(
                "INSERT INTO schema_migrations (filename) VALUES (?)", (mig.name,)
            )


def sync_paper_fts(conn: sqlite3.Connection, paper_id: str) -> None:
    """Rebuild FTS5 row for a single paper_id."""
    conn.execute("DELETE FROM papers_fts WHERE paper_id = ?", (paper_id,))
    row = conn.execute(
        """
        SELECT
            p.id,
            p.title,
            COALESCE(p.description, '') AS description,
            p.year,
            COALESCE(p.stage, '') AS stage,
            COALESCE(p.class_level, '') AS class_level,
            COALESCE(p.semester, '') AS semester,
            COALESCE(p.paper_type, '') AS paper_type,
            p.deleted_at,
            COALESCE(e.name, '') || ' ' || COALESCE(e.short_name, '') AS exam_text,
            COALESCE(s.name, '') AS state_text,
            COALESCE(u.name, '') || ' ' || COALESCE(u.short_name, '') AS university_text
        FROM papers p
        LEFT JOIN exams e ON e.id = p.exam_id
        LEFT JOIN states s ON s.id = p.state_id
        LEFT JOIN universities u ON u.id = p.university_id
        WHERE p.id = ?
        """,
        (paper_id,),
    ).fetchone()
    if not row or row["deleted_at"] is not None:
        return

    cats = conn.execute(
        """
        SELECT c.name FROM categories c
        JOIN paper_categories pc ON pc.category_id = c.id
        WHERE pc.paper_id = ?
        """,
        (paper_id,),
    ).fetchall()
    subjs = conn.execute(
        """
        SELECT sub.name FROM subjects sub
        JOIN paper_subjects ps ON ps.subject_id = sub.id
        WHERE ps.paper_id = ?
        """,
        (paper_id,),
    ).fetchall()
    langs = conn.execute(
        """
        SELECT l.name FROM languages l
        JOIN paper_languages pl ON pl.language_id = l.id
        WHERE pl.paper_id = ?
        """,
        (paper_id,),
    ).fetchall()

    conn.execute(
        """
        INSERT INTO papers_fts (
            paper_id, title, description, exam_text, category_text,
            subject_text, state_text, university_text, language_text,
            year_text, stage_text
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            paper_id,
            row["title"],
            row["description"],
            row["exam_text"],
            " ".join(r["name"] for r in cats),
            " ".join(r["name"] for r in subjs),
            row["state_text"],
            row["university_text"],
            " ".join(r["name"] for r in langs),
            str(row["year"]),
            f"{row['stage']} {row['class_level']} {row['semester']} {row['paper_type']}".strip(),
        ),
    )


def rebuild_all_fts(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM papers_fts")
    paper_ids = [
        r["id"]
        for r in conn.execute("SELECT id FROM papers WHERE deleted_at IS NULL").fetchall()
    ]
    for pid in paper_ids:
        sync_paper_fts(conn, pid)


def record_audit_log(
    conn: sqlite3.Connection,
    *,
    actor_id: str | None,
    actor_email: str | None,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    details: str | None = None,
    ip_address: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO audit_logs (
            id, actor_id, actor_email, action, entity_type, entity_id, details, ip_address
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            str(uuid.uuid4()),
            actor_id,
            actor_email,
            action,
            entity_type,
            entity_id,
            details,
            ip_address,
        ),
    )
