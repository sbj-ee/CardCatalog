"""Tests for the read-only scanner, exclusions, privacy rules, and rescan preservation."""

from __future__ import annotations

import builtins
import os

import pytest

from cardcatalog.config import Settings
from cardcatalog.db import Database
from cardcatalog.scanner import parse_filename_metadata, scan_library


def test_exclusions_skip_synology_and_hidden(settings: Settings) -> None:
    db = Database(settings.db_path)
    stats = scan_library(settings, db)

    assert stats.total_seen == 10
    assert stats.added == 10
    assert stats.filename_only_count == 5

    res = db.query_cards(limit=100)
    paths = [item["relative_path"] for item in res["items"]]
    forbidden_names = (
        "@eaDir", "@synoeastream", "@synoresource", ".DS_Store", ".claude", ".hidden"
    )
    for forbidden in forbidden_names:
        assert not any(forbidden in p for p in paths)


def test_strict_filename_only_privacy_never_opens_files(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened_paths: list[str] = []
    real_open = builtins.open

    def spy_open(file, *args, **kwargs):
        try:
            opened_paths.append(os.fspath(file))
        except TypeError:
            pass
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", spy_open)

    db = Database(settings.db_path)
    scan_library(settings, db)

    private_folders = ("House", "Taxes", "Health", "Accounting", "Product Documents")
    for opened in opened_paths:
        for folder in private_folders:
            assert f"/{folder}/" not in opened.replace("\\", "/"), (
                f"Scanner MUST NEVER open files in filename-only folder {folder!r}: {opened}"
            )

    private_cards = db.query_cards(filename_only=True, limit=50)["items"]
    assert len(private_cards) == 5
    for card in private_cards:
        assert card["filename_only"] is True
        assert card["page_count"] is None
        assert "SECRET_" not in card["title"]
        assert "SECRET_" not in card["author"]


def test_filename_only_unreadable_file_still_cataloged(settings: Settings) -> None:
    locked = settings.library_root / "Health" / "locked-private-doc.pdf"
    locked.write_bytes(b"%PDF-1.4\nfake\n")
    locked.chmod(0o000)
    try:
        db = Database(settings.db_path)
        scan_library(settings, db)
        cards = db.query_cards(category="Health", limit=50)["items"]
        names = {c["filename"]: c for c in cards}
        assert "locked-private-doc.pdf" in names
        assert names["locked-private-doc.pdf"]["filename_only"] is True
        assert names["locked-private-doc.pdf"]["page_count"] is None
    finally:
        locked.chmod(0o644)


def test_technical_pdf_metadata_extracted(settings: Settings) -> None:
    db = Database(settings.db_path)
    scan_library(settings, db)

    eng_cards = db.query_cards(category="Engineering", limit=50)["items"]
    by_name = {c["filename"]: c for c in eng_cards}

    rf = by_name["RF_Circuit_Design_Handbook (2024).pdf"]
    assert rf["filename_only"] is False
    assert rf["page_count"] == 12
    assert rf["title"] == "RF Circuit Design Handbook"
    assert rf["author"] == "Alice Example"
    assert rf["year"] == "2024"

    # Corrupt PDF should still be cataloged cleanly with filename fallback
    corrupt = by_name["Corrupt_Manual (2021).pdf"]
    assert corrupt["page_count"] is None
    assert corrupt["title"] == "Corrupt Manual"
    assert corrupt["year"] == "2021"


def test_rescan_preserves_user_edits_and_notes(settings: Settings) -> None:
    db = Database(settings.db_path)
    scan_library(settings, db)

    rf = db.query_cards(q="RF Circuit", limit=10)["items"][0]
    card_id = rf["id"]

    updated = db.update_card(
        card_id,
        {
            "title": "My Custom RF Reference",
            "author": "A. Example, PhD",
            "year": "2025",
            "edition": "4th ed.",
            "isbn": "978-0-00-000001-0",
            "status": "Reference",
            "tags": "rf, smith-chart, antennas",
            "notes": "Chapter 5 impedance matching equations are gold.\nCheck appendix B.",
        },
    )
    assert updated is not None
    assert updated["user_edited"] is True

    # Simulate file update on disk (new mtime + size)
    target = settings.library_root / rf["relative_path"]
    target.write_bytes(target.read_bytes() + b"\n% updated comment\n")
    new_mtime = target.stat().st_mtime + 10
    os.utime(target, (new_mtime, new_mtime))

    stats = scan_library(settings, db)
    assert stats.updated >= 1

    after = db.get_card(card_id)
    assert after is not None
    assert after["title"] == "My Custom RF Reference"
    assert after["author"] == "A. Example, PhD"
    assert after["year"] == "2025"
    assert after["edition"] == "4th ed."
    assert after["isbn"] == "978-0-00-000001-0"
    assert after["status"] == "Reference"
    assert after["tags"] == "rf, smith-chart, antennas"
    assert after["notes"] == "Chapter 5 impedance matching equations are gold.\nCheck appendix B."
    assert after["size_bytes"] == target.stat().st_size


def test_missing_file_marked_not_deleted_preserving_notes(settings: Settings) -> None:
    db = Database(settings.db_path)
    scan_library(settings, db)

    note_card = db.query_cards(category="Math", limit=10)["items"][0]
    db.update_card(note_card["id"], {"notes": "Keep this note even if NAS unmounts."})

    disk_file = settings.library_root / note_card["relative_path"]
    saved_bytes = disk_file.read_bytes()
    disk_file.unlink()

    stats = scan_library(settings, db)
    assert stats.marked_missing == 1

    missing_card = db.get_card(note_card["id"])
    assert missing_card is not None
    assert missing_card["missing"] is True
    assert missing_card["notes"] == "Keep this note even if NAS unmounts."

    # Restore file and rescan
    disk_file.write_bytes(saved_bytes)
    scan_library(settings, db)
    restored = db.get_card(note_card["id"])
    assert restored is not None
    assert restored["missing"] is False
    assert restored["notes"] == "Keep this note even if NAS unmounts."


def test_parse_filename_metadata() -> None:
    title, author, year = parse_filename_metadata("Jane Example - Antenna Theory (2023).pdf")
    assert title == "Antenna Theory"
    assert author == "Jane Example"
    assert year == "2023"

    t2, a2, y2 = parse_filename_metadata("2026-property-survey.pdf")
    assert t2 == "property-survey"
    assert a2 == ""
    assert y2 == "2026"
