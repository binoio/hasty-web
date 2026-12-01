"""Read-only queries behind the Hasty Web API.

Plain stdlib Python on a sqlite3 connection (no FastAPI), so the server
and the in-browser Pyodide demo run exactly the same code.
"""

from __future__ import annotations

import csv
import io
import sqlite3
from typing import Any

CSV_HEADER = [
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

SORT_MAP = {
    "date_desc": "t.date_string DESC, t.sort_order DESC",
    "date_asc": "t.date_string ASC, t.sort_order ASC",
    "amount_desc": "t.amount DESC, t.date_string DESC",
    "amount_asc": "t.amount ASC, t.date_string DESC",
    "payee_asc": "LOWER(t.payee) ASC, t.date_string DESC",
}


def active_import(conn: sqlite3.Connection) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM imports WHERE is_active = 1 ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return dict(row) if row else None


def summary(conn: sqlite3.Connection) -> dict[str, Any]:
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
        "active_import": active_import(conn),
    }


def list_accounts(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, name, type, balance, cleared_balance,
               transaction_count, first_date, last_date
        FROM accounts
        ORDER BY type, LOWER(name)
        """
    ).fetchall()
    return [dict(r) for r in rows]


def build_tx_where(
    account_id: str | None = None,
    q: str | None = None,
    category: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    cleared: str | None = None,
    tx_type: str | None = None,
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


def list_transactions(
    conn: sqlite3.Connection,
    *,
    sort: str = "date_desc",
    limit: int = 200,
    offset: int = 0,
    **filters: str | None,
) -> dict[str, Any]:
    where_sql, params = build_tx_where(**filters)
    order_sql = SORT_MAP.get(sort, SORT_MAP["date_desc"])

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


def list_categories(conn: sqlite3.Connection) -> list[dict[str, Any]]:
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


def report_categories(
    conn: sqlite3.Connection,
    account_id: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    exclude_transfers: bool = True,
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


def report_cashflow(
    conn: sqlite3.Connection,
    account_id: str | None = None,
    granularity: str = "year",
    exclude_transfers: bool = True,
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


def list_bills(conn: sqlite3.Connection) -> list[dict[str, Any]]:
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


def list_budgets(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM budget_categories ORDER BY is_income DESC, LOWER(category_name) ASC"
    ).fetchall()
    return [{**dict(r), "is_income": bool(r["is_income"])} for r in rows]


def export_csv_text(conn: sqlite3.Connection, **filters: str | None) -> str:
    where_sql, params = build_tx_where(**filters)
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
    writer.writerow(CSV_HEADER)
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
    return buf.getvalue()


def list_imports(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM imports ORDER BY id DESC LIMIT 50").fetchall()
    return [{**dict(r), "is_active": bool(r["is_active"])} for r in rows]
