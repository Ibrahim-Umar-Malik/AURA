from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from datetime import datetime
from app.database import get_db
from app.models.user import Admin
from app.auth.jwt_handler import verify_password, create_access_token
from app.schemas.auth import LoginRequest, TokenResponse

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
async def login(request: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Admin).where(Admin.username == request.username))
    user = result.scalar_one_or_none()
    if not user or not verify_password(request.password, user.passwordHash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if not user.isActive:
        raise HTTPException(status_code=403, detail="Account disabled")

    user.lastLogin = datetime.utcnow()
    await db.commit()

    return TokenResponse(
        access_token=create_access_token({"sub": user.username, "role": user.role.value}),
        role=user.role,
    )
