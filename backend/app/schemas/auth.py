from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=180)
    password: str = Field(min_length=8, max_length=128)
    job_title: Optional[str] = Field(default=None, max_length=140)
    organization_slug: str = Field(default="kognivara-demo", max_length=120)
    department_id: Optional[str] = None


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=16)


class LogoutRequest(BaseModel):
    refresh_token: Optional[str] = None


class PasswordResetRequestBody(BaseModel):
    email: EmailStr


class PasswordResetConfirmBody(BaseModel):
    token: str = Field(min_length=16)
    new_password: str = Field(min_length=8, max_length=128)


class DepartmentMembershipSummary(BaseModel):
    department_id: str
    department_name: str
    department_code: str
    is_department_admin: bool
    is_primary: bool


class UserProfileResponse(BaseModel):
    id: str
    organization_id: str
    organization_name: str
    email: str
    full_name: str
    job_title: Optional[str]
    role: str
    role_display_name: str
    is_active: bool
    permissions: List[str]
    departments: List[DepartmentMembershipSummary]
    last_login_at: Optional[datetime] = None
    created_at: datetime


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=180)
    job_title: Optional[str] = Field(default=None, max_length=140)
    current_password: Optional[str] = None
    new_password: Optional[str] = Field(default=None, min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    user: UserProfileResponse
