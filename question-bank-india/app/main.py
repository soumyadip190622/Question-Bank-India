"""FastAPI application entrypoint for Question Bank India."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import STATIC_DIR, settings
from app.core.templates import base_context, templates
from app.db.database import run_migrations
from app.db.seed import seed_database
from app.routers import (
    api_admin,
    api_auth,
    api_public,
    api_student,
    pages_admin,
    pages_public,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.ensure_dirs()
    run_migrations()
    seed_database()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description=settings.TAGLINE,
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

app.include_router(api_auth.router)
app.include_router(api_public.router)
app.include_router(api_student.router)
app.include_router(api_admin.router)
app.include_router(pages_public.router)
app.include_router(pages_admin.router)


@app.exception_handler(HTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    return templates.TemplateResponse(
        request,
        "public/error.html",
        base_context(
            request,
            title=f"Error {exc.status_code} – {settings.APP_NAME}",
            status_code=exc.status_code,
            detail=exc.detail,
        ),
        status_code=exc.status_code,
    )


@app.exception_handler(404)
async def not_found_handler(request: Request, exc: HTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse(status_code=404, content={"detail": "Resource not found."})
    return templates.TemplateResponse(
        request,
        "public/error.html",
        base_context(
            request,
            title=f"Page Not Found – {settings.APP_NAME}",
            status_code=404,
            detail="The page or question paper you requested could not be found.",
        ),
        status_code=404,
    )
