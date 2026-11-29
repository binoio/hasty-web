"""Forward-auth header parsing and role checks for RBAC-protected deployments."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status

from .config import Settings, get_settings

EMAIL_HEADERS = (
    "x-auth-email",
    "x-auth-request-email",
    "x-forwarded-email",
    "remote-email",
)
USER_HEADERS = (
    "x-auth-user",
    "x-auth-request-user",
    "x-auth-request-preferred-username",
    "remote-user",
)
ROLE_HEADERS = (
    "x-auth-roles",
    "x-auth-request-roles",
    "x-forwarded-groups",
    "remote-groups",
)

IMPORT_ROLES = frozenset({"founder", "super_admin", "admin", "editor"})


@dataclass(frozen=True)
class AuthUser:
    email: str
    display_name: str
    roles: tuple[str, ...]
    can_view: bool
    can_import: bool
    auth_mode: str

    @property
    def primary_role(self) -> str:
        for role in ("founder", "super_admin", "admin", "editor", "member", "viewer"):
            if role in self.roles:
                return role
        return "viewer"


def _first_header(request: Request, names: tuple[str, ...]) -> str:
    for name in names:
        val = request.headers.get(name, "").strip()
        if val:
            return val
    return ""


def parse_roles(raw: str) -> tuple[str, ...]:
    parts = [p.strip().lower() for p in raw.split(",") if p.strip()]
    return tuple(dict.fromkeys(parts))


def get_current_user(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> AuthUser:
    if settings.auth_mode == "none":
        return AuthUser(
            email="local@localhost",
            display_name="Local User",
            roles=("founder",),
            can_view=True,
            can_import=True,
            auth_mode="none",
        )

    email = _first_header(request, EMAIL_HEADERS).lower()
    if not email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required (missing proxy auth header).",
        )

    display_name = _first_header(request, USER_HEADERS) or email.split("@")[0]
    roles = parse_roles(_first_header(request, ROLE_HEADERS))
    can_import = bool(IMPORT_ROLES.intersection(roles)) or (
        settings.member_can_import and "member" in roles
    )

    return AuthUser(
        email=email,
        display_name=display_name,
        roles=roles,
        can_view=True,
        can_import=can_import,
        auth_mode="headers",
    )


def require_import_permission(user: AuthUser = Depends(get_current_user)) -> AuthUser:
    if not user.can_import:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Import permission required (admin/founder role).",
        )
    return user
