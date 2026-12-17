"""FastAPI request dependencies for authentication, RBAC, and rate limiting."""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import Depends, HTTPException, Request, status

from app.core.config import settings
from app.core.security import api_rate_limiter, hash_token
from app.db.database import get_connection


def get_db():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "127.0.0.1"


def enforce_api_rate_limit(request: Request) -> None:
    ip = get_client_ip(request)
    if not api_rate_limiter.allow(ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please wait a minute and try again.",
        )


def get_current_user_optional(
    request: Request, conn: sqlite3.Connection = Depends(get_db)
) -> dict[str, Any] | None:
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if not token:
        return None
    token_digest = hash_token(token)
    row = conn.execute(
        """
        SELECT
            u.id, u.full_name, u.email, u.is_active, u.preferred_state_id,
            u.target_exam, u.last_login_at, u.created_at,
            r.name AS role
        FROM user_sessions s
        JOIN users u ON u.id = s.user_id
        JOIN roles r ON r.id = u.role_id
        WHERE s.token_hash = ?
          AND s.expires_at > datetime('now')
          AND u.deleted_at IS NULL
          AND u.is_active = 1
        """,
        (token_digest,),
    ).fetchone()
    return dict(row) if row else None


def require_user(
    user: dict[str, Any] | None = Depends(get_current_user_optional),
) -> dict[str, Any]:
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
        )
    return user


def require_admin(
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    if user["role"] not in ("ADMIN", "SUPER_ADMIN"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )
    return user


def require_super_admin(
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    if user["role"] != "SUPER_ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super Administrator access required.",
        )
    return user
