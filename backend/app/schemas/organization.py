from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


class DepartmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    code: str = Field(min_length=2, max_length=40)
    description: Optional[str] = Field(default=None, max_length=1000)


class DepartmentUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    description: Optional[str] = Field(default=None, max_length=1000)
    is_active: Optional[bool] = None


class DepartmentResponse(BaseModel):
    id: str
    organization_id: str
    name: str
    code: str
    description: Optional[str]
    is_active: bool
    member_count: int = 0
    document_count: int = 0
    created_at: datetime


class UserCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=180)
    password: str = Field(min_length=8, max_length=128)
    job_title: Optional[str] = Field(default=None, max_length=140)
    role_name: str = Field(default="employee")
    department_ids: List[str] = Field(default_factory=list)
    admin_department_ids: List[str] = Field(default_factory=list)


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=180)
    job_title: Optional[str] = Field(default=None, max_length=140)
    role_name: Optional[str] = None
    is_active: Optional[bool] = None
    department_ids: Optional[List[str]] = None
    admin_department_ids: Optional[List[str]] = None
