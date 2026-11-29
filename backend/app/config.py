"""Application settings loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    static_dir: Path
    migrations_dir: Path
    auth_mode: str  # "headers" (fail-closed) or "none" (local dev)
    member_can_import: bool
    app_title: str
    max_upload_bytes: int

    @property
    def db_path(self) -> Path:
        return self.data_dir / "hasty.db"

    @property
    def imports_dir(self) -> Path:
        return self.data_dir / "imports"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    backend_root = Path(__file__).resolve().parent.parent
    data_dir = Path(os.getenv("HASTY_DATA_DIR", "/data")).resolve()
    static_dir = Path(os.getenv("HASTY_STATIC_DIR", str(backend_root / "static"))).resolve()
    migrations_dir = Path(
        os.getenv("HASTY_MIGRATIONS_DIR", str(backend_root / "migrations"))
    ).resolve()
    auth_mode = os.getenv("HASTY_AUTH_MODE", "headers").strip().lower()
    if auth_mode not in ("headers", "none"):
        auth_mode = "headers"
    return Settings(
        data_dir=data_dir,
        static_dir=static_dir,
        migrations_dir=migrations_dir,
        auth_mode=auth_mode,
        member_can_import=_env_bool("HASTY_MEMBER_CAN_IMPORT", False),
        app_title=os.getenv("HASTY_APP_TITLE", "Hasty"),
        max_upload_bytes=int(os.getenv("HASTY_MAX_UPLOAD_BYTES", str(50 * 1024 * 1024))),
    )
