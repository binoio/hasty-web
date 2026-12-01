# Hasty Web

A self-hosted web viewer companion for [Haste](https://github.com/binoio/haste). Import JSON backups exported from Haste and browse accounts, green-bar checkbook registers, split transactions, category and cash-flow reports, and scheduled bills from any browser.


**Live read-only demo (Pyodide + SQLite in WebAssembly):** [`https://bino.io/hasty-web/`](https://bino.io/hasty-web/) — runs the real Python query code in your browser against a fictional household's Haste backup; importing is disabled and nothing is uploaded or saved.

## Features

- **Haste JSON Backup Import & History**: Upload Haste backup `.json` files via the web UI or CLI (`scripts/import_backup.py`). Raw JSON snapshots are archived under `<HASTY_DATA_DIR>/imports/` and loaded atomically into SQLite (`<HASTY_DATA_DIR>/hasty.db`) with one-click snapshot switching.
- **Classic Checkbook Register**: Account sidebar grouped by type, green-bar ledger rows, cleared/reconciled status badges (`R`, `X`, `c`, `*`), expandable splits, full-text search, category/date/type filters, and CSV export.
- **Reports & Planning**: Income vs. expense category breakdown, yearly/monthly cash flow, scheduled bills, and budget categories.
- **Subpath-Safe**: Uses relative asset and API paths so the same container can be mounted at `/` or behind any reverse-proxy prefix (e.g., `/hasty/`).
- **Forward-Auth / RBAC Ready**: Runs fail-closed by default (`HASTY_AUTH_MODE=headers`), reading `X-Auth-Email`, `X-Auth-User`, and `X-Auth-Roles` injected by an authenticating reverse proxy. Viewers can browse and export; `admin`, `editor`, `super_admin`, or `founder` roles can import and switch snapshots.

## Quick Start (Docker)

```bash
docker compose up --build
```

Open `http://localhost:8000`. The included `docker-compose.yml` sets `HASTY_AUTH_MODE=none` for local evaluation and stores data in `./data`.

## Configuration

| Variable | Default | Description |
| --- | --- | --- |
| `HASTY_DATA_DIR` | `/data` | Persistent directory for `hasty.db` and `imports/` |
| `HASTY_AUTH_MODE` | `headers` | `headers` (fail-closed proxy auth) or `none` (local dev) |
| `HASTY_MEMBER_CAN_IMPORT` | `false` | Allow `member` role to import backups in `headers` mode |
| `HASTY_APP_TITLE` | `Hasty` | Title displayed in the header banner |
| `HASTY_MAX_UPLOAD_BYTES` | `52428800` | Maximum JSON upload size in bytes (default 50 MB) |

## CLI Import

```bash
python3 scripts/import_backup.py /path/to/haste-backup.json --data-dir /data
```

## Read-Only Browser Demo (GitHub Pages)

`.github/workflows/pages.yml` publishes a read-only build to GitHub Pages on every push to `main`:

- `scripts/bundle_pyodide_demo.py` zips the stdlib-only modules (`queries.py`, `importer.py`, …) and SQL migrations, and generates the fictional backup with `scripts/make_demo_backup.py`.
- The frontend is built with `VITE_DEMO_MODE=pyodide`; API calls go to `frontend/public/pyodide/demo_router.py` running in Pyodide instead of the server, so the demo and the server share the same queries.

To try it locally:

```bash
python3 scripts/bundle_pyodide_demo.py
cd frontend && VITE_DEMO_MODE=pyodide npm run dev
```
