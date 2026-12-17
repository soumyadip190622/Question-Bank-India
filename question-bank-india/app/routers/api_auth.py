"""Authentication & user profile API endpoints."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.deps import (
    get_client_ip,
    get_current_user_optional,
    get_db,
    require_user,
)
from app.core.security import (
    auth_rate_limiter,
    generate_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.db.database import record_audit_log

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class RegisterPayload(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=8, max_length=128)
    target_exam: str | None = Field(default=None, max_length=120)
    preferred_state_id: str | None = None


class LoginPayload(BaseModel):
    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=1, max_length=128)


class ForgotPasswordPayload(BaseModel):
    email: str = Field(..., min_length=5, max_length=180)


class ResetPasswordPayload(BaseModel):
    token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=8, max_length=128)


class ProfileUpdatePayload(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    target_exam: str | None = Field(default=None, max_length=120)
    preferred_state_id: str | None = None


def _create_session(conn: sqlite3.Connection, user_id: str, response: Response) -> None:
    raw_token = generate_token(32)
    expires_at = (
        datetime.now(timezone.utc) + timedelta(hours=settings.SESSION_TTL_HOURS)
    ).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        """
        INSERT INTO user_sessions (id, user_id, token_hash, expires_at)
        VALUES (?, ?, ?, ?)
        """,
        (str(uuid.uuid4()), user_id, hash_token(raw_token), expires_at),
    )
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=(settings.ENVIRONMENT == "production"),
        max_age=settings.SESSION_TTL_HOURS * 3600,
        path="/",
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterPayload,
    request: Request,
    response: Response,
    conn: sqlite3.Connection = Depends(get_db),
):
    ip = get_client_ip(request)
    if not auth_rate_limiter.allow(ip):
        raise HTTPException(status_code=429, detail="Too many authentication attempts.")

    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please provide a valid email address.")

    existing = conn.execute(
        "SELECT id FROM users WHERE LOWER(email) = ?", (email,)
    ).fetchone()
    if existing:
        raise HTTPException(
            status_code=409, detail="An account with this email already exists."
        )

    student_role = conn.execute(
        "SELECT id FROM roles WHERE name = 'STUDENT'"
    ).fetchone()
    if not student_role:
        raise HTTPException(status_code=500, detail="Student role not initialized.")

    user_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO users (
            id, full_name, email, password_hash, role_id, preferred_state_id, target_exam, last_login_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
        """,
        (
            user_id,
            payload.full_name.strip(),
            email,
            hash_password(payload.password),
            student_role["id"],
            payload.preferred_state_id or None,
            (payload.target_exam or "").strip() or None,
        ),
    )
    _create_session(conn, user_id, response)
    record_audit_log(
        conn,
        actor_id=user_id,
        actor_email=email,
        action="USER_REGISTER",
        entity_type="user",
        entity_id=user_id,
        ip_address=ip,
    )
    return {
        "message": "Registration successful.",
        "user": {
            "id": user_id,
            "full_name": payload.full_name.strip(),
            "email": email,
            "role": "STUDENT",
        },
        "redirect": "/dashboard",
    }


@router.post("/login")
def login(
    payload: LoginPayload,
    request: Request,
    response: Response,
    conn: sqlite3.Connection = Depends(get_db),
):
    ip = get_client_ip(request)
    if not auth_rate_limiter.allow(ip):
        raise HTTPException(status_code=429, detail="Too many login attempts. Please wait.")

    email = payload.email.strip().lower()
    row = conn.execute(
        """
        SELECT u.*, r.name AS role
        FROM users u
        JOIN roles r ON r.id = u.role_id
        WHERE LOWER(u.email) = ? AND u.deleted_at IS NULL
        """,
        (email,),
    ).fetchone()
    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not row["is_active"]:
        raise HTTPException(
            status_code=403, detail="Your account is deactivated. Contact support."
        )

    conn.execute(
        "UPDATE users SET last_login_at = datetime('now'), updated_at = datetime('now') WHERE id = ?",
        (row["id"],),
    )
    _create_session(conn, row["id"], response)
    record_audit_log(
        conn,
        actor_id=row["id"],
        actor_email=row["email"],
        action="USER_LOGIN",
        entity_type="user",
        entity_id=row["id"],
        ip_address=ip,
    )
    redirect_to = "/admin" if row["role"] in ("ADMIN", "SUPER_ADMIN") else "/dashboard"
    return {
        "message": "Logged in successfully.",
        "user": {
            "id": row["id"],
            "full_name": row["full_name"],
            "email": row["email"],
            "role": row["role"],
        },
        "redirect": redirect_to,
    }


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    conn: sqlite3.Connection = Depends(get_db),
):
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if token:
        conn.execute(
            "DELETE FROM user_sessions WHERE token_hash = ?", (hash_token(token),)
        )
    response.delete_cookie(settings.SESSION_COOKIE_NAME, path="/")
    return {"message": "Logged out successfully."}


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordPayload,
    request: Request,
    conn: sqlite3.Connection = Depends(get_db),
):
    ip = get_client_ip(request)
    if not auth_rate_limiter.allow(ip):
        raise HTTPException(status_code=429, detail="Too many requests.")

    email = payload.email.strip().lower()
    user = conn.execute(
        "SELECT id, email FROM users WHERE LOWER(email) = ? AND deleted_at IS NULL",
        (email,),
    ).fetchone()
    reset_token = None
    if user:
        raw_token = generate_token(24)
        expires = (datetime.now(timezone.utc) + timedelta(hours=1)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        conn.execute(
            """
            INSERT INTO password_resets (id, user_id, token_hash, expires_at)
            VALUES (?, ?, ?, ?)
            """,
            (str(uuid.uuid4()), user["id"], hash_token(raw_token), expires),
        )
        if settings.ENVIRONMENT == "development":
            reset_token = raw_token

    resp: dict[str, str] = {
        "message": "If an account exists for that email, a password reset link has been generated."
    }
    if reset_token:
        resp["dev_reset_token"] = reset_token
    return resp


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordPayload,
    conn: sqlite3.Connection = Depends(get_db),
):
    token_digest = hash_token(payload.token.strip())
    row = conn.execute(
        """
        SELECT * FROM password_resets
        WHERE token_hash = ? AND used_at IS NULL AND expires_at > datetime('now')
        """,
        (token_digest,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token.")

    conn.execute(
        "UPDATE users SET password_hash = ?, updated_at = datetime('now') WHERE id = ?",
        (hash_password(payload.new_password), row["user_id"]),
    )
    conn.execute(
        "UPDATE password_resets SET used_at = datetime('now') WHERE id = ?",
        (row["id"],),
    )
    conn.execute("DELETE FROM user_sessions WHERE user_id = ?", (row["user_id"],))
    return {"message": "Password reset successful. Please sign in with your new password."}


@router.get("/me")
def me(user: dict | None = Depends(get_current_user_optional)):
    return {"user": user}


@router.patch("/profile")
def update_profile(
    payload: ProfileUpdatePayload,
    user: dict = Depends(require_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    conn.execute(
        """
        UPDATE users
        SET full_name = ?, target_exam = ?, preferred_state_id = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (
            payload.full_name.strip(),
            (payload.target_exam or "").strip() or None,
            payload.preferred_state_id or None,
            user["id"],
        ),
    )
    return {"message": "Profile updated successfully."}
