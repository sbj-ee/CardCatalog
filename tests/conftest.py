"""Synthetic library fixtures for CardCatalog tests (zero PII)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from cardcatalog.app import create_app
from cardcatalog.config import Settings
from cardcatalog.db import Database
from cardcatalog.scanner import scan_library


def make_pdf(
    path: Path,
    *,
    pages: int = 3,
    title: str | None = None,
    author: str | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    meta: dict[str, str] = {}
    if title is not None:
        meta["/Title"] = title
    if author is not None:
        meta["/Author"] = author
    if meta:
        writer.add_metadata(meta)
    with path.open("wb") as fh:
        writer.write(fh)


@pytest.fixture()
def synthetic_library(tmp_path: Path) -> Path:
    root = tmp_path / "library"
    root.mkdir()

    # Technical / public folders with real minimal PDFs
    make_pdf(
        root / "Engineering" / "RF_Circuit_Design_Handbook (2024).pdf",
        pages=12,
        title="RF Circuit Design Handbook",
        author="Alice Example",
    )
    make_pdf(
        root / "Networking" / "BGP_Routing_Operations (2023).pdf",
        pages=8,
        title="BGP Routing Operations",
        author="Bob Example",
    )
    make_pdf(
        root / "Computer Science" / "Systems_Programming_in_C (2022).pdf",
        pages=5,
        title="Systems Programming in C",
        author="Carol Example",
    )
    # Corrupt PDF to ensure scanner handles it gracefully
    (root / "Engineering" / "Corrupt_Manual (2021).pdf").write_bytes(b"not a real pdf")
    # Plain text / markdown reference
    (root / "Math").mkdir()
    (root / "Math" / "Linear_Algebra_Notes (2025).md").write_text(
        "# Eigenvalues\nSynthetic study note.\n", encoding="utf-8"
    )

    # Privacy-sensitive filename-only folders (with sentinel PDF metadata that MUST NEVER be read)
    make_pdf(
        root / "House" / "2026-property-survey.pdf",
        pages=4,
        title="SECRET_HOUSE_TITLE_NEVER_READ",
        author="SECRET_HOUSE_AUTHOR",
    )
    make_pdf(
        root / "Taxes" / "2025-tax-summary.pdf",
        pages=6,
        title="SECRET_TAX_TITLE_NEVER_READ",
        author="SECRET_TAX_AUTHOR",
    )
    make_pdf(
        root / "Health" / "annual-checkup-record.pdf",
        pages=2,
        title="SECRET_HEALTH_TITLE_NEVER_READ",
        author="SECRET_HEALTH_AUTHOR",
    )
    make_pdf(
        root / "Accounting" / "2026-ledger-export.pdf",
        pages=3,
        title="SECRET_ACCOUNTING_TITLE",
        author="SECRET_ACCOUNTING_AUTHOR",
    )
    make_pdf(
        root / "Product Documents" / "appliance-warranty-card.pdf",
        pages=1,
        title="SECRET_WARRANTY_TITLE",
        author="SECRET_WARRANTY_AUTHOR",
    )

    # Synology & hidden exclusions
    (root / "Engineering" / "@eaDir").mkdir()
    (root / "Engineering" / "@eaDir" / "thumb.jpg").write_bytes(b"junk")
    (root / "Engineering" / "@synoeastream").mkdir()
    (root / "Engineering" / "@synoeastream" / "stream.bin").write_bytes(b"junk")
    (root / "Engineering" / "@synoresource").mkdir()
    (root / "Engineering" / "@synoresource" / "res.bin").write_bytes(b"junk")
    (root / "Engineering" / ".DS_Store").write_bytes(b"junk")
    (root / ".claude").mkdir()
    (root / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    (root / ".hidden_folder").mkdir()
    (root / ".hidden_folder" / "ignored.pdf").write_bytes(b"ignored")

    return root


@pytest.fixture()
def settings(synthetic_library: Path, tmp_path: Path) -> Settings:
    return Settings(
        library_root=synthetic_library,
        db_path=tmp_path / "catalog.db",
    )


@pytest.fixture()
def scanned_db(settings: Settings) -> Database:
    db = Database(settings.db_path)
    scan_library(settings, db)
    return db


@pytest.fixture()
def client(settings: Settings, scanned_db: Database) -> TestClient:
    app = create_app(settings)
    return TestClient(app)
