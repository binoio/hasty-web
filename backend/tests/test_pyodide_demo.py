"""The Pages demo router answers every read call from the fictional backup
and refuses writes, using the same query code as the server."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from make_demo_backup import build  # noqa: E402


def _router():
    spec = importlib.util.spec_from_file_location(
        "demo_router", ROOT / "frontend" / "public" / "pyodide" / "demo_router.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.MIGRATIONS = ROOT / "backend" / "migrations"
    mod.init_db(json.dumps(build()))
    return mod


def _call(router, method, **params):
    return json.loads(router.handle_rpc(method, json.dumps(params)))


def test_demo_reads_and_is_read_only() -> None:
    r = _router()
    me = _call(r, "me")["data"]
    assert me["can_import"] is False and me["auth_mode"] == "demo"

    summary = _call(r, "summary")["data"]
    assert summary["account_count"] == 4
    assert summary["transaction_count"] > 1000

    tx = _call(r, "transactions", account_id="acct-checking", type="deposit", limit=5)["data"]
    assert tx["items"] and all(t["amount"] > 0 for t in tx["items"])
    assert any(t["splits"] for t in tx["items"])

    for method in ("categories", "categoryReport", "cashflowReport", "bills", "budgets", "imports"):
        assert _call(r, method)["ok"], method
    assert _call(r, "exportCsv", q="Maple")["data"].startswith("Date,Account")

    for method in ("uploadImport", "activateImport"):
        res = _call(r, method)
        assert res == {"ok": False, "error": "This demo is read-only."}
