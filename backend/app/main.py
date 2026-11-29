"""FastAPI application for Hasty Web."""

from __future__ import annotations

import csv
import io
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .auth import AuthUser, get_current_user, require_import_permission
from .config import Settings, get_settings
from .db import get_db, init_db
from .importer import ImportValidationError, activate_stored_import, import_backup_bytes


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db(get_settings())
    yield


app = FastAPI(title="Hasty Web", version="1.0.0", lifespan=lifespan)


@app.get("/api/health")
def health(settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    with get_db(settings) as conn:
        acct_count = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
    return {"status": "ok", "accounts": acct_count}


@app.get("/api/me")
def me(
    user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    with get_db(settings) as conn:
        active = conn.execute(
            "SELECT * FROM imports WHERE is_active = 1 ORDER BY id DESC LIMIT 1"
        ).fetchone()
    return {
        "email": user.email,
        "display_name": user.display_name,
        "roles": list(user.roles),
        "primary_role": user.primary_role,
        "can_view": user.can_view,
        "can_import": user.can_import,
        "auth_mode": user.auth_mode,
        "app_title": settings.app_title,
        "active_import": dict(active) if active else None,
    }


@app.get("/api/summary")
def summary(
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    with get_db(settings) as conn:
        accounts = [
            dict(r)
            for r in conn.execute(
                "SELECT id, name, type, balance, cleared_balance, transaction_count, first_date, last_date FROM accounts ORDER BY type, name"
            ).fetchall()
        ]
        tx_stats = conn.execute(
            """
            SELECT COUNT(*) AS total_tx,
                   MIN(NULLIF(date_string, '')) AS first_date,
                   MAX(NULLIF(date_string, '')) AS last_date,
                   COALESCE(SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END), 0) AS total_inflow,
                   COALESCE(SUM(CASE WHEN amount < 0 THEN amount ELSE 0 END), 0) AS total_outflow
            FROM transactions
            """
        ).fetchone()
        bill_count = conn.execute("SELECT COUNT(*) FROM scheduled_bills").fetchone()[0]
        budget_count = conn.execute("SELECT COUNT(*) FROM budget_categories").fetchone()[0]
        active = conn.execute(
            "SELECT * FROM imports WHERE is_active = 1 ORDER BY id DESC LIMIT 1"
        ).fetchone()

    net_worth = round(sum(a["balance"] for a in accounts), 2)
    assets = round(sum(a["balance"] for a in accounts if a["balance"] >= 0), 2)
    liabilities = round(sum(a["balance"] for a in accounts if a["balance"] < 0), 2)

    by_type: dict[str, dict[str, Any]] = {}
    for a in accounts:
        t = a["type"]
        entry = by_type.setdefault(t, {"type": t, "count": 0, "balance": 0.0})
        entry["count"] += 1
        entry["balance"] = round(entry["balance"] + a["balance"], 2)

    return {
        "net_worth": net_worth,
        "assets": assets,
        "liabilities": liabilities,
        "account_count": len(accounts),
        "transaction_count": tx_stats["total_tx"],
        "first_date": tx_stats["first_date"],
        "last_date": tx_stats["last_date"],
        "total_inflow": round(tx_stats["total_inflow"], 2),
        "total_outflow": round(tx_stats["total_outflow"], 2),
        "bill_count": bill_count,
        "budget_count": budget_count,
        "by_type": list(by_type.values()),
        "accounts": accounts,
        "active_import": dict(active) if active else None,
    }


@app.get("/api/accounts")
def list_accounts(
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    with get_db(settings) as conn:
        rows = conn.execute(
            """
            SELECT id, name, type, balance, cleared_balance,
                   transaction_count, first_date, last_date
            FROM accounts
            ORDER BY type, LOWER(name)
            """
        ).fetchall()
    return [dict(r) for r in rows]


def _build_tx_where(
    account_id: str | None,
    q: str | None,
    category: str | None,
    date_from: str | None,
    date_to: str | None,
    cleared: str | None,
    tx_type: str | None,
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if account_id:
        clauses.append("t.account_id = ?")
        params.append(account_id)
    if q:
        like = f"%{q.strip()}%"
        clauses.append(
            "(t.payee LIKE ? OR t.memo LIKE ? OR t.category LIKE ? OR t.check_number LIKE ? OR t.account_name LIKE ?)"
        )
        params.extend([like, like, like, like, like])
    if category:
        if category == "__uncategorized__":
            clauses.append("(t.category = '' OR t.category IS NULL)")
        else:
            clauses.append("t.category = ?")
            params.append(category)
    if date_from:
        clauses.append("t.date_string >= ?")
        params.append(date_from)
    if date_to:
        clauses.append("t.date_string <= ?")
        params.append(date_to)
    if cleared == "cleared":
        clauses.append("UPPER(t.cleared_status) IN ('C', '*', 'R', 'X')")
    elif cleared == "reconciled":
        clauses.append("UPPER(t.cleared_status) IN ('R', 'X')")
    elif cleared == "uncleared":
        clauses.append("UPPER(t.cleared_status) NOT IN ('C', '*', 'R', 'X')")
    if tx_type == "payment":
        clauses.append("t.amount < 0")
    elif tx_type == "deposit":
        clauses.append("t.amount > 0")

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return where_sql, params


SORT_MAP = {
    "date_desc": "t.date_string DESC, t.sort_order DESC",
    "date_asc": "t.date_string ASC, t.sort_order ASC",
    "amount_desc": "t.amount DESC, t.date_string DESC",
    "amount_asc": "t.amount ASC, t.date_string DESC",
    "payee_asc": "LOWER(t.payee) ASC, t.date_string DESC",
}


@app.get("/api/transactions")
def list_transactions(
    account_id: str | None = Query(default=None),
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    cleared: str | None = Query(default=None),
    tx_type: str | None = Query(default=None, alias="type"),
    sort: str = Query(default="date_desc"),
    limit: int = Query(default=200, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    where_sql, params = _build_tx_where(
        account_id, q, category, date_from, date_to, cleared, tx_type
    )
    order_sql = SORT_MAP.get(sort, SORT_MAP["date_desc"])

    with get_db(settings) as conn:
        agg = conn.execute(
            f"""
            SELECT COUNT(*) AS total,
                   COALESCE(SUM(t.amount), 0) AS net_amount,
                   COALESCE(SUM(CASE WHEN t.amount > 0 THEN t.amount ELSE 0 END), 0) AS total_deposits,
                   COALESCE(SUM(CASE WHEN t.amount < 0 THEN t.amount ELSE 0 END), 0) AS total_payments
            FROM transactions t
            {where_sql}
            """,
            params,
        ).fetchone()

        rows = conn.execute(
            f"""
            SELECT t.id, t.account_id, t.account_name, t.date_iso, t.date_string,
                   t.check_number, t.payee, t.memo, t.category, t.amount,
                   t.cleared_status, t.running_balance
            FROM transactions t
            {where_sql}
            ORDER BY {order_sql}
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()

        tx_list = [dict(r) for r in rows]
        if tx_list:
            placeholders = ",".join("?" for _ in tx_list)
            tx_ids = [t["id"] for t in tx_list]
            split_rows = conn.execute(
                f"""
                SELECT id, transaction_id, category, memo, amount
                FROM transaction_splits
                WHERE transaction_id IN ({placeholders})
                ORDER BY sort_order ASC
                """,
                tx_ids,
            ).fetchall()
            splits_by_tx: dict[str, list[dict[str, Any]]] = {}
            for sr in split_rows:
                splits_by_tx.setdefault(sr["transaction_id"], []).append(dict(sr))
            for t in tx_list:
                t["splits"] = splits_by_tx.get(t["id"], [])

    return {
        "total": agg["total"],
        "net_amount": round(agg["net_amount"], 2),
        "total_deposits": round(agg["total_deposits"], 2),
        "total_payments": round(agg["total_payments"], 2),
        "limit": limit,
        "offset": offset,
        "items": tx_list,
    }


@app.get("/api/categories")
def list_categories(
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    with get_db(settings) as conn:
        rows = conn.execute(
            """
            SELECT CASE WHEN category = '' THEN '(Uncategorized)' ELSE category END AS label,
                   category AS value,
                   COUNT(*) AS count,
                   ROUND(SUM(amount), 2) AS net_amount
            FROM transactions
            GROUP BY category
            ORDER BY COUNT(*) DESC, LOWER(category) ASC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/reports/categories")
def report_categories(
    account_id: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    exclude_transfers: bool = Query(default=True),
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    clauses: list[str] = []
    params: list[Any] = []
    if account_id:
        clauses.append("account_id = ?")
        params.append(account_id)
    if date_from:
        clauses.append("date_string >= ?")
        params.append(date_from)
    if date_to:
        clauses.append("date_string <= ?")
        params.append(date_to)
    if exclude_transfers:
        clauses.append("NOT (category LIKE '[%]')")

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with get_db(settings) as conn:
        rows = conn.execute(
            f"""
            SELECT CASE WHEN category = '' THEN '(Uncategorized)' ELSE category END AS category,
                   COUNT(*) AS count,
                   ROUND(SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END), 2) AS income,
                   ROUND(SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END), 2) AS expense,
                   ROUND(SUM(amount), 2) AS net
            FROM transactions
            {where_sql}
            GROUP BY category
            ORDER BY ABS(SUM(amount)) DESC
            """,
            params,
        ).fetchall()

    items = [dict(r) for r in rows]
    total_income = round(sum(i["income"] for i in items), 2)
    total_expense = round(sum(i["expense"] for i in items), 2)
    return {
        "total_income": total_income,
        "total_expense": total_expense,
        "net": round(total_income - total_expense, 2),
        "items": items,
    }


@app.get("/api/reports/cashflow")
def report_cashflow(
    account_id: str | None = Query(default=None),
    granularity: str = Query(default="year", pattern="^(year|month)$"),
    exclude_transfers: bool = Query(default=True),
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    prefix_len = 4 if granularity == "year" else 7
    clauses = ["LENGTH(date_string) >= ?"]
    params: list[Any] = [prefix_len]
    if account_id:
        clauses.append("account_id = ?")
        params.append(account_id)
    if exclude_transfers:
        clauses.append("NOT (category LIKE '[%]')")

    where_sql = "WHERE " + " AND ".join(clauses)
    with get_db(settings) as conn:
        rows = conn.execute(
            f"""
            SELECT SUBSTR(date_string, 1, ?) AS period,
                   COUNT(*) AS count,
                   ROUND(SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END), 2) AS income,
                   ROUND(SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END), 2) AS expense,
                   ROUND(SUM(amount), 2) AS net
            FROM transactions
            {where_sql}
            GROUP BY period
            ORDER BY period ASC
            """,
            [prefix_len, *params],
        ).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/bills")
def list_bills(
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    with get_db(settings) as conn:
        rows = conn.execute(
            "SELECT * FROM scheduled_bills ORDER BY next_due_date ASC, LOWER(payee) ASC"
        ).fetchall()
    return [
        {
            **dict(r),
            "is_auto_pay": bool(r["is_auto_pay"]),
            "is_paid": bool(r["is_paid"]),
        }
        for r in rows
    ]


@app.get("/api/budgets")
def list_budgets(
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    with get_db(settings) as conn:
        rows = conn.execute(
            "SELECT * FROM budget_categories ORDER BY is_income DESC, LOWER(category_name) ASC"
        ).fetchall()
    return [{**dict(r), "is_income": bool(r["is_income"])} for r in rows]


@app.get("/api/export/csv")
def export_csv(
    account_id: str | None = Query(default=None),
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    cleared: str | None = Query(default=None),
    tx_type: str | None = Query(default=None, alias="type"),
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    where_sql, params = _build_tx_where(
        account_id, q, category, date_from, date_to, cleared, tx_type
    )
    with get_db(settings) as conn:
        rows = conn.execute(
            f"""
            SELECT date_string, account_name, check_number, payee, category,
                   memo, cleared_status, amount, running_balance
            FROM transactions t
            {where_sql}
            ORDER BY t.date_string ASC, t.sort_order ASC
            """,
            params,
        ).fetchall()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Date",
            "Account",
            "Num",
            "Payee",
            "Category",
            "Memo",
            "Cleared",
            "Amount",
            "Running Balance",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r["date_string"],
                r["account_name"],
                r["check_number"],
                r["payee"],
                r["category"],
                r["memo"],
                r["cleared_status"],
                f"{r['amount']:.2f}",
                f"{r['running_balance']:.2f}",
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="hasty-export.csv"'},
    )


@app.get("/api/imports")
def list_imports(
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    with get_db(settings) as conn:
        rows = conn.execute("SELECT * FROM imports ORDER BY id DESC LIMIT 50").fetchall()
    return [{**dict(r), "is_active": bool(r["is_active"])} for r in rows]


@app.post("/api/imports", status_code=status.HTTP_201_CREATED)
async def upload_import(
    request: Request,
    file: UploadFile | None = File(default=None),
    user: AuthUser = Depends(require_import_permission),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if file is not None:
        raw_bytes = await file.read()
        filename = file.filename or "haste-backup.json"
    else:
        raw_bytes = await request.body()
        filename = request.headers.get("x-filename", "haste-backup.json")

    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty backup payload.",
        )

    try:
        record = import_backup_bytes(
            settings=settings,
            raw_bytes=raw_bytes,
            filename=filename,
            imported_by=user.email,
        )
    except ImportValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return {**record, "is_active": True}


@app.post("/api/imports/{import_id}/activate")
def activate_import(
    import_id: int,
    _user: AuthUser = Depends(require_import_permission),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    try:
        record = activate_stored_import(settings, import_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ImportValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {**record, "is_active": True}


# Serve compiled frontend if present
_static_dir = get_settings().static_dir
if _static_dir.is_dir():
    _assets_dir = _static_dir / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def spa_fallback(full_path: str) -> FileResponse:
        candidate = (_static_dir / full_path).resolve()
        if (
            full_path
            and candidate.is_file()
            and _static_dir in candidate.parents
        ):
            return FileResponse(str(candidate))
        index_file = _static_dir / "index.html"
        if not index_file.is_file():
            raise HTTPException(status_code=404, detail="Frontend not built.")
        return FileResponse(str(index_file))
