-- Question Bank India - Initial SQLite Schema Migration
-- Enables relational integrity, indexes, soft deletes, audit logging, and FTS5 full-text search.

PRAGMA foreign_keys = ON;

-- 1. Roles
CREATE TABLE IF NOT EXISTS roles (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE, -- STUDENT, ADMIN, SUPER_ADMIN
    description TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 2. Users
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role_id TEXT NOT NULL REFERENCES roles(id),
    is_active INTEGER NOT NULL DEFAULT 1,
    preferred_state_id TEXT REFERENCES states(id) ON DELETE SET NULL,
    target_exam TEXT,
    last_login_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    deleted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_role ON users(role_id);

-- Sessions table for secure server-side session invalidation & password reset tokens
CREATE TABLE IF NOT EXISTS user_sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS password_resets (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    used_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 3. Categories
CREATE TABLE IF NOT EXISTS categories (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    slug TEXT NOT NULL UNIQUE,
    description TEXT,
    icon TEXT DEFAULT 'folder',
    display_order INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    deleted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_categories_slug ON categories(slug);

-- 4. States & Union Territories (All 28 States + 8 UTs)
CREATE TABLE IF NOT EXISTS states (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    slug TEXT NOT NULL UNIQUE,
    code TEXT NOT NULL UNIQUE,
    type TEXT NOT NULL DEFAULT 'State', -- State | Union Territory
    capital TEXT,
    featured_exam TEXT,
    description TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_states_slug ON states(slug);

-- 5. Universities
CREATE TABLE IF NOT EXISTS universities (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    short_name TEXT,
    university_type TEXT NOT NULL DEFAULT 'Central', -- Central | State | Private | Deemed
    state_id TEXT REFERENCES states(id) ON DELETE SET NULL,
    city TEXT,
    official_website TEXT,
    description TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    deleted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_universities_slug ON universities(slug);
CREATE INDEX IF NOT EXISTS idx_universities_type ON universities(university_type);
CREATE INDEX IF NOT EXISTS idx_universities_state ON universities(state_id);

-- 6. Exams
CREATE TABLE IF NOT EXISTS exams (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    short_name TEXT,
    category_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
    state_id TEXT REFERENCES states(id) ON DELETE SET NULL,
    conducting_body TEXT,
    level TEXT DEFAULT 'National', -- National | State | University | School
    description TEXT,
    official_website TEXT,
    is_popular INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    deleted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_exams_slug ON exams(slug);
CREATE INDEX IF NOT EXISTS idx_exams_category ON exams(category_id);
CREATE INDEX IF NOT EXISTS idx_exams_popular ON exams(is_popular);

-- 7. Subjects
CREATE TABLE IF NOT EXISTS subjects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    slug TEXT NOT NULL UNIQUE,
    description TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    deleted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_subjects_slug ON subjects(slug);

-- 8. Languages
CREATE TABLE IF NOT EXISTS languages (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    code TEXT NOT NULL UNIQUE,
    native_name TEXT
);

-- 9. Papers
CREATE TABLE IF NOT EXISTS papers (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    description TEXT,
    exam_id TEXT REFERENCES exams(id) ON DELETE SET NULL,
    year INTEGER NOT NULL,
    stage TEXT, -- Prelims, Mains, Tier 1, Tier 2, Session 1, Annual, Semester, Board
    class_level TEXT, -- Class 10, Class 12, UG, PG, etc.
    semester TEXT, -- Sem 1 .. Sem 8
    paper_type TEXT DEFAULT 'Question Paper', -- Question Paper | Official Answer Key | Sample Paper | Solved Paper
    state_id TEXT REFERENCES states(id) ON DELETE SET NULL,
    university_id TEXT REFERENCES universities(id) ON DELETE SET NULL,
    source_url TEXT, -- Direct link to official/original PDF resource
    source_type TEXT DEFAULT 'Official Portal', -- Official Portal | University Archive | Public Domain | Verified Submission
    source_attribution TEXT,
    redistribution_allowed INTEGER NOT NULL DEFAULT 1,
    verification_status TEXT NOT NULL DEFAULT 'verified', -- pending | verified | rejected
    publication_status TEXT NOT NULL DEFAULT 'published', -- draft | published | archived
    download_count INTEGER NOT NULL DEFAULT 0,
    view_count INTEGER NOT NULL DEFAULT 0,
    uploaded_by TEXT REFERENCES users(id) ON DELETE SET NULL,
    published_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    deleted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_papers_slug ON papers(slug);
CREATE INDEX IF NOT EXISTS idx_papers_exam ON papers(exam_id);
CREATE INDEX IF NOT EXISTS idx_papers_year ON papers(year);
CREATE INDEX IF NOT EXISTS idx_papers_state ON papers(state_id);
CREATE INDEX IF NOT EXISTS idx_papers_university ON papers(university_id);
CREATE INDEX IF NOT EXISTS idx_papers_status ON papers(publication_status, verification_status);
CREATE INDEX IF NOT EXISTS idx_papers_downloads ON papers(download_count DESC);
CREATE INDEX IF NOT EXISTS idx_papers_deleted ON papers(deleted_at);

-- 10. Paper Files (Supports both local uploaded PDFs and external direct resource PDFs)
CREATE TABLE IF NOT EXISTS paper_files (
    id TEXT PRIMARY KEY,
    paper_id TEXT NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    storage_key TEXT, -- local path under storage/pdfs when uploaded locally
    external_url TEXT, -- direct link to original PDF resource
    file_name TEXT NOT NULL,
    file_size INTEGER NOT NULL DEFAULT 0,
    mime_type TEXT NOT NULL DEFAULT 'application/pdf',
    checksum TEXT, -- SHA-256 hex digest for duplicate detection
    language_id TEXT REFERENCES languages(id) ON DELETE SET NULL,
    is_primary INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_paper_files_paper ON paper_files(paper_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_paper_files_checksum_unique ON paper_files(checksum) WHERE checksum IS NOT NULL AND checksum != '';

-- 11. Paper Categories (Many-to-Many)
CREATE TABLE IF NOT EXISTS paper_categories (
    paper_id TEXT NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    category_id TEXT NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    PRIMARY KEY (paper_id, category_id)
);

-- 12. Paper Subjects (Many-to-Many)
CREATE TABLE IF NOT EXISTS paper_subjects (
    paper_id TEXT NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    subject_id TEXT NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    PRIMARY KEY (paper_id, subject_id)
);

-- 13. Paper Languages (Many-to-Many)
CREATE TABLE IF NOT EXISTS paper_languages (
    paper_id TEXT NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    language_id TEXT NOT NULL REFERENCES languages(id) ON DELETE CASCADE,
    PRIMARY KEY (paper_id, language_id)
);

-- 14. Bookmarks
CREATE TABLE IF NOT EXISTS bookmarks (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    paper_id TEXT NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (user_id, paper_id)
);

CREATE INDEX IF NOT EXISTS idx_bookmarks_user ON bookmarks(user_id);

-- 15. Download Logs
CREATE TABLE IF NOT EXISTS download_logs (
    id TEXT PRIMARY KEY,
    paper_id TEXT NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    ip_hash TEXT,
    user_agent TEXT,
    action_type TEXT NOT NULL DEFAULT 'download', -- download | preview | external_redirect
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_download_logs_paper ON download_logs(paper_id);
CREATE INDEX IF NOT EXISTS idx_download_logs_user ON download_logs(user_id);
CREATE INDEX IF NOT EXISTS idx_download_logs_created ON download_logs(created_at);

-- 16. Student / Community Submissions
CREATE TABLE IF NOT EXISTS submissions (
    id TEXT PRIMARY KEY,
    user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    submitter_name TEXT,
    submitter_email TEXT,
    title TEXT NOT NULL,
    exam_name TEXT NOT NULL,
    category_name TEXT,
    subject_name TEXT,
    year INTEGER NOT NULL,
    language_name TEXT DEFAULT 'English',
    source_url TEXT,
    file_path TEXT,
    file_name TEXT,
    file_size INTEGER DEFAULT 0,
    checksum TEXT,
    notes TEXT,
    status TEXT NOT NULL DEFAULT 'pending', -- pending | approved | rejected
    reviewed_by TEXT REFERENCES users(id) ON DELETE SET NULL,
    review_notes TEXT,
    created_paper_id TEXT REFERENCES papers(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_submissions_status ON submissions(status);

-- 17. Reports & Copyright Takedown Requests
CREATE TABLE IF NOT EXISTS reports (
    id TEXT PRIMARY KEY,
    paper_id TEXT REFERENCES papers(id) ON DELETE SET NULL,
    user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    reporter_name TEXT,
    reporter_email TEXT,
    reason TEXT NOT NULL, -- Broken Link | Incorrect Paper | Wrong Year/Subject | Copyright / Takedown | Quality Issue
    details TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open', -- open | reviewing | resolved | dismissed
    resolution_notes TEXT,
    resolved_by TEXT REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_reports_status ON reports(status);

-- 18. Audit Logs
CREATE TABLE IF NOT EXISTS audit_logs (
    id TEXT PRIMARY KEY,
    actor_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    actor_email TEXT,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT,
    details TEXT,
    ip_address TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at DESC);

-- Platform Settings
CREATE TABLE IF NOT EXISTS platform_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    description TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- SQLite FTS5 Full-Text Search Index for fast search across millions of records
CREATE VIRTUAL TABLE IF NOT EXISTS papers_fts USING fts5(
    paper_id UNINDEXED,
    title,
    description,
    exam_text,
    category_text,
    subject_text,
    state_text,
    university_text,
    language_text,
    year_text,
    stage_text,
    tokenize = 'porter unicode61'
);
