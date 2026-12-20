"""Configuration helpers for CardCatalog."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_FILENAME_ONLY_FOLDERS: tuple[str, ...] = (
    "House",
    "Health",
    "Taxes",
    "Accounting",
    "Product Documents",
)

DEFAULT_EXCLUDE_NAMES: tuple[str, ...] = (
    "@eaDir",
    "@synoeastream",
    "@synoresource",
    ".DS_Store",
    ".claude",
)


def _parse_csv_env(raw: str | None, default: tuple[str, ...]) -> tuple[str, ...]:
    if raw is None:
        return default
    items = [item.strip() for item in raw.split(",") if item.strip()]
    return tuple(items)


@dataclass(frozen=True)
class Settings:
    """Application configuration loaded from environment variables."""

    library_root: Path
    db_path: Path
    filename_only_folders: tuple[str, ...] = field(
        default_factory=lambda: DEFAULT_FILENAME_ONLY_FOLDERS
    )
    exclude_names: tuple[str, ...] = field(default_factory=lambda: DEFAULT_EXCLUDE_NAMES)
    host: str = "127.0.0.1"
    port: int = 8080

    @property
    def filename_only_folders_lower(self) -> frozenset[str]:
        return frozenset(name.lower() for name in self.filename_only_folders)

    @property
    def exclude_names_lower(self) -> frozenset[str]:
        return frozenset(name.lower() for name in self.exclude_names)

    @classmethod
    def from_env(cls) -> Settings:
        library_root = Path(os.environ.get("CARDCATALOG_LIBRARY_ROOT", "/srv/library"))
        db_path = Path(os.environ.get("CARDCATALOG_DB_PATH", "./cardcatalog.db"))
        filename_only = _parse_csv_env(
            os.environ.get("CARDCATALOG_FILENAME_ONLY_FOLDERS"),
            DEFAULT_FILENAME_ONLY_FOLDERS,
        )
        exclude_names = _parse_csv_env(
            os.environ.get("CARDCATALOG_EXCLUDE_NAMES"),
            DEFAULT_EXCLUDE_NAMES,
        )
        host = os.environ.get("CARDCATALOG_HOST", "127.0.0.1")
        port = int(os.environ.get("CARDCATALOG_PORT", "8080"))
        return cls(
            library_root=library_root,
            db_path=db_path,
            filename_only_folders=filename_only,
            exclude_names=exclude_names,
            host=host,
            port=port,
        )
