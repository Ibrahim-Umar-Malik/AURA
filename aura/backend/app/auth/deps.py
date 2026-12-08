"""Admin authentication for the REST API: every admin endpoint depends on require_admin."""
import time

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from app.auth.jwt_handler import decode_token
from app.database import AsyncSessionLocal
from app.models.user import Admin, UserRole

_bearer = HTTPBearer(auto_error=False)

# Every admin request checks the account; remembering it briefly saves a database round trip
# (~0.5 s to a distant database) on each call. Deactivation takes effect within this window.
_ADMIN_TTL = 60.0
_admins: dict[str, tuple[Admin, float]] = {}


def forget_admin(username: str | None = None):
    """Drop cached accounts (after an account changes)."""
    if username is None:
        _admins.clear()
    else:
        _admins.pop(username, None)


async def admin_from_token(token: str | None) -> Admin | None:
    """The active admin/agent a token belongs to, or None."""
    if not token:
        return None
    try:
        payload = decode_token(token)
    except ValueError:
        return None
    if payload.get("type") != "access" or not payload.get("sub"):
        return None
    username = payload["sub"]
    hit = _admins.get(username)
    if hit and hit[1] > time.monotonic():
        admin = hit[0]
    else:
        async with AsyncSessionLocal() as db:
            admin = (await db.execute(select(Admin).where(Admin.username == username))).scalar_one_or_none()
        if admin:
            _admins[username] = (admin, time.monotonic() + _ADMIN_TTL)
    return admin if admin and admin.isActive else None


async def require_admin(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Admin:
    admin = await admin_from_token(creds.credentials if creds else None)
    if not admin:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to the admin portal",
                            headers={"WWW-Authenticate": "Bearer"})
    return admin


async def require_admin_role(admin: Admin = Depends(require_admin)) -> Admin:
    """Admins only (not agents): user management and settings."""
    if admin.role != UserRole.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admins can do this")
    return admin
