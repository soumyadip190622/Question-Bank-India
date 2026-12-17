"""Security utilities: password hashing, session tokens, PDF validation, rate limiting, and audit helpers."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from collections import defaultdict, deque
from urllib.parse import urlparse

from app.core.config import settings

PBKDF2_ITERATIONS = 210_000


def hash_password(password: str) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 and a random 16-byte salt."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS
    ).hex()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored PBKDF2 hash in constant time."""
    try:
        algo, iter_str, salt, expected = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
    except ValueError:
        return False
    candidate = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations
    ).hex()
    return hmac.compare_digest(candidate, expected)


def generate_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    """Derive a keyed SHA-256 digest of a session or reset token."""
    return hmac.new(
        settings.SECRET_KEY.encode("utf-8"), token.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def hash_ip(ip_address: str) -> str:
    return hashlib.sha256(
        f"{settings.SECRET_KEY}:{ip_address}".encode("utf-8")
    ).hexdigest()[:16]


def slugify(value: str) -> str:
    text = value.lower().strip()
    text = re.sub(r"[^a-z0-9\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text)
    return text.strip("-") or "item"


def is_safe_http_url(url: str) -> bool:
    if not url:
        return False
    try:
        parsed = urlparse(url.strip())
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def validate_pdf_bytes(data: bytes, filename: str) -> tuple[bool, str, str]:
    """Validate PDF signature, extension, and size; return (ok, error_msg, sha256_hex)."""
    if not filename.lower().endswith(".pdf"):
        return False, "Only .pdf files are permitted.", ""
    if not data:
        return False, "Uploaded file is empty.", ""
    if len(data) > settings.MAX_PDF_SIZE_BYTES:
        max_mb = settings.MAX_PDF_SIZE_BYTES // (1024 * 1024)
        return False, f"File exceeds maximum allowed size of {max_mb} MB.", ""
    # PDF files must begin with %PDF- (allow optional UTF-8 BOM/leading whitespace up to 16 bytes)
    head = data[:32].lstrip()
    if not head.startswith(b"%PDF-"):
        return False, "Invalid PDF signature: file header does not start with %PDF-.", ""
    checksum = hashlib.sha256(data).hexdigest()
    return True, "", checksum


class RateLimiter:
    """Simple per-IP sliding-window rate limiter."""

    def __init__(self, max_requests: int = 120, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        bucket = self._hits[key]
        cutoff = now - self.window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            return False
        bucket.append(now)
        return True


api_rate_limiter = RateLimiter(max_requests=settings.RATE_LIMIT_PER_MINUTE, window_seconds=60)
auth_rate_limiter = RateLimiter(max_requests=25, window_seconds=60)
