# CardCatalog

**CardCatalog** (`v0.1.0`) is a self-hosted classic library card catalog and Rolodex web application for browsing, searching, annotating, and opening a personal digital library mounted read-only (for example, from a NAS).

## Features

- **Classic Oak Cabinet & Rolodex Experience:** Wooden oak subject drawers with brass pulls, Title / Author / Subject index tabs, A–Z guide-card tabs, and cream 3×5 lined typewriter index cards with 3D flip/spin animations.
- **First-Class Per-Card Notes:** Notes appear prominently on the front of every 3×5 card. Click the notes box or **Flip for Notes & Edit** (or press `N`) to flip smoothly to the lined back of the card with autosave, SQLite persistence, full-text search, and permanent rescan protection.
- **Strict Privacy for Sensitive Folders:** Folders listed in `CARDCATALOG_FILENAME_ONLY_FOLDERS` (default: `House`, `Health`, `Taxes`, `Accounting`, `Product Documents`) are cataloged strictly as **filename-only cards** — the scanner never opens or reads their bytes, never extracts PDF metadata, and never touches their contents.
- **Non-Invasive Technical Indexing:** Public/technical folders extract basic PDF metadata (page count, title, author) via `pypdf` with clean filename-parsing fallback, while skipping Synology and hidden metadata (`@eaDir`, `@synoeastream`, `@synoresource`, `.DS_Store`, `.claude`, `.*`).
- **Rescan-Safe User Edits:** Edit Title, Author, Year, Edition, ISBN, Reading Status (`Unread`, `Reading`, `Read`, `Reference`, `Skipped`), Tags, and Notes — rescans update file stats and new files without ever overwriting your edits.
- **One-Click View & Download:** Open PDFs inline in a built-in viewer modal (or new tab) and download any file safely with strict path-traversal protection.
- **Zero External CDNs:** Works 100% offline / tailnet-only on desktop, iPad, and phone (with touch swipe and keyboard shortcuts).

## Quick Start (Local Development)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

export CARDCATALOG_LIBRARY_ROOT=/srv/library
export CARDCATALOG_DB_PATH=./cardcatalog.db

python -m cardcatalog scan
python -m cardcatalog serve
```

Open `http://127.0.0.1:8080` in your browser.

## Running Tests & Linting

```bash
ruff check cardcatalog tests
pytest -v
```

## Deployment

See [`docs/deployment.md`](docs/deployment.md) for Debian 13 LXC setup, read-only NFS mounts, systemd hardening (`deploy/cardcatalog.service`), and private HTTPS access.

## License

MIT License — see [`LICENSE`](LICENSE).
