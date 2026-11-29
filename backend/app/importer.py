"""Haste JSON backup validation, archival, and atomic SQLite import."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import Settings
from .db import get_db

CLEARED_MARKERS = frozenset({"C", "*", "R", "X"})
SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class ImportValidationError(ValueError):
    """Raised when an uploaded JSON payload does not match Haste's backup schema."""


def _safe_filename(name: str) -> str:
    base = Path(name or "haste-backup.json").name
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip("._")
    if not cleaned:
        cleaned = "haste-backup.json"
    if not cleaned.lower().endswith(".json"):
        cleaned += ".json"
    return cleaned[:120]


def _date_string_from_tx(tx: dict[str, Any]) -> tuple[str, str]:
    raw_iso = str(tx.get("date") or "").strip()
    raw_str = str(tx.get("dateString") or "").strip()
    if not raw_str and raw_iso:
        raw_str = raw_iso[:10]
    if not raw_iso and raw_str:
        raw_iso = f"{raw_str}T00:00:00Z"
    return raw_iso, raw_str


def validate_haste_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ImportValidationError("Backup JSON must be an object.")
    accounts = payload.get("accounts")
    if not isinstance(accounts, list):
        raise ImportValidationError("Backup JSON must contain an 'accounts' array.")
    for idx, acct in enumerate(accounts):
        if not isinstance(acct, dict):
            raise ImportValidationError(f"accounts[{idx}] must be an object.")
        if not acct.get("name"):
            raise ImportValidationError(f"accounts[{idx}] is missing 'name'.")
        txs = acct.get("transactions", [])
        if not isinstance(txs, list):
            raise ImportValidationError(f"accounts[{idx}].transactions must be an array.")

    bills = payload.get("scheduledBills", [])
    if bills is not None and not isinstance(bills, list):
        raise ImportValidationError("'scheduledBills' must be an array.")
    budgets = payload.get("budgetCategories", [])
    if budgets is not None and not isinstance(budgets, list):
        raise ImportValidationError("'budgetCategories' must be an array.")

    return payload


def _load_payload_into_db(settings: Settings, payload: dict[str, Any]) -> dict[str, int]:
    accounts = payload.get("accounts") or []
    bills = payload.get("scheduledBills") or []
    budgets = payload.get("budgetCategories") or []

    seen_account_ids: set[str] = set()
    seen_tx_ids: set[str] = set()
    seen_split_ids: set[str] = set()

    total_tx = 0

    with get_db(settings) as conn:
        conn.execute("DELETE FROM transaction_splits")
        conn.execute("DELETE FROM transactions")
        conn.execute("DELETE FROM accounts")
        conn.execute("DELETE FROM scheduled_bills")
        conn.execute("DELETE FROM budget_categories")

        for acct in accounts:
            raw_acct_id = str(acct.get("id") or uuid.uuid4())
            acct_id = raw_acct_id
            suffix = 1
            while acct_id in seen_account_ids:
                acct_id = f"{raw_acct_id}-{suffix}"
                suffix += 1
            seen_account_ids.add(acct_id)

            acct_name = str(acct.get("name") or "Untitled Account")
            acct_type = str(acct.get("type") or "Bank")
            balance = float(acct.get("balance") or 0.0)
            file_path = acct.get("filePath")
            txs = acct.get("transactions") or []

            cleared_balance = 0.0
            dates: list[str] = []

            tx_rows: list[tuple[Any, ...]] = []
            split_rows: list[tuple[Any, ...]] = []

            for sort_idx, tx in enumerate(txs):
                raw_tx_id = str(tx.get("id") or uuid.uuid4())
                tx_id = raw_tx_id
                tx_suffix = 1
                while tx_id in seen_tx_ids:
                    tx_id = f"{raw_tx_id}-{tx_suffix}"
                    tx_suffix += 1
                seen_tx_ids.add(tx_id)

                date_iso, date_str = _date_string_from_tx(tx)
                if date_str:
                    dates.append(date_str)

                amount = float(tx.get("amount") or 0.0)
                cleared_status = str(tx.get("clearedStatus") or "")
                if cleared_status.upper() in CLEARED_MARKERS:
                    cleared_balance += amount

                tx_rows.append(
                    (
                        tx_id,
                        acct_id,
                        str(tx.get("accountName") or acct_name),
                        date_iso,
                        date_str,
                        str(tx.get("checkNumber") or ""),
                        str(tx.get("payee") or ""),
                        str(tx.get("memo") or ""),
                        str(tx.get("category") or ""),
                        amount,
                        cleared_status,
                        float(tx.get("runningBalance") or 0.0),
                        sort_idx,
                    )
                )

                for s_idx, sp in enumerate(tx.get("splits") or []):
                    raw_sp_id = str(sp.get("id") or uuid.uuid4())
                    sp_id = raw_sp_id
                    sp_suffix = 1
                    while sp_id in seen_split_ids:
                        sp_id = f"{raw_sp_id}-{sp_suffix}"
                        sp_suffix += 1
                    seen_split_ids.add(sp_id)

                    split_rows.append(
                        (
                            sp_id,
                            tx_id,
                            str(sp.get("category") or ""),
                            str(sp.get("memo") or ""),
                            float(sp.get("amount") or 0.0),
                            s_idx,
                        )
                    )

            first_date = min(dates) if dates else None
            last_date = max(dates) if dates else None

            conn.execute(
                """
                INSERT INTO accounts (
                    id, name, type, balance, cleared_balance,
                    transaction_count, first_date, last_date, file_path
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    acct_id,
                    acct_name,
                    acct_type,
                    balance,
                    round(cleared_balance, 2),
                    len(tx_rows),
                    first_date,
                    last_date,
                    str(file_path) if file_path is not None else None,
                ),
            )
            conn.executemany(
                """
                INSERT INTO transactions (
                    id, account_id, account_name, date_iso, date_string,
                    check_number, payee, memo, category, amount,
                    cleared_status, running_balance, sort_order
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                tx_rows,
            )
            if split_rows:
                conn.executemany(
                    """
                    INSERT INTO transaction_splits (
                        id, transaction_id, category, memo, amount, sort_order
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    split_rows,
                )
            total_tx += len(tx_rows)

        for bill in bills:
            conn.execute(
                """
                INSERT OR REPLACE INTO scheduled_bills (
                    id, payee, amount, frequency, next_due_date,
                    account_name, category, memo, is_auto_pay, is_paid
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(bill.get("id") or uuid.uuid4()),
                    str(bill.get("payee") or ""),
                    float(bill.get("amount") or 0.0),
                    str(bill.get("frequency") or "Monthly"),
                    str(bill.get("nextDueDate") or ""),
                    str(bill.get("accountName") or ""),
                    str(bill.get("category") or ""),
                    str(bill.get("memo") or ""),
                    1 if bill.get("isAutoPay") else 0,
                    1 if bill.get("isPaid") else 0,
                ),
            )

        for budget in budgets:
            conn.execute(
                """
                INSERT OR REPLACE INTO budget_categories (
                    id, category_name, is_income, monthly_budget
                ) VALUES (?, ?, ?, ?)
                """,
                (
                    str(budget.get("id") or uuid.uuid4()),
                    str(budget.get("categoryName") or ""),
                    1 if budget.get("isIncome") else 0,
                    float(budget.get("monthlyBudget") or 0.0),
                ),
            )

        conn.commit()

    return {
        "accounts": len(accounts),
        "transactions": total_tx,
        "bills": len(bills),
        "budgets": len(budgets),
    }


def import_backup_bytes(
    settings: Settings,
    raw_bytes: bytes,
    filename: str,
    imported_by: str,
) -> dict[str, Any]:
    if len(raw_bytes) > settings.max_upload_bytes:
        raise ImportValidationError(
            f"Backup exceeds maximum size of {settings.max_upload_bytes // (1024 * 1024)} MB."
        )
    try:
        payload = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ImportValidationError(f"Invalid JSON: {exc}") from exc

    validate_haste_payload(payload)

    settings.imports_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_name = _safe_filename(filename)
    stored_name = f"{ts}_{safe_name}"
    stored_path = settings.imports_dir / stored_name
    stored_path.write_bytes(raw_bytes)

    digest = hashlib.sha256(raw_bytes).hexdigest()
    counts = _load_payload_into_db(settings, payload)

    with get_db(settings) as conn:
        conn.execute("UPDATE imports SET is_active = 0 WHERE is_active = 1")
        cur = conn.execute(
            """
            INSERT INTO imports (
                filename, stored_path, sha256, size_bytes, imported_by,
                account_count, transaction_count, bill_count, budget_count, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                filename,
                stored_name,
                digest,
                len(raw_bytes),
                imported_by,
                counts["accounts"],
                counts["transactions"],
                counts["bills"],
                counts["budgets"],
            ),
        )
        import_id = cur.lastrowid
        row = conn.execute("SELECT * FROM imports WHERE id = ?", (import_id,)).fetchone()
        conn.commit()

    return dict(row) if row else {"id": import_id, **counts}


def activate_stored_import(settings: Settings, import_id: int) -> dict[str, Any]:
    with get_db(settings) as conn:
        row = conn.execute("SELECT * FROM imports WHERE id = ?", (import_id,)).fetchone()
    if not row:
        raise FileNotFoundError(f"Import {import_id} not found.")

    archive_path = settings.imports_dir / row["stored_path"]
    if not archive_path.is_file():
        raise FileNotFoundError(f"Archived JSON file missing: {row['stored_path']}")

    payload = json.loads(archive_path.read_text(encoding="utf-8"))
    validate_haste_payload(payload)
    _load_payload_into_db(settings, payload)

    with get_db(settings) as conn:
        conn.execute("UPDATE imports SET is_active = 0 WHERE is_active = 1")
        conn.execute("UPDATE imports SET is_active = 1 WHERE id = ?", (import_id,))
        updated = conn.execute("SELECT * FROM imports WHERE id = ?", (import_id,)).fetchone()
        conn.commit()

    return dict(updated)
