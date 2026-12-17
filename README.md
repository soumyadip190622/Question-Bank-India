# Question Bank India

**Tagline:** *One Platform. Every Exam. Every Question Paper.*

Question Bank India is a full-stack Indian question paper library built with **HTML5, CSS3, ES6 JavaScript, Python (FastAPI + Jinja2), and SQLite (SQL + FTS5)**.

## Tech Stack
- **Frontend:** Vanilla HTML5, CSS3 (modular design tokens & responsive grids), ES6 JavaScript
- **Backend:** Python 3.12, FastAPI, Uvicorn, Jinja2
- **Database:** SQLite with relational foreign keys, WAL mode, SQL migrations (`sql/migrations/001_init.sql`), and FTS5 full-text search
- **PDF Handling:** Direct official resource PDF links + local PDF upload with `%PDF-` signature validation, SHA-256 duplicate detection, HTTP `Range` byte streaming, and PDF.js interactive viewer

## Quick Start (Local Development)

1. Activate the virtual environment and install dependencies:
   ```powershell
   cd C:\Users\soumy\Projects\question-bank-india
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and adjust if needed.
3. Run the application:
   ```powershell
   python run.py
   ```
4. Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

## Demo Development Accounts
*(Seeded on first startup in `app/db/seed.py`)*
- **Super Admin:** `superadmin@questionbankindia.in` / `Admin@12345`
- **Admin:** `admin@questionbankindia.in` / `Admin@12345`
- **Student:** `student@questionbankindia.in` / `Student@12345`

## Running Tests
```powershell
.\.venv\Scripts\pytest.exe -v
```
