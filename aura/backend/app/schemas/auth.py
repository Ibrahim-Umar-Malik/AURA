from pydantic import BaseModel
from app.models.user import UserRole


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: UserRole


class UserCreate(BaseModel):
    username: str
    password: str
    role: UserRole = UserRole.AGENT


class UserResponse(BaseModel):
    userID: str
    username: str
    role: UserRole
    isActive: bool

    model_config = {"from_attributes": True}
