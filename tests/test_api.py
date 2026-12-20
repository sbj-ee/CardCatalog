"""REST API tests for CardCatalog (CRUD, notes FTS5 search, filters, view/download security)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from cardcatalog.app import resolve_safe_library_path
from cardcatalog.config import Settings
from cardcatalog.db import Database


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["version"] == "0.1.0"
    assert body["card_count"] == 10
    assert body["library_root_exists"] is True


def test_notes_crud_fts_search_and_rescan_preservation(client: TestClient) -> None:
    cards = client.get("/api/cards").json()["items"]
    target = next(c for c in cards if c["category"] == "Networking")

    patch_res = client.patch(
        f"/api/cards/{target['id']}",
        json={
            "status": "Reading",
            "tags": "bgp, routing, asn",
            "notes": "See route-reflector convergence example on page 4 (zinfandel-sentinel).",
        },
    )
    assert patch_res.status_code == 200
    updated = patch_res.json()
    assert updated["status"] == "Reading"
    assert updated["user_edited"] is True
    assert "notes" in updated["user_edited_fields"]

    # Instant FTS5 search must match text inside notes!
    search_res = client.get("/api/cards", params={"q": "zinfandel"})
    assert search_res.status_code == 200
    hits = search_res.json()["items"]
    assert len(hits) == 1
    assert hits[0]["id"] == target["id"]

    # Rescan via API must preserve notes and keep FTS5 search working
    scan_res = client.post("/api/scan")
    assert scan_res.status_code == 200
    after_res = client.get("/api/cards", params={"q": "zinfandel"})
    assert after_res.status_code == 200
    assert len(after_res.json()["items"]) == 1
    assert "route-reflector convergence" in after_res.json()["items"][0]["notes"]


def test_index_by_az_category_status_and_tag_filters(client: TestClient) -> None:
    # By Title letter 'R' -> RF Circuit Design Handbook
    res = client.get("/api/cards", params={"index_by": "title", "letter": "R"})
    assert res.status_code == 200
    titles = [c["title"] for c in res.json()["items"]]
    assert "RF Circuit Design Handbook" in titles

    # By Author letter 'B' -> Bob Example
    res_auth = client.get("/api/cards", params={"index_by": "author", "letter": "B"})
    assert res_auth.status_code == 200
    authors = [c["author"] for c in res_auth.json()["items"]]
    assert "Bob Example" in authors

    # By Subject letter 'N' -> Networking
    res_sub = client.get("/api/cards", params={"index_by": "subject", "letter": "N"})
    assert res_sub.status_code == 200
    assert all(c["category"] == "Networking" for c in res_sub.json()["items"])

    # Invalid status rejected
    bad = client.get("/api/cards", params={"status": "NonExistent"})
    assert bad.status_code == 400


def test_view_and_download_headers(client: TestClient) -> None:
    cards = client.get("/api/cards", params={"category": "Engineering"}).json()["items"]
    rf = next(c for c in cards if c["filename"].startswith("RF_Circuit"))

    view_res = client.get(f"/api/cards/{rf['id']}/view")
    assert view_res.status_code == 200
    assert view_res.headers["content-type"].startswith("application/pdf")
    assert "inline;" in view_res.headers["content-disposition"]
    assert view_res.headers["x-content-type-options"] == "nosniff"
    assert view_res.content.startswith(b"%PDF-")

    dl_res = client.get(f"/api/cards/{rf['id']}/download")
    assert dl_res.status_code == 200
    assert "attachment;" in dl_res.headers["content-disposition"]


def test_path_traversal_and_escaping_symlink_blocked(
    client: TestClient, settings: Settings, scanned_db: Database, tmp_path: Path
) -> None:
    outside = tmp_path / "outside-secret.txt"
    outside.write_text("top secret", encoding="utf-8")

    # Direct helper checks
    for bad_path in ("../outside-secret.txt", "/etc/passwd", "Engineering/\x00evil.pdf"):
        with pytest.raises(HTTPException) as exc_info:
            resolve_safe_library_path(settings.library_root, bad_path)
        assert exc_info.value.status_code == 403

    # Symlink inside library pointing outside root must be rejected
    escape_link = settings.library_root / "Engineering" / "escape.pdf"
    escape_link.symlink_to(outside)
    with pytest.raises(HTTPException) as exc_info:
        resolve_safe_library_path(settings.library_root, "Engineering/escape.pdf")
    assert exc_info.value.status_code == 403

    # Even if a DB row were tampered with, /view and /download refuse traversal
    with scanned_db.connect() as conn:
        conn.execute(
            """
            INSERT INTO cards (
                relative_path, filename, category, extension, size_bytes, mtime,
                filename_only, page_count, title, author, year, edition, isbn,
                status, tags, notes, user_edited, user_edited_fields, missing,
                created_at, updated_at
            ) VALUES (
                '../outside-secret.txt', 'outside-secret.txt', 'Evil', 'txt', 10, 0,
                0, NULL, 'Evil', '', '', '', '', 'Unread', '', '', 0, '[]', 0,
                '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00'
            )
            """
        )
        tampered_id = conn.execute(
            "SELECT id FROM cards WHERE relative_path = '../outside-secret.txt'"
        ).fetchone()["id"]

    assert client.get(f"/api/cards/{tampered_id}/view").status_code == 403
    assert client.get(f"/api/cards/{tampered_id}/download").status_code == 403


def test_categories_and_stats_endpoints(client: TestClient) -> None:
    cats = client.get("/api/categories").json()
    by_cat = {c["category"]: c for c in cats}
    assert by_cat["House"]["filename_only"] is True
    assert by_cat["Taxes"]["filename_only"] is True
    assert by_cat["Engineering"]["filename_only"] is False

    stats = client.get("/api/stats").json()
    assert stats["active_cards"] == 10
    assert stats["filename_only_cards"] == 5
    assert stats["by_extension"]["pdf"] >= 8
