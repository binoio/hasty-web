"""Bundle Hasty Web's Python query/import modules, SQL migrations and the
fictional demo backup for the read-only Pyodide demo on GitHub Pages."""

from __future__ import annotations

import zipfile
from pathlib import Path

from make_demo_backup import DEFAULT_OUT as DEMO_BACKUP, main as make_demo_backup

ROOT = Path(__file__).resolve().parents[1]
BACKEND_APP = ROOT / "backend" / "app"
MIGRATIONS = ROOT / "backend" / "migrations"
OUT_ZIP = ROOT / "frontend" / "public" / "pyodide" / "hasty-py.zip"

# Pure stdlib + sqlite3 modules: no FastAPI in the browser.
INCLUDE_APP_FILES = ["__init__.py", "config.py", "db.py", "importer.py", "queries.py"]


def main() -> None:
    OUT_ZIP.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in INCLUDE_APP_FILES:
            src = BACKEND_APP / rel
            if not src.is_file():
                raise FileNotFoundError(f"Missing backend module: {src}")
            zf.write(src, arcname=f"app/{rel}")
        for sql in sorted(MIGRATIONS.glob("*.sql")):
            zf.write(sql, arcname=f"migrations/{sql.name}")
    print(f"Wrote {OUT_ZIP} ({OUT_ZIP.stat().st_size} bytes)")
    if not DEMO_BACKUP.is_file():
        make_demo_backup()


if __name__ == "__main__":
    main()
