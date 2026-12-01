"""Generate the fictional Haste backup used by the GitHub Pages demo.

Every account, payee and amount is made up. Output is deterministic
(fixed seed), so rebuilding the demo does not change its data.

    python3 scripts/make_demo_backup.py [output.json]
"""

from __future__ import annotations

import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "frontend" / "public" / "pyodide" / "demo-backup.json"

START = date(1999, 1, 1)
END = date(2001, 12, 31)
RECONCILED_THROUGH = date(2001, 10, 31)
CLEARED_THROUGH = date(2001, 12, 20)

CHECKING = "Household Checking"
SAVINGS = "Rainy Day Savings"
CARD = "Travel Rewards Card"
CASH = "Pocket Cash"


class Ledger:
    def __init__(self, acct_id: str, name: str, acct_type: str) -> None:
        self.id = acct_id
        self.name = name
        self.type = acct_type
        self.entries: list[dict] = []

    def add(self, day: date, payee: str, amount: float, category: str = "",
            memo: str = "", check: str = "", splits: list[tuple[str, str, float]] | None = None) -> None:
        self.entries.append({
            "day": day, "payee": payee, "amount": round(amount, 2), "category": category,
            "memo": memo, "check": check, "splits": splits or [],
        })

    def to_haste(self) -> dict:
        self.entries.sort(key=lambda e: (e["day"], -e["amount"]))
        txs, running = [], 0.0
        for i, e in enumerate(self.entries):
            running = round(running + e["amount"], 2)
            d = e["day"]
            status = "R" if d <= RECONCILED_THROUGH else ("c" if d <= CLEARED_THROUGH else "")
            txs.append({
                "id": f"{self.id}-tx{i + 1:04d}",
                "accountName": self.name,
                "date": f"{d.isoformat()}T12:00:00Z",
                "dateString": d.isoformat(),
                "checkNumber": e["check"],
                "payee": e["payee"],
                "memo": e["memo"],
                "category": e["category"],
                "amount": e["amount"],
                "clearedStatus": status,
                "runningBalance": running,
                "splits": [
                    {"id": f"{self.id}-tx{i + 1:04d}-s{j + 1}", "category": c, "memo": m, "amount": round(a, 2)}
                    for j, (c, m, a) in enumerate(e["splits"])
                ],
            })
        return {"id": self.id, "name": self.name, "type": self.type, "balance": running, "transactions": txs}


def month_days(day_of_month: int):
    d = date(START.year, START.month, 1)
    while d <= END:
        yield d.replace(day=min(day_of_month, 28))
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def build() -> dict:
    rng = random.Random(1999)
    chk = Ledger("acct-checking", CHECKING, "Bank")
    sav = Ledger("acct-savings", SAVINGS, "Bank")
    card = Ledger("acct-card", CARD, "Credit Card")
    cash = Ledger("acct-cash", CASH, "Cash")

    chk.add(START, "Opening Balance", 2450.00, f"[{CHECKING}]")
    sav.add(START, "Opening Balance", 5000.00, f"[{SAVINGS}]")
    cash.add(START, "Opening Balance", 60.00, f"[{CASH}]")

    check_no = 1040

    def next_check() -> str:
        nonlocal check_no
        check_no += 1
        return str(check_no)

    # Paychecks: 1st and 15th, with a raise each January.
    for day in month_days(1):
        for d in (day, day.replace(day=15)):
            gross = 1850.00 * (1.035 ** (d.year - START.year))
            net = gross * 0.74
            chk.add(d, "Lakeside Widget Works", net, "Salary", "Direct deposit", splits=[
                ("Salary", "Gross pay", gross),
                ("Taxes:Federal", "Withholding", -gross * 0.15),
                ("Taxes:State", "Withholding", -gross * 0.05),
                ("Insurance:Health", "Payroll deduction", -gross * 0.06),
            ])

    for day in month_days(1):
        # Fixed monthly bills from checking.
        chk.add(day.replace(day=3), "Hilltop Savings & Loan", -1125.40, "Housing:Mortgage",
                "Monthly mortgage", next_check())
        chk.add(day.replace(day=12), "Riverbend Power & Light", -rng.uniform(58, 142), "Utilities:Electric",
                check=next_check())
        chk.add(day.replace(day=14), "Northgate Water Co.", -rng.uniform(24, 41), "Utilities:Water",
                check=next_check())
        chk.add(day.replace(day=18), "Lakeshore Telephone", -rng.uniform(38, 66), "Utilities:Telephone",
                check=next_check())
        chk.add(day.replace(day=21), "Valley Cable TV", -32.95, "Utilities:Cable")
        chk.add(day.replace(day=25), "Evergreen Auto Insurance", -86.50, "Insurance:Auto", check=next_check())
        if day.year >= 2000:
            chk.add(day.replace(day=22), "Dial-Up Online Services", -21.95, "Utilities:Internet")

        # Monthly saving and card payment (transfers).
        chk.add(day.replace(day=16), "Transfer to Savings", -250.00, f"[{SAVINGS}]")
        sav.add(day.replace(day=16), "Transfer from Checking", 250.00, f"[{CHECKING}]")
        sav.add(day.replace(day=28), "Interest Earned", round(rng.uniform(18, 26), 2), "Interest Income")

        # Cash withdrawals and spending.
        for d in (day.replace(day=6), day.replace(day=20)):
            chk.add(d, "ATM Withdrawal", -65.00, f"[{CASH}]")
            cash.add(d, "ATM Withdrawal", 65.00, f"[{CHECKING}]")
            cash.add(d + timedelta(days=1), "Sunrise Diner", -rng.uniform(9, 24), "Dining")
            cash.add(d + timedelta(days=3), "Parking & Tolls", -rng.uniform(6, 15), "Auto:Parking")
            cash.add(d + timedelta(days=5), "Farmers Market", -rng.uniform(14, 38), "Groceries")
            cash.add(d + timedelta(days=8), "Corner Newsstand", -rng.uniform(4, 11), "Entertainment")

        # Groceries by check, split between food and household goods.
        for wk in (2, 9, 16, 23):
            food = rng.uniform(62, 118)
            home = rng.uniform(8, 29)
            chk.add(day.replace(day=wk), "Maple Street Market", -(food + home), "", "Weekly groceries",
                    next_check(), splits=[("Groceries", "Food", -food), ("Household", "Supplies", -home)])

        # Credit card spending.
        statement = 0.0
        for _ in range(rng.randint(5, 9)):
            payee, cat, lo, hi = rng.choice([
                ("Pine Valley Gas", "Auto:Fuel", 14, 32),
                ("Pine Valley Gas", "Auto:Fuel", 14, 32),
                ("Downtown Cinema", "Entertainment", 12, 28),
                ("Bookworm Books", "Entertainment", 9, 45),
                ("Harbor Hardware", "Home:Repairs", 11, 96),
                ("Corner Pharmacy", "Medical", 7, 54),
                ("Golden Wok", "Dining", 18, 46),
                ("Mainline Department Store", "Clothing", 25, 140),
            ])
            amt = round(rng.uniform(lo, hi), 2)
            statement += amt
            card.add(day + timedelta(days=rng.randint(0, 26)), payee, -amt, cat)
        pay_day = day.replace(day=27)
        statement = round(statement, 2)
        card.add(pay_day, "Payment - Thank You", statement, f"[{CHECKING}]")
        chk.add(pay_day, f"{CARD} Payment", -statement, f"[{CARD}]", "Pay statement in full", next_check())

    # Occasional bigger events.
    card.add(date(1999, 7, 9), "Coastal Airlines", -412.80, "Travel", "Summer trip airfare")
    card.add(date(1999, 7, 21), "Seaside Inn", -538.00, "Travel", "4 nights")
    chk.add(date(1999, 7, 27), f"{CARD} Payment", -950.80, f"[{CARD}]", "Trip balance", next_check())
    card.add(date(1999, 7, 27), "Payment - Thank You", 950.80, f"[{CHECKING}]")
    chk.add(date(2000, 4, 14), "Lakeside Widget Works", 1200.00, "Bonus", "Annual bonus")
    chk.add(date(2000, 4, 15), "IRS", -640.00, "Taxes:Federal", "1999 balance due", next_check())
    chk.add(date(2000, 9, 8), "Harbor Hardware", -1835.00, "Home:Repairs", "New water heater", next_check())
    sav.add(date(2000, 12, 18), "Transfer to Checking", -1500.00, f"[{CHECKING}]", "Holiday gifts")
    chk.add(date(2000, 12, 18), "Transfer from Savings", 1500.00, f"[{SAVINGS}]", "Holiday gifts")
    chk.add(date(2001, 3, 30), "State Revenue Dept.", 214.00, "Taxes:State", "2000 refund")
    chk.add(date(2001, 6, 12), "Dr. Alvarez Family Dental", -265.00, "Medical", "Cleaning & x-rays",
            next_check())
    chk.add(date(2001, 8, 3), "City Animal Shelter", -75.00, "Gifts & Donations", "Adoption donation",
            next_check())

    accounts = [chk.to_haste(), sav.to_haste(), card.to_haste(), cash.to_haste()]

    bills = [
        ("Hilltop Savings & Loan", 1125.40, "2002-01-03", CHECKING, "Housing:Mortgage", True),
        ("Riverbend Power & Light", 96.00, "2002-01-12", CHECKING, "Utilities:Electric", False),
        ("Northgate Water Co.", 32.00, "2002-01-14", CHECKING, "Utilities:Water", False),
        ("Lakeshore Telephone", 52.00, "2002-01-18", CHECKING, "Utilities:Telephone", False),
        ("Valley Cable TV", 32.95, "2002-01-21", CHECKING, "Utilities:Cable", True),
        ("Dial-Up Online Services", 21.95, "2002-01-22", CHECKING, "Utilities:Internet", True),
        ("Evergreen Auto Insurance", 86.50, "2002-01-25", CHECKING, "Insurance:Auto", False),
        (f"{CARD} Payment", 450.00, "2002-01-27", CHECKING, f"[{CARD}]", False),
    ]
    budgets = [
        ("Salary", True, 2860.00), ("Interest Income", True, 22.00),
        ("Housing:Mortgage", False, 1125.40), ("Groceries", False, 450.00),
        ("Household", False, 75.00), ("Utilities:Electric", False, 110.00),
        ("Utilities:Telephone", False, 55.00), ("Auto:Fuel", False, 90.00),
        ("Dining", False, 120.00), ("Entertainment", False, 80.00),
        ("Clothing", False, 60.00), ("Medical", False, 40.00),
    ]

    return {
        "accounts": accounts,
        "scheduledBills": [
            {"id": f"bill-{i + 1}", "payee": p, "amount": a, "frequency": "Monthly", "nextDueDate": d,
             "accountName": acct, "category": c, "memo": "", "isAutoPay": auto, "isPaid": False}
            for i, (p, a, d, acct, c, auto) in enumerate(bills)
        ],
        "budgetCategories": [
            {"id": f"budget-{i + 1}", "categoryName": n, "isIncome": inc, "monthlyBudget": amt}
            for i, (n, inc, amt) in enumerate(budgets)
        ],
    }


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(build(), separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Wrote {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
