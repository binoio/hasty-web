#!/usr/bin/env python3
"""Import a Haste JSON backup directly into a HASTY_DATA_DIR (e.g. /export/hasty/data)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.config import get_settings  # noqa: E402
from app.db import init_db  # noqa: E402
from app.importer import import_backup_bytes  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Import a Haste JSON backup file into Hasty Web's SQLite data directory."
    )
    parser.add_argument("backup_json", type=Path, help="Path to the Haste backup .json file")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Target data directory (defaults to HASTY_DATA_DIR or /data)",
    )
    parser.add_argument(
        "--imported-by",
        default="cli",
        help="Attribution label recorded in the imports history table",
    )
    args = parser.parse_args()

    if not args.backup_json.is_file():
        print(f"Error: file not found: {args.backup_json}", file=sys.stderr)
        return 1

    if args.data_dir is not None:
        os.environ["HASTY_DATA_DIR"] = str(args.data_dir)
    get_settings.cache_clear()
    settings = get_settings()
    init_db(settings)

    raw = args.backup_json.read_bytes()
    record = import_backup_bytes(
        settings=settings,
        raw_bytes=raw,
        filename=args.backup_json.name,
        imported_by=args.imported_by,
    )
    print(
        f"Imported {record['filename']} -> {settings.db_path} "
        f"({record['account_count']} accounts, {record['transaction_count']} transactions, "
        f"{record['bill_count']} bills, {record['budget_count']} budgets)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
