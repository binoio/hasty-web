"""FastAPI application for Hasty Web."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import queries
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
        active = queries.active_import(conn)
    return {
        "email": user.email,
        "display_name": user.display_name,
        "roles": list(user.roles),
        "primary_role": user.primary_role,
        "can_view": user.can_view,
        "can_import": user.can_import,
        "auth_mode": user.auth_mode,
        "app_title": settings.app_title,
        "active_import": active,
    }


@app.get("/api/summary")
def summary(
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    with get_db(settings) as conn:
        return queries.summary(conn)


@app.get("/api/accounts")
def list_accounts(
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    with get_db(settings) as conn:
        return queries.list_accounts(conn)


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
    with get_db(settings) as conn:
        return queries.list_transactions(
            conn,
            sort=sort,
            limit=limit,
            offset=offset,
            account_id=account_id,
            q=q,
            category=category,
            date_from=date_from,
            date_to=date_to,
            cleared=cleared,
            tx_type=tx_type,
        )


@app.get("/api/categories")
def list_categories(
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    with get_db(settings) as conn:
        return queries.list_categories(conn)


@app.get("/api/reports/categories")
def report_categories(
    account_id: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    exclude_transfers: bool = Query(default=True),
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    with get_db(settings) as conn:
        return queries.report_categories(
            conn, account_id, date_from, date_to, exclude_transfers
        )


@app.get("/api/reports/cashflow")
def report_cashflow(
    account_id: str | None = Query(default=None),
    granularity: str = Query(default="year", pattern="^(year|month)$"),
    exclude_transfers: bool = Query(default=True),
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    with get_db(settings) as conn:
        return queries.report_cashflow(conn, account_id, granularity, exclude_transfers)


@app.get("/api/bills")
def list_bills(
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    with get_db(settings) as conn:
        return queries.list_bills(conn)


@app.get("/api/budgets")
def list_budgets(
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    with get_db(settings) as conn:
        return queries.list_budgets(conn)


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
    with get_db(settings) as conn:
        text = queries.export_csv_text(
            conn,
            account_id=account_id,
            q=q,
            category=category,
            date_from=date_from,
            date_to=date_to,
            cleared=cleared,
            tx_type=tx_type,
        )
    return StreamingResponse(
        iter([text]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="hasty-export.csv"'},
    )


@app.get("/api/imports")
def list_imports(
    _user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    with get_db(settings) as conn:
        return queries.list_imports(conn)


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
