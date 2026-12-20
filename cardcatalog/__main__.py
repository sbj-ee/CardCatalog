"""CLI entry point for CardCatalog (python -m cardcatalog scan|serve)."""

from __future__ import annotations

import argparse
import json
import sys

import uvicorn
from dotenv import load_dotenv

from cardcatalog import __version__
from cardcatalog.app import create_app
from cardcatalog.config import Settings
from cardcatalog.db import Database
from cardcatalog.scanner import scan_library


def main(argv: list[str] | None = None) -> int:
    load_dotenv()

    parser = argparse.ArgumentParser(
        prog="cardcatalog",
        description="CardCatalog — classic library card catalog and Rolodex web app.",
    )
    parser.add_argument("--version", action="version", version=f"CardCatalog {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("scan", help="Scan the library root and update SQLite.")

    serve_parser = subparsers.add_parser("serve", help="Run the CardCatalog web server.")
    serve_parser.add_argument("--host", default=None, help="Bind host (overrides CARDCATALOG_HOST)")
    serve_parser.add_argument(
        "--port", type=int, default=None, help="Bind port (overrides CARDCATALOG_PORT)"
    )
    serve_parser.add_argument(
        "--scan-on-start",
        action="store_true",
        help="Run a library scan before starting the web server",
    )

    args = parser.parse_args(argv)
    settings = Settings.from_env()

    if args.command == "scan":
        db = Database(settings.db_path)
        stats = scan_library(settings, db)
        print(json.dumps(stats.to_dict(), indent=2))
        return 0

    if args.command == "serve":
        if args.scan_on_start:
            db = Database(settings.db_path)
            stats = scan_library(settings, db)
            print(
                f"Initial scan complete: {stats.total_seen} files "
                f"({stats.added} added, {stats.updated} updated, "
                f"{stats.filename_only_count} filename-only)",
                file=sys.stderr,
            )
        app = create_app(settings)
        uvicorn.run(
            app,
            host=args.host or settings.host,
            port=args.port or settings.port,
        )
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
