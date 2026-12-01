"""Read-only Hasty Web API for the in-browser (Pyodide) demo.

Loads the fictional demo backup into an in-memory SQLite database with the
real importer, then answers the frontend's API calls with the same query
functions the server uses. Nothing is written or persisted.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from app import queries
from app.importer import load_payload_into_conn, validate_haste_payload

MIGRATIONS = Path("/hasty_py/migrations")
DEMO_FILENAME = "demo-backup.json"

_conn: sqlite3.Connection | None = None


def init_db(backup_json: str) -> None:
    global _conn
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    for mig in sorted(MIGRATIONS.glob("*.sql")):
        conn.executescript(mig.read_text(encoding="utf-8"))
    payload = validate_haste_payload(json.loads(backup_json))
    counts = load_payload_into_conn(conn, payload)
    conn.execute(
        """
        INSERT INTO imports (
            filename, stored_path, sha256, size_bytes, imported_by,
            account_count, transaction_count, bill_count, budget_count, is_active
        ) VALUES (?, ?, '', ?, 'demo', ?, ?, ?, ?, 1)
        """,
        (
            DEMO_FILENAME,
            DEMO_FILENAME,
            len(backup_json.encode("utf-8")),
            counts["accounts"],
            counts["transactions"],
            counts["bills"],
            counts["budgets"],
        ),
    )
    conn.commit()
    _conn = conn


def _me() -> dict:
    return {
        "email": "demo@example.com",
        "display_name": "Demo Visitor",
        "roles": ["viewer"],
        "primary_role": "viewer",
        "can_view": True,
        "can_import": False,
        "auth_mode": "demo",
        "app_title": "Hasty",
        "active_import": queries.active_import(_conn),
    }


def _filters(p: dict) -> dict:
    return {k: p.get(k) or None for k in
            ("account_id", "q", "category", "date_from", "date_to", "cleared", "tx_type")}


def _bool(v, default=True) -> bool:
    if v is None or v == "":
        return default
    return str(v).lower() in ("1", "true", "yes", "on")


def _dispatch(method: str, p: dict):
    c = _conn
    if method == "me":
        return _me()
    if method == "summary":
        return queries.summary(c)
    if method == "categories":
        return queries.list_categories(c)
    if method == "transactions":
        return queries.list_transactions(
            c,
            sort=p.get("sort") or "date_desc",
            limit=max(1, min(int(p.get("limit") or 200), 2000)),
            offset=max(0, int(p.get("offset") or 0)),
            **_filters(p),
        )
    if method == "categoryReport":
        return queries.report_categories(
            c, p.get("account_id") or None, p.get("date_from") or None,
            p.get("date_to") or None, _bool(p.get("exclude_transfers")),
        )
    if method == "cashflowReport":
        gran = p.get("granularity") if p.get("granularity") in ("year", "month") else "year"
        return queries.report_cashflow(
            c, p.get("account_id") or None, gran, _bool(p.get("exclude_transfers")),
        )
    if method == "bills":
        return queries.list_bills(c)
    if method == "budgets":
        return queries.list_budgets(c)
    if method == "imports":
        return queries.list_imports(c)
    if method == "exportCsv":
        return queries.export_csv_text(c, **_filters(p))
    raise ValueError("This demo is read-only." if method in ("uploadImport", "activateImport")
                     else f"Unknown method: {method}")


def handle_rpc(method: str, params_json: str) -> str:
    try:
        params = json.loads(params_json or "{}")
        # The frontend uses the API's query-string name "type".
        if "type" in params and "tx_type" not in params:
            params["tx_type"] = params.pop("type")
        return json.dumps({"ok": True, "data": _dispatch(method, params)})
    except Exception as exc:  # surfaced to the UI as an error message
        return json.dumps({"ok": False, "error": str(exc)})
