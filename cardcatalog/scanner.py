"""Read-only library scanner with strict filename-only privacy enforcement."""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from cardcatalog.config import Settings
from cardcatalog.db import Database, utc_now_iso

_YEAR_RE = re.compile(r"(?:^|[^0-9])((?:19|20)\d{2})(?:[^0-9]|$)")
_GENERIC_PDF_TITLES = frozenset(
    {
        "untitled",
        "document",
        "microsoft word",
        "slide 1",
        "index",
        "noname",
        "output",
        "print",
    }
)


@dataclass
class ScanStats:
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    skipped: int = 0
    marked_missing: int = 0
    filename_only_count: int = 0
    total_seen: int = 0
    duration_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def is_excluded_name(name: str, exclude_names_lower: frozenset[str]) -> bool:
    """Return True if a file or folder name should be ignored."""
    if not name or name.startswith("."):
        return True
    return name.lower() in exclude_names_lower


def is_filename_only_path(
    rel_parts: tuple[str, ...],
    filename_only_folders_lower: frozenset[str],
) -> bool:
    """Return True if any directory component in rel_parts matches a filename-only folder."""
    folder_parts = rel_parts[:-1]
    return any(part.lower() in filename_only_folders_lower for part in folder_parts)


def parse_filename_metadata(filename: str) -> tuple[str, str, str]:
    """Derive clean (title, author, year) purely from a filename."""
    stem = Path(filename).stem
    year = ""

    paren_year = re.search(r"[\(\[]\s*((?:19|20)\d{2})\s*[\)\]]", stem)
    if paren_year:
        year = paren_year.group(1)
        stem = (stem[: paren_year.start()] + stem[paren_year.end() :]).strip()
    else:
        lead_year = re.match(r"^((?:19|20)\d{2})[-_\s]+(.+)$", stem)
        if lead_year:
            year = lead_year.group(1)
            stem = lead_year.group(2).strip()
        else:
            any_year = _YEAR_RE.search(stem)
            if any_year:
                year = any_year.group(1)

    normalized = re.sub(r"[_]+", " ", stem)
    normalized = re.sub(r"\s+", " ", normalized).strip(" -_")

    author = ""
    title = normalized or Path(filename).stem

    if " - " in normalized:
        left, right = normalized.split(" - ", 1)
        if left.strip() and right.strip():
            author = left.strip()
            title = right.strip()

    return title, author, year


def _clean_pdf_str(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    text = re.sub(r"\s+", " ", text)
    return text


def extract_pdf_metadata(file_path: Path) -> tuple[int | None, str, str]:
    """Extract non-invasive PDF metadata (page_count, title, author).

    MUST ONLY be called for non-filename-only files.
    """
    try:
        reader = PdfReader(str(file_path), strict=False)
        if reader.is_encrypted:
            return None, "", ""
        page_count = len(reader.pages)
        meta = reader.metadata
        pdf_title = ""
        pdf_author = ""
        if meta is not None:
            raw_title = _clean_pdf_str(getattr(meta, "title", None))
            if (
                raw_title
                and raw_title.lower() not in _GENERIC_PDF_TITLES
                and not raw_title.lower().endswith(".pdf")
                and len(raw_title) >= 2
            ):
                pdf_title = raw_title
            raw_author = _clean_pdf_str(getattr(meta, "author", None))
            if raw_author and len(raw_author) >= 2:
                pdf_author = raw_author
        return page_count, pdf_title, pdf_author
    except Exception:
        return None, "", ""


def scan_library(settings: Settings, db: Database) -> ScanStats:
    """Scan settings.library_root read-only and synchronize the SQLite catalog.

    - Strictly read-only on the library root.
    - Never opens or reads file contents in filename-only folders.
    - Never overwrites user-edited fields or user-only fields (notes, tags, status, edition, isbn).
    """
    start = time.monotonic()
    stats = ScanStats()
    root = settings.library_root.resolve()
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"Library root does not exist or is not a directory: {root}")

    db.init()
    exclude_lower = settings.exclude_names_lower
    fn_only_lower = settings.filename_only_folders_lower
    seen_paths: set[str] = set()
    now = utc_now_iso()

    with db.connect() as conn:
        existing_rows = {
            row["relative_path"]: row
            for row in conn.execute("SELECT * FROM cards").fetchall()
        }

        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dirnames[:] = sorted(
                d for d in dirnames if not is_excluded_name(d, exclude_lower)
            )
            current_dir = Path(dirpath)

            for fname in sorted(filenames):
                if is_excluded_name(fname, exclude_lower):
                    stats.skipped += 1
                    continue

                full_path = current_dir / fname
                if full_path.is_symlink():
                    try:
                        resolved_target = full_path.resolve(strict=True)
                        if not resolved_target.is_relative_to(root):
                            stats.skipped += 1
                            continue
                    except OSError:
                        stats.skipped += 1
                        continue

                try:
                    st = full_path.stat()
                except OSError:
                    stats.skipped += 1
                    continue

                rel_path_obj = full_path.relative_to(root)
                rel_parts = rel_path_obj.parts
                rel_path = rel_path_obj.as_posix()
                category = rel_parts[0] if len(rel_parts) > 1 else "General"
                ext = full_path.suffix.lower().lstrip(".") or "file"
                filename_only = is_filename_only_path(rel_parts, fn_only_lower)

                seen_paths.add(rel_path)
                stats.total_seen += 1
                if filename_only:
                    stats.filename_only_count += 1

                existing = existing_rows.get(rel_path)
                if existing is not None:
                    unchanged_file = (
                        existing["size_bytes"] == st.st_size
                        and abs(float(existing["mtime"]) - float(st.st_mtime)) < 1e-3
                        and bool(existing["filename_only"]) == filename_only
                        and not bool(existing["missing"])
                    )
                    if unchanged_file:
                        stats.unchanged += 1
                        continue

                    edited_fields: set[str] = set()
                    try:
                        parsed = json.loads(existing["user_edited_fields"] or "[]")
                        if isinstance(parsed, list):
                            edited_fields = {str(item) for item in parsed}
                    except json.JSONDecodeError:
                        edited_fields = set()

                    derived_title, derived_author, derived_year = parse_filename_metadata(fname)
                    page_count: int | None = None
                    if not filename_only and ext == "pdf":
                        page_count, pdf_title, pdf_author = extract_pdf_metadata(full_path)
                        if pdf_title:
                            derived_title = pdf_title
                        if pdf_author:
                            derived_author = pdf_author

                    new_title = (
                        existing["title"] if "title" in edited_fields else derived_title
                    )
                    new_author = (
                        existing["author"] if "author" in edited_fields else derived_author
                    )
                    new_year = (
                        existing["year"] if "year" in edited_fields else derived_year
                    )

                    conn.execute(
                        """
                        UPDATE cards
                        SET
                            filename = ?,
                            category = ?,
                            extension = ?,
                            size_bytes = ?,
                            mtime = ?,
                            filename_only = ?,
                            page_count = ?,
                            title = ?,
                            author = ?,
                            year = ?,
                            missing = 0,
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            fname,
                            category,
                            ext,
                            st.st_size,
                            st.st_mtime,
                            1 if filename_only else 0,
                            page_count,
                            new_title,
                            new_author,
                            new_year,
                            now,
                            existing["id"],
                        ),
                    )
                    stats.updated += 1
                else:
                    derived_title, derived_author, derived_year = parse_filename_metadata(fname)
                    page_count = None
                    if not filename_only and ext == "pdf":
                        page_count, pdf_title, pdf_author = extract_pdf_metadata(full_path)
                        if pdf_title:
                            derived_title = pdf_title
                        if pdf_author:
                            derived_author = pdf_author

                    conn.execute(
                        """
                        INSERT INTO cards (
                            relative_path, filename, category, extension,
                            size_bytes, mtime, filename_only, page_count,
                            title, author, year, edition, isbn,
                            status, tags, notes, user_edited, user_edited_fields,
                            missing, created_at, updated_at
                        ) VALUES (
                            ?, ?, ?, ?,
                            ?, ?, ?, ?,
                            ?, ?, ?, '', '',
                            'Unread', '', '', 0, '[]',
                            0, ?, ?
                        )
                        """,
                        (
                            rel_path,
                            fname,
                            category,
                            ext,
                            st.st_size,
                            st.st_mtime,
                            1 if filename_only else 0,
                            page_count,
                            derived_title,
                            derived_author,
                            derived_year,
                            now,
                            now,
                        ),
                    )
                    stats.added += 1

        for rel_path, existing in existing_rows.items():
            if rel_path not in seen_paths and not bool(existing["missing"]):
                conn.execute(
                    "UPDATE cards SET missing = 1, updated_at = ? WHERE id = ?",
                    (now, existing["id"]),
                )
                stats.marked_missing += 1

    stats.duration_ms = int((time.monotonic() - start) * 1000)
    return stats
