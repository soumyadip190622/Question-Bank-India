"""End-to-end integration tests for Question Bank India."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    db_dir = tmp_path_factory.mktemp("qbi_test_db")
    db_file = db_dir / "test_qbi.db"
    os.environ["DATABASE_PATH"] = str(db_file)
    os.environ["ENVIRONMENT"] = "development"

    # Reload config & app against isolated temp DB & storage
    import app.core.config as cfg
    import app.routers.api_admin as admin_router
    import app.routers.api_public as public_router
    import app.routers.api_student as student_router

    test_pdf_dir = db_dir / "pdfs"
    test_sub_dir = db_dir / "submissions"
    test_pdf_dir.mkdir(parents=True, exist_ok=True)
    test_sub_dir.mkdir(parents=True, exist_ok=True)

    cfg.settings.DATABASE_PATH = db_file
    cfg.PDF_STORAGE_DIR = test_pdf_dir
    cfg.SUBMISSIONS_STORAGE_DIR = test_sub_dir
    admin_router.PDF_STORAGE_DIR = test_pdf_dir
    public_router.PDF_STORAGE_DIR = test_pdf_dir
    student_router.SUBMISSIONS_STORAGE_DIR = test_sub_dir
    cfg.settings.ensure_dirs()

    from app.main import app

    with TestClient(app) as tc:
        yield tc


def test_public_pages_render_without_error(client: TestClient):
    routes = [
        "/",
        "/exams",
        "/categories",
        "/category/competitive-examinations",
        "/exam/upsc-civil-services",
        "/exam/upsc-civil-services/2025",
        "/papers",
        "/search",
        "/search?q=UPSC&year=2025",
        "/paper/upsc-prelims-general-studies-paper-1-2025",
        "/paper/upsc-prelims-general-studies-paper-1-2025/preview",
        "/states",
        "/state/west-bengal",
        "/ug",
        "/pg",
        "/universities",
        "/university/university-of-delhi",
        "/about",
        "/contact",
        "/privacy-policy",
        "/terms",
        "/login",
        "/register",
        "/forgot-password",
        "/sitemap.xml",
        "/robots.txt",
    ]
    for path in routes:
        res = client.get(path)
        assert res.status_code == 200, f"Expected 200 for {path}, got {res.status_code}"
        if path == "/":
            assert "Question Bank India" in res.text
            assert "Every Exam Paper. All in One Place." in res.text


def test_states_and_taxonomies_seeded(client: TestClient):
    states = client.get("/api/states").json()["states"]
    assert len(states) == 36  # 28 States + 8 UTs

    cats = client.get("/api/categories").json()["categories"]
    assert len(cats) >= 6

    exams = client.get("/api/exams").json()["exams"]
    assert any(e["slug"] == "upsc-civil-services" for e in exams)


def test_search_and_multi_filters(client: TestClient):
    r1 = client.get("/api/search?q=UPSC&year=2025&subject=general-studies")
    assert r1.status_code == 200
    items = r1.json()["items"]
    assert len(items) >= 1
    assert all(p["year"] == 2025 for p in items)

    r2 = client.get("/api/search?state=west-bengal&language=bn")
    assert r2.status_code == 200
    assert r2.json()["total"] >= 1

    sugg = client.get("/api/search/suggestions?q=UPSC")
    assert sugg.status_code == 200
    assert len(sugg.json()["suggestions"]) >= 1


def test_direct_resource_redirect_and_report(client: TestClient):
    papers = client.get("/api/papers?q=UPSC").json()["items"]
    pid = papers[0]["id"]

    dl = client.get(f"/api/papers/{pid}/file?mode=download", follow_redirects=False)
    assert dl.status_code == 302
    assert "upsc.gov.in" in dl.headers["location"]

    rep = client.post(
        "/api/reports",
        json={
            "paper_id": pid,
            "reporter_name": "Test Student",
            "reporter_email": "test@example.com",
            "reason": "Broken Link",
            "details": "Testing report creation workflow end-to-end.",
        },
    )
    assert rep.status_code == 201


def test_student_auth_bookmarks_and_rbac(client: TestClient):
    # Register new student
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Priya Nair",
            "email": "priya.nair@example.com",
            "password": "Password@123",
            "target_exam": "GATE",
        },
    )
    assert reg.status_code == 201

    # Student cannot access admin endpoints
    forbidden = client.get("/api/admin/analytics")
    assert forbidden.status_code == 403

    # Bookmark a paper
    papers = client.get("/api/papers").json()["items"]
    pid = papers[0]["id"]
    bm = client.post("/api/bookmarks", json={"paper_id": pid})
    assert bm.status_code == 201
    bms = client.get("/api/bookmarks").json()["bookmarks"]
    assert any(b["id"] == pid for b in bms)

    # Remove bookmark
    del_bm = client.delete(f"/api/bookmarks/{pid}")
    assert del_bm.status_code == 200

    # Student submission
    sub = client.post(
        "/api/submissions",
        data={
            "title": "GATE Mechanical Engineering Paper (2024)",
            "exam_name": "GATE",
            "year": "2024",
            "source_url": "https://gate2025.iitr.ac.in/",
        },
    )
    assert sub.status_code == 201

    # Logout
    assert client.post("/api/auth/logout").status_code == 200


def test_admin_workflow_upload_pdf_dedup_and_streaming(client: TestClient):
    login = client.post(
        "/api/auth/login",
        json={"email": "superadmin@questionbankindia.in", "password": "Admin@12345"},
    )
    assert login.status_code == 200

    # Admin pages render 200
    for apath in [
        "/admin",
        "/admin/papers",
        "/admin/papers/upload",
        "/admin/bulk-upload",
        "/admin/categories",
        "/admin/exams",
        "/admin/subjects",
        "/admin/states",
        "/admin/universities",
        "/admin/users",
        "/admin/submissions",
        "/admin/analytics",
        "/admin/reports",
        "/admin/settings",
    ]:
        assert client.get(apath).status_code == 200, f"Admin page failed: {apath}"

    # Invalid non-PDF rejected
    bad_up = client.post(
        "/api/admin/upload",
        files={"file": ("notpdf.pdf", b"NOT_A_PDF_HEADER", "application/pdf")},
    )
    assert bad_up.status_code == 400

    # Valid PDF upload succeeds
    sample_pdf = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
    up = client.post(
        "/api/admin/upload",
        files={"file": ("sample_exam_2026.pdf", sample_pdf, "application/pdf")},
    )
    assert up.status_code == 200
    meta = up.json()

    # Create paper with uploaded PDF
    cats = client.get("/api/categories").json()["categories"]
    exams = client.get("/api/exams").json()["exams"]
    created = client.post(
        "/api/admin/papers",
        json={
            "title": "Sample Local Verified Paper (2026)",
            "year": 2026,
            "exam_id": exams[0]["id"],
            "category_ids": [cats[0]["id"]],
            "uploaded_file_token": meta["storage_key"],
            "uploaded_file_name": meta["file_name"],
            "uploaded_file_size": meta["file_size"],
            "uploaded_file_checksum": meta["checksum"],
            "publication_status": "published",
            "verification_status": "verified",
        },
    )
    assert created.status_code == 201
    paper_id = created.json()["paper"]["id"]

    # Duplicate checksum upload must be rejected with 409
    dup_up = client.post(
        "/api/admin/upload",
        files={"file": ("dup.pdf", sample_pdf, "application/pdf")},
    )
    assert dup_up.status_code == 409

    # Byte-range PDF streaming works
    rng = client.get(
        f"/api/papers/{paper_id}/file?mode=preview",
        headers={"Range": "bytes=0-7"},
    )
    assert rng.status_code == 206
    assert rng.content == b"%PDF-1.4"

    # Bulk CSV upload works
    bulk = client.post(
        "/api/admin/bulk-upload",
        data={
            "csv_metadata": "title,exam,year,source_url\nUPSC Mains GS2 (2025),UPSC Civil Services,2025,https://upsc.gov.in/"
        },
    )
    assert bulk.status_code == 200
    assert bulk.json()["created_count"] == 1
