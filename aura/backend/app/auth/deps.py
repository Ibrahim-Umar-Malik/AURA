"""Admin authentication for the REST API: every admin endpoint depends on require_admin."""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from app.auth.jwt_handler import decode_token
from app.database import AsyncSessionLocal
from app.models.user import Admin, UserRole

_bearer = HTTPBearer(auto_error=False)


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
    async with AsyncSessionLocal() as db:
        admin = (await db.execute(select(Admin).where(Admin.username == payload["sub"]))).scalar_one_or_none()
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
