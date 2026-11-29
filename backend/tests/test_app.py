"""Backend unit and integration tests for Hasty Web."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402

SAMPLE_BACKUP = {
    "accounts": [
        {
            "id": "acct-checking",
            "name": "Primary Checking",
            "type": "Bank",
            "balance": 1250.5,
            "transactions": [
                {
                    "id": "tx-1",
                    "accountName": "Primary Checking",
                    "date": "2001-01-15T12:00:00Z",
                    "dateString": "2001-01-15",
                    "checkNumber": "",
                    "payee": "Opening Balance",
                    "memo": "",
                    "category": "[Primary Checking]",
                    "amount": 1500.0,
                    "clearedStatus": "X",
                    "runningBalance": 1500.0,
                    "splits": [],
                },
                {
                    "id": "tx-2",
                    "accountName": "Primary Checking",
                    "date": "2001-02-01T12:00:00Z",
                    "dateString": "2001-02-01",
                    "checkNumber": "101",
                    "payee": "Corner Market",
                    "memo": "Weekly groceries & supplies",
                    "category": "",
                    "amount": -249.5,
                    "clearedStatus": "c",
                    "runningBalance": 1250.5,
                    "splits": [
                        {
                            "id": "sp-1",
                            "category": "Groceries",
                            "memo": "Food",
                            "amount": -200.0,
                        },
                        {
                            "id": "sp-2",
                            "category": "Household",
                            "memo": "Paper goods",
                            "amount": -49.5,
                        },
                    ],
                },
            ],
        },
        {
            "id": "acct-card",
            "name": "Rewards Card",
            "type": "Credit Card",
            "balance": -120.0,
            "transactions": [
                {
                    "id": "tx-3",
                    "accountName": "Rewards Card",
                    "date": "2001-02-10T12:00:00Z",
                    "dateString": "2001-02-10",
                    "checkNumber": "",
                    "payee": "Bookshop",
                    "memo": "Reference books",
                    "category": "Books",
                    "amount": -120.0,
                    "clearedStatus": "",
                    "runningBalance": -120.0,
                    "splits": [],
                }
            ],
        },
    ],
    "scheduledBills": [
        {
            "id": "bill-1",
            "payee": "Internet Co",
            "amount": 50.0,
            "frequency": "Monthly",
            "nextDueDate": "2002-04-28T13:20:00Z",
            "accountName": "Primary Checking",
            "category": "Utilities",
            "memo": "DSL",
            "isAutoPay": False,
            "isPaid": False,
        }
    ],
    "budgetCategories": [
        {
            "id": "bud-1",
            "categoryName": "Groceries",
            "isIncome": False,
            "monthlyBudget": 400.0,
        }
    ],
}

ADMIN_HEADERS = {
    "X-Auth-Email": "admin@example.com",
    "X-Auth-User": "Admin",
    "X-Auth-Roles": "founder",
}

VIEWER_HEADERS = {
    "X-Auth-Email": "viewer@example.com",
    "X-Auth-User": "Viewer",
    "X-Auth-Roles": "member",
}


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("HASTY_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("HASTY_AUTH_MODE", "headers")
    monkeypatch.setenv("HASTY_MEMBER_CAN_IMPORT", "false")
    get_settings.cache_clear()
    init_db(get_settings())
    return TestClient(app)


def test_health_unauthenticated(client: TestClient) -> None:
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_fail_closed_without_auth_headers(client: TestClient) -> None:
    res = client.get("/api/summary")
    assert res.status_code == 401


def test_viewer_cannot_import_admin_can(client: TestClient) -> None:
    raw = json.dumps(SAMPLE_BACKUP).encode("utf-8")

    # Viewer gets 403 on import
    res_viewer = client.post(
        "/api/imports",
        headers=VIEWER_HEADERS,
        files={"file": ("backup.json", raw, "application/json")},
    )
    assert res_viewer.status_code == 403

    # Admin succeeds
    res_admin = client.post(
        "/api/imports",
        headers=ADMIN_HEADERS,
        files={"file": ("backup.json", raw, "application/json")},
    )
    assert res_admin.status_code == 201
    body = res_admin.json()
    assert body["account_count"] == 2
    assert body["transaction_count"] == 3
    assert body["bill_count"] == 1
    assert body["budget_count"] == 1


def test_queries_reports_splits_and_csv(client: TestClient) -> None:
    raw = json.dumps(SAMPLE_BACKUP).encode("utf-8")
    res = client.post(
        "/api/imports",
        headers=ADMIN_HEADERS,
        files={"file": ("backup.json", raw, "application/json")},
    )
    assert res.status_code == 201

    # Summary
    summary = client.get("/api/summary", headers=VIEWER_HEADERS).json()
    assert summary["net_worth"] == pytest.approx(1130.5)
    assert summary["account_count"] == 2
    assert summary["transaction_count"] == 3

    # Transactions search & splits
    txs = client.get("/api/transactions", params={"q": "Corner"}, headers=VIEWER_HEADERS).json()
    assert txs["total"] == 1
    assert len(txs["items"][0]["splits"]) == 2

    # Category report excludes [Transfers] by default
    cat = client.get("/api/reports/categories", headers=VIEWER_HEADERS).json()
    cats = {i["category"] for i in cat["items"]}
    assert "[Primary Checking]" not in cats
    assert "Books" in cats

    # Cashflow
    cf = client.get(
        "/api/reports/cashflow", params={"granularity": "year"}, headers=VIEWER_HEADERS
    ).json()
    assert len(cf) == 1
    assert cf[0]["period"] == "2001"

    # Bills & budgets
    assert len(client.get("/api/bills", headers=VIEWER_HEADERS).json()) == 1
    assert len(client.get("/api/budgets", headers=VIEWER_HEADERS).json()) == 1

    # CSV export
    csv_res = client.get("/api/export/csv", headers=VIEWER_HEADERS)
    assert csv_res.status_code == 200
    assert "Corner Market" in csv_res.text


def test_snapshot_activation(client: TestClient) -> None:
    raw1 = json.dumps(SAMPLE_BACKUP).encode("utf-8")
    r1 = client.post(
        "/api/imports",
        headers=ADMIN_HEADERS,
        files={"file": ("first.json", raw1, "application/json")},
    )
    assert r1.status_code == 201
    first_id = r1.json()["id"]

    empty_backup = {"accounts": [], "scheduledBills": [], "budgetCategories": []}
    r2 = client.post(
        "/api/imports",
        headers=ADMIN_HEADERS,
        files={"file": ("empty.json", json.dumps(empty_backup).encode(), "application/json")},
    )
    assert r2.status_code == 201
    assert client.get("/api/summary", headers=VIEWER_HEADERS).json()["account_count"] == 0

    # Roll back to first snapshot
    r_act = client.post(f"/api/imports/{first_id}/activate", headers=ADMIN_HEADERS)
    assert r_act.status_code == 200
    assert client.get("/api/summary", headers=VIEWER_HEADERS).json()["account_count"] == 2
