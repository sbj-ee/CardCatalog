"""SQLite + FTS5 storage layer for CardCatalog."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

VALID_STATUSES: tuple[str, ...] = (
    "Unread",
    "Reading",
    "Read",
    "Reference",
    "Skipped",
)

EDITABLE_FIELDS: tuple[str, ...] = (
    "title",
    "author",
    "year",
    "edition",
    "isbn",
    "status",
    "tags",
    "notes",
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    relative_path TEXT NOT NULL UNIQUE,
    filename TEXT NOT NULL,
    category TEXT NOT NULL,
    extension TEXT NOT NULL,
    size_bytes INTEGER NOT NULL DEFAULT 0,
    mtime REAL NOT NULL DEFAULT 0,
    filename_only INTEGER NOT NULL DEFAULT 0,
    page_count INTEGER,
    title TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT '',
    year TEXT NOT NULL DEFAULT '',
    edition TEXT NOT NULL DEFAULT '',
    isbn TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Unread',
    tags TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    user_edited INTEGER NOT NULL DEFAULT 0,
    user_edited_fields TEXT NOT NULL DEFAULT '[]',
    missing INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cards_category ON cards(category);
CREATE INDEX IF NOT EXISTS idx_cards_status ON cards(status);
CREATE INDEX IF NOT EXISTS idx_cards_title ON cards(title COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_cards_author ON cards(author COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_cards_missing ON cards(missing);
CREATE INDEX IF NOT EXISTS idx_cards_filename_only ON cards(filename_only);

CREATE VIRTUAL TABLE IF NOT EXISTS cards_fts USING fts5(
    title,
    author,
    filename,
    relative_path,
    category,
    year,
    edition,
    isbn,
    tags,
    notes,
    content='cards',
    content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS cards_ai AFTER INSERT ON cards BEGIN
    INSERT INTO cards_fts(
        rowid, title, author, filename, relative_path, category,
        year, edition, isbn, tags, notes
    ) VALUES (
        new.id, new.title, new.author, new.filename, new.relative_path, new.category,
        new.year, new.edition, new.isbn, new.tags, new.notes
    );
END;

CREATE TRIGGER IF NOT EXISTS cards_ad AFTER DELETE ON cards BEGIN
    INSERT INTO cards_fts(
        cards_fts, rowid, title, author, filename, relative_path, category,
        year, edition, isbn, tags, notes
    ) VALUES (
        'delete', old.id, old.title, old.author, old.filename, old.relative_path, old.category,
        old.year, old.edition, old.isbn, old.tags, old.notes
    );
END;

CREATE TRIGGER IF NOT EXISTS cards_au AFTER UPDATE ON cards BEGIN
    INSERT INTO cards_fts(
        cards_fts, rowid, title, author, filename, relative_path, category,
        year, edition, isbn, tags, notes
    ) VALUES (
        'delete', old.id, old.title, old.author, old.filename, old.relative_path, old.category,
        old.year, old.edition, old.isbn, old.tags, old.notes
    );
    INSERT INTO cards_fts(
        rowid, title, author, filename, relative_path, category,
        year, edition, isbn, tags, notes
    ) VALUES (
        new.id, new.title, new.author, new.filename, new.relative_path, new.category,
        new.year, new.edition, new.isbn, new.tags, new.notes
    );
END;
"""


def utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def normalize_tags(raw: str | list[str]) -> str:
    if isinstance(raw, list):
        tokens = [str(item).strip() for item in raw]
    else:
        tokens = [part.strip() for part in str(raw).split(",")]
    seen: set[str] = set()
    cleaned: list[str] = []
    for token in tokens:
        if not token:
            continue
        key = token.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(token)
    return ", ".join(cleaned)


def _build_fts_query(raw: str) -> str | None:
    terms = re.findall(r"[0-9A-Za-z_]+", raw.strip())
    if not terms:
        return None
    return " ".join(f'"{term}"*' for term in terms)


def row_to_card(row: sqlite3.Row) -> dict[str, Any]:
    edited_fields: list[str]
    try:
        parsed = json.loads(row["user_edited_fields"] or "[]")
        edited_fields = [str(item) for item in parsed] if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        edited_fields = []

    tags_str = row["tags"] or ""
    tag_list = [t.strip() for t in tags_str.split(",") if t.strip()]

    return {
        "id": row["id"],
        "relative_path": row["relative_path"],
        "filename": row["filename"],
        "category": row["category"],
        "extension": row["extension"],
        "size_bytes": row["size_bytes"],
        "mtime": row["mtime"],
        "filename_only": bool(row["filename_only"]),
        "page_count": row["page_count"],
        "title": row["title"],
        "author": row["author"],
        "year": row["year"],
        "edition": row["edition"],
        "isbn": row["isbn"],
        "status": row["status"],
        "tags": tags_str,
        "tag_list": tag_list,
        "notes": row["notes"],
        "user_edited": bool(row["user_edited"]),
        "user_edited_fields": edited_fields,
        "missing": bool(row["missing"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


class Database:
    """SQLite database wrapper with WAL mode and FTS5 instant search."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)

    def init(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA busy_timeout=5000;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def card_count(self, include_missing: bool = False) -> int:
        sql = "SELECT COUNT(*) AS cnt FROM cards"
        if not include_missing:
            sql += " WHERE missing = 0"
        with self.connect() as conn:
            row = conn.execute(sql).fetchone()
            return int(row["cnt"]) if row else 0

    def get_card(self, card_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM cards WHERE id = ?", (card_id,)).fetchone()
            return row_to_card(row) if row else None

    def update_card(self, card_id: int, updates: dict[str, Any]) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM cards WHERE id = ?", (card_id,)).fetchone()
            if row is None:
                return None

            existing_edited: set[str] = set()
            try:
                parsed = json.loads(row["user_edited_fields"] or "[]")
                if isinstance(parsed, list):
                    existing_edited = {str(x) for x in parsed}
            except json.JSONDecodeError:
                existing_edited = set()

            assignments: list[str] = []
            params: list[Any] = []

            for field_name in EDITABLE_FIELDS:
                if field_name not in updates:
                    continue
                val = updates[field_name]
                if val is None:
                    val = ""
                if field_name == "status":
                    val = str(val).strip()
                    if val not in VALID_STATUSES:
                        raise ValueError(
                            f"Invalid status {val!r}. Must be one of: {', '.join(VALID_STATUSES)}"
                        )
                elif field_name == "tags":
                    val = normalize_tags(val)
                elif field_name == "notes":
                    val = str(val)
                else:
                    val = str(val).strip()

                if field_name == "title" and not val:
                    raise ValueError("Title cannot be empty.")

                assignments.append(f"{field_name} = ?")
                params.append(val)
                existing_edited.add(field_name)

            if not assignments:
                return row_to_card(row)

            now = utc_now_iso()
            assignments.extend(
                [
                    "user_edited = 1",
                    "user_edited_fields = ?",
                    "updated_at = ?",
                ]
            )
            params.extend([json.dumps(sorted(existing_edited)), now, card_id])

            conn.execute(
                f"UPDATE cards SET {', '.join(assignments)} WHERE id = ?",
                params,
            )
            updated = conn.execute("SELECT * FROM cards WHERE id = ?", (card_id,)).fetchone()
            return row_to_card(updated) if updated else None

    def query_cards(
        self,
        *,
        q: str | None = None,
        category: str | None = None,
        letter: str | None = None,
        index_by: str = "title",
        status: str | None = None,
        tag: str | None = None,
        filename_only: bool | None = None,
        include_missing: bool = False,
        sort: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> dict[str, Any]:
        limit = max(1, min(int(limit), 5000))
        offset = max(0, int(offset))

        index_col_map = {
            "title": "c.title",
            "author": "CASE WHEN TRIM(c.author) != '' THEN c.author ELSE c.title END",
            "subject": "c.category",
        }
        index_key = index_by if index_by in index_col_map else "title"
        index_expr = index_col_map[index_key]

        joins: list[str] = []
        where: list[str] = []
        params: list[Any] = []

        if not include_missing:
            where.append("c.missing = 0")

        if category:
            where.append("c.category = ?")
            params.append(category)

        if status:
            where.append("c.status = ?")
            params.append(status)

        if filename_only is not None:
            where.append("c.filename_only = ?")
            params.append(1 if filename_only else 0)

        if tag:
            tag_clean = tag.strip().lower()
            if tag_clean:
                where.append(
                    "LOWER(',' || REPLACE(c.tags, ', ', ',') || ',') LIKE ?"
                )
                params.append(f"%,{tag_clean},%")

        if letter:
            ltr = letter.strip().upper()
            if ltr == "#":
                where.append(
                    f"NOT (UPPER(SUBSTR(LTRIM({index_expr}), 1, 1)) BETWEEN 'A' AND 'Z')"
                )
            elif len(ltr) == 1 and "A" <= ltr <= "Z":
                where.append(f"UPPER(SUBSTR(LTRIM({index_expr}), 1, 1)) = ?")
                params.append(ltr)

        fts_query = _build_fts_query(q) if q else None
        if fts_query:
            joins.append("JOIN cards_fts ON cards_fts.rowid = c.id")
            where.append("cards_fts MATCH ?")
            params.append(fts_query)
        elif q and q.strip():
            like_val = f"%{q.strip()}%"
            where.append(
                "("
                "c.title LIKE ? OR c.author LIKE ? OR c.filename LIKE ? "
                "OR c.category LIKE ? OR c.tags LIKE ? OR c.notes LIKE ? "
                "OR c.isbn LIKE ? OR c.year LIKE ?"
                ")"
            )
            params.extend([like_val] * 8)

        sort_map = {
            "title": "c.title COLLATE NOCASE ASC, c.id ASC",
            "author": (
                "CASE WHEN TRIM(c.author) = '' THEN 1 ELSE 0 END ASC, "
                "c.author COLLATE NOCASE ASC, c.title COLLATE NOCASE ASC"
            ),
            "subject": "c.category COLLATE NOCASE ASC, c.title COLLATE NOCASE ASC",
            "year_desc": (
                "CASE WHEN TRIM(c.year) = '' THEN 1 ELSE 0 END ASC, "
                "c.year DESC, c.title COLLATE NOCASE ASC"
            ),
            "year_asc": (
                "CASE WHEN TRIM(c.year) = '' THEN 1 ELSE 0 END ASC, "
                "c.year ASC, c.title COLLATE NOCASE ASC"
            ),
            "mtime_desc": "c.mtime DESC, c.title COLLATE NOCASE ASC",
            "updated_desc": "c.updated_at DESC, c.id DESC",
        }
        effective_sort = sort if sort in sort_map else index_key
        order_by = sort_map[effective_sort]

        join_sql = " ".join(joins)
        where_sql = f"WHERE {' AND '.join(where)}" if where else ""

        with self.connect() as conn:
            total_row = conn.execute(
                f"SELECT COUNT(*) AS cnt FROM cards c {join_sql} {where_sql}",
                params,
            ).fetchone()
            total = int(total_row["cnt"]) if total_row else 0

            rows = conn.execute(
                f"SELECT c.* FROM cards c {join_sql} {where_sql} "
                f"ORDER BY {order_by} LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()

        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "index_by": index_key,
            "items": [row_to_card(row) for row in rows],
        }

    def get_categories(self, include_missing: bool = False) -> list[dict[str, Any]]:
        where = "" if include_missing else "WHERE missing = 0"
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT
                    category,
                    COUNT(*) AS count,
                    MAX(filename_only) AS filename_only,
                    SUM(CASE WHEN status = 'Unread' THEN 1 ELSE 0 END) AS unread_count
                FROM cards
                {where}
                GROUP BY category
                ORDER BY category COLLATE NOCASE ASC
                """
            ).fetchall()
        return [
            {
                "category": row["category"],
                "count": int(row["count"]),
                "filename_only": bool(row["filename_only"]),
                "unread_count": int(row["unread_count"] or 0),
            }
            for row in rows
        ]

    def get_stats(self) -> dict[str, Any]:
        with self.connect() as conn:
            summary = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_cards,
                    SUM(CASE WHEN missing = 0 THEN 1 ELSE 0 END) AS active_cards,
                    SUM(CASE WHEN missing = 1 THEN 1 ELSE 0 END) AS missing_cards,
                    SUM(CASE WHEN missing = 0 AND filename_only = 1 THEN 1 ELSE 0 END)
                        AS filename_only_cards,
                    SUM(CASE WHEN missing = 0 AND user_edited = 1 THEN 1 ELSE 0 END)
                        AS edited_cards,
                    SUM(CASE WHEN missing = 0 AND TRIM(notes) != '' THEN 1 ELSE 0 END)
                        AS noted_cards,
                    COALESCE(SUM(CASE WHEN missing = 0 THEN size_bytes ELSE 0 END), 0)
                        AS total_bytes
                FROM cards
                """
            ).fetchone()

            by_status = {
                row["status"]: int(row["cnt"])
                for row in conn.execute(
                    "SELECT status, COUNT(*) AS cnt FROM cards WHERE missing = 0 GROUP BY status"
                ).fetchall()
            }
            by_extension = {
                row["extension"]: int(row["cnt"])
                for row in conn.execute(
                    """
                    SELECT extension, COUNT(*) AS cnt
                    FROM cards
                    WHERE missing = 0
                    GROUP BY extension
                    ORDER BY cnt DESC
                    """
                ).fetchall()
            }
            by_category = {
                row["category"]: int(row["cnt"])
                for row in conn.execute(
                    """
                    SELECT category, COUNT(*) AS cnt
                    FROM cards
                    WHERE missing = 0
                    GROUP BY category
                    ORDER BY category COLLATE NOCASE ASC
                    """
                ).fetchall()
            }

        return {
            "total_cards": int(summary["total_cards"] or 0),
            "active_cards": int(summary["active_cards"] or 0),
            "missing_cards": int(summary["missing_cards"] or 0),
            "filename_only_cards": int(summary["filename_only_cards"] or 0),
            "edited_cards": int(summary["edited_cards"] or 0),
            "noted_cards": int(summary["noted_cards"] or 0),
            "total_bytes": int(summary["total_bytes"] or 0),
            "by_status": by_status,
            "by_extension": by_extension,
            "by_category": by_category,
        }
