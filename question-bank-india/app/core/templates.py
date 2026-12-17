"""Shared Jinja2 templates configuration and view-model helpers."""

from __future__ import annotations

from typing import Any

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app.core.config import TEMPLATES_DIR, settings

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def format_number(value: Any) -> str:
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return str(value or 0)


templates.env.filters["format_number"] = format_number


def base_context(
    request: Request,
    *,
    user: dict[str, Any] | None = None,
    title: str = "Question Bank India – One Platform. Every Exam. Every Question Paper.",
    description: str = "Discover, explore and download previous-year question papers from India's leading competitive examinations, school boards and universities.",
    canonical_path: str | None = None,
    active_nav: str = "",
    **extra: Any,
) -> dict[str, Any]:
    path = canonical_path or request.url.path
    return {
        "request": request,
        "user": user,
        "app_name": settings.APP_NAME,
        "tagline": settings.TAGLINE,
        "site_url": settings.SITE_URL,
        "page_title": title,
        "meta_description": description,
        "canonical_url": f"{settings.SITE_URL}{path}",
        "active_nav": active_nav,
        **extra,
    }
