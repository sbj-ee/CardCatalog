"""FastAPI application and REST API for CardCatalog."""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from cardcatalog import __version__
from cardcatalog.config import Settings
from cardcatalog.db import VALID_STATUSES, Database
from cardcatalog.scanner import scan_library

STATIC_DIR = Path(__file__).parent / "static"


class CardUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    author: str | None = Field(default=None, max_length=300)
    year: str | None = Field(default=None, max_length=32)
    edition: str | None = Field(default=None, max_length=120)
    isbn: str | None = Field(default=None, max_length=64)
    status: str | None = Field(default=None)
    tags: str | list[str] | None = Field(default=None)
    notes: str | None = Field(default=None, max_length=20000)


def resolve_safe_library_path(library_root: Path, relative_path: str) -> Path:
    """Resolve relative_path strictly inside library_root, blocking traversal/symlinks."""
    if not relative_path or "\x00" in relative_path:
        raise HTTPException(status_code=403, detail="Invalid file path.")

    rel = Path(relative_path)
    if rel.is_absolute() or ".." in rel.parts:
        raise HTTPException(status_code=403, detail="Path traversal is not permitted.")

    root_resolved = library_root.resolve()
    candidate = root_resolved / rel
    try:
        resolved = candidate.resolve(strict=True)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="File not found on disk.") from exc
    except OSError as exc:
        raise HTTPException(status_code=403, detail="File cannot be accessed.") from exc

    if not resolved.is_relative_to(root_resolved) or not resolved.is_file():
        raise HTTPException(status_code=403, detail="File lies outside the library root.")

    return resolved


def _safe_header_filename(filename: str) -> str:
    return filename.replace('"', "").replace("\r", "").replace("\n", "")


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings.from_env()
    db = Database(cfg.db_path)
    db.init()

    app = FastAPI(
        title="CardCatalog",
        version=__version__,
        description="Self-hosted classic library card catalog and Rolodex web app.",
    )
    app.state.settings = cfg
    app.state.db = db

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "db": "ok",
            "card_count": db.card_count(),
            "library_root_exists": cfg.library_root.exists(),
        }

    @app.get("/api/cards")
    def list_cards(
        q: str | None = Query(default=None),
        category: str | None = Query(default=None),
        letter: str | None = Query(default=None),
        index_by: str = Query(default="title", pattern="^(title|author|subject)$"),
        status: str | None = Query(default=None),
        tag: str | None = Query(default=None),
        filename_only: bool | None = Query(default=None),
        include_missing: bool = Query(default=False),
        sort: str | None = Query(default=None),
        limit: int = Query(default=200, ge=1, le=5000),
        offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        if status and status not in VALID_STATUSES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid status. Valid values: {', '.join(VALID_STATUSES)}",
            )
        return db.query_cards(
            q=q,
            category=category,
            letter=letter,
            index_by=index_by,
            status=status,
            tag=tag,
            filename_only=filename_only,
            include_missing=include_missing,
            sort=sort,
            limit=limit,
            offset=offset,
        )

    @app.get("/api/cards/{card_id}")
    def get_card(card_id: int) -> dict[str, Any]:
        card = db.get_card(card_id)
        if card is None:
            raise HTTPException(status_code=404, detail="Card not found.")
        return card

    @app.patch("/api/cards/{card_id}")
    def patch_card(card_id: int, payload: CardUpdate) -> dict[str, Any]:
        updates = payload.model_dump(exclude_unset=True)
        try:
            card = db.update_card(card_id, updates)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if card is None:
            raise HTTPException(status_code=404, detail="Card not found.")
        return card

    @app.get("/api/cards/{card_id}/view")
    def view_card_file(card_id: int) -> FileResponse:
        card = db.get_card(card_id)
        if card is None:
            raise HTTPException(status_code=404, detail="Card not found.")
        file_path = resolve_safe_library_path(cfg.library_root, card["relative_path"])
        media_type, _ = mimetypes.guess_type(file_path.name)
        if file_path.suffix.lower() == ".pdf":
            media_type = "application/pdf"
        media_type = media_type or "application/octet-stream"
        safe_name = _safe_header_filename(file_path.name)
        return FileResponse(
            path=file_path,
            media_type=media_type,
            headers={
                "Content-Disposition": f'inline; filename="{safe_name}"',
                "X-Content-Type-Options": "nosniff",
            },
        )

    @app.get("/api/cards/{card_id}/download")
    def download_card_file(card_id: int) -> FileResponse:
        card = db.get_card(card_id)
        if card is None:
            raise HTTPException(status_code=404, detail="Card not found.")
        file_path = resolve_safe_library_path(cfg.library_root, card["relative_path"])
        media_type, _ = mimetypes.guess_type(file_path.name)
        media_type = media_type or "application/octet-stream"
        safe_name = _safe_header_filename(file_path.name)
        return FileResponse(
            path=file_path,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{safe_name}"',
                "X-Content-Type-Options": "nosniff",
            },
        )

    @app.get("/api/categories")
    def list_categories() -> list[dict[str, Any]]:
        return db.get_categories()

    @app.get("/api/stats")
    def get_stats() -> dict[str, Any]:
        return db.get_stats()

    @app.post("/api/scan")
    def trigger_scan() -> dict[str, Any]:
        try:
            stats = scan_library(cfg, db)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return stats.to_dict()

    @app.get("/favicon.svg", include_in_schema=False)
    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> FileResponse:
        return FileResponse(STATIC_DIR / "favicon.svg", media_type="image/svg+xml")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html", media_type="text/html")

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    return app


def app_factory() -> FastAPI:
    return create_app()
