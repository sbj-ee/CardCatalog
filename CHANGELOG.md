# Changelog

All notable changes to **CardCatalog** are documented in this file.

## [0.1.0] - 2026-12-19

### Added
- **Classic Library Card Catalog & Rolodex UI:**
  - Wooden oak drawer cabinet with brass label frames and drawer pulls for every category.
  - Title, Author, and Subject mode tabs plus A–Z guide-card tabs and reading-status filter pills.
  - Authentic cream 3×5 lined typewriter index cards with double red top rule, faint blue rules, punched rod hole, ink stamps, and 3D flip/spin animations.
  - **First-class per-card notes:** prominently displayed on the front of every 3×5 card, with one-click flip to the lined Back-of-Card notes pad, debounced autosave, explicit Save button, SQLite persistence, rescan protection, and instant FTS5 full-text search.
  - Drawer Grid view toggle, touch/swipe support for iPad and phone, keyboard shortcuts (`←`/`→`, `j`/`k`, `/`, `n`/`e`, `Esc`), and an inline PDF/document viewer modal plus one-click download.
- **Privacy-First Read-Only Scanner (`cardcatalog/scanner.py`):**
  - Strictly read-only scanning of `CARDCATALOG_LIBRARY_ROOT`.
  - Configurable `CARDCATALOG_FILENAME_ONLY_FOLDERS` (default: `House`, `Health`, `Taxes`, `Accounting`, `Product Documents`) whose files are **never opened or read** — only filename, category, size, and mtime are recorded.
  - Automatic exclusion of Synology metadata and hidden files (`@eaDir`, `@synoeastream`, `@synoresource`, `.DS_Store`, `.claude`, `.*`).
  - Non-invasive PDF metadata extraction (`page_count`, title, author) for non-private folders with graceful fallback on corrupt/encrypted files.
  - Per-field user-edit tracking so rescans never overwrite manual edits or notes.
- **FastAPI + SQLite FTS5 Backend & Deployment:**
  - REST API with `/health`, `/api/cards`, `/api/cards/{id}` (`GET`/`PATCH`), `/api/cards/{id}/view`, `/api/cards/{id}/download`, `/api/categories`, `/api/stats`, `/api/scan`, and OpenAPI docs.
  - Strict path-traversal and escaping-symlink protection on view/download endpoints.
  - Systemd service template (`deploy/cardcatalog.service`), sample env file, and `docs/deployment.md`.
