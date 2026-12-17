"""Application configuration for Question Bank India."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"
STORAGE_DIR = BASE_DIR / "storage"
PDF_STORAGE_DIR = STORAGE_DIR / "pdfs"
SUBMISSIONS_STORAGE_DIR = STORAGE_DIR / "submissions"
MIGRATIONS_DIR = BASE_DIR / "sql" / "migrations"
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"


def _load_dotenv() -> None:
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_dotenv()


class Settings:
    APP_NAME: str = os.getenv("APP_NAME", "Question Bank India")
    TAGLINE: str = "One Platform. Every Exam. Every Question Paper."
    SITE_URL: str = os.getenv("SITE_URL", "http://127.0.0.1:8000")
    DATABASE_PATH: Path = Path(
        os.getenv("DATABASE_PATH", str(DATA_DIR / "question_bank_india.db"))
    )
    SECRET_KEY: str = os.getenv("QBI_SECRET_KEY", "")
    SESSION_COOKIE_NAME: str = "qbi_session"
    SESSION_TTL_HOURS: int = int(os.getenv("SESSION_TTL_HOURS", "168"))
    MAX_PDF_SIZE_BYTES: int = int(os.getenv("MAX_PDF_SIZE_BYTES", str(25 * 1024 * 1024)))
    RATE_LIMIT_PER_MINUTE: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "120"))
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")

    def ensure_dirs(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        PDF_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        SUBMISSIONS_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        if not self.SECRET_KEY:
            key_file = DATA_DIR / ".secret_key"
            if key_file.exists():
                self.SECRET_KEY = key_file.read_text(encoding="utf-8").strip()
            else:
                self.SECRET_KEY = secrets.token_hex(32)
                key_file.write_text(self.SECRET_KEY, encoding="utf-8")


settings = Settings()
settings.ensure_dirs()
