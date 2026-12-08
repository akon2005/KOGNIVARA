from dataclasses import dataclass, field
from typing import Callable, List, Set

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.models.organization import Role, RolePermission, User
from app.security.auth import decode_access_token

ROLE_SUPER_ADMIN = "super_admin"
ROLE_DEPARTMENT_ADMIN = "department_admin"
ROLE_EMPLOYEE = "employee"

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class CurrentUser:
    user: User
    role_name: str
    organization_id: str
    department_ids: List[str] = field(default_factory=list)
    admin_department_ids: List[str] = field(default_factory=list)
    permissions: Set[str] = field(default_factory=set)

    @property
    def id(self) -> str:
        return self.user.id

    @property
    def is_super_admin(self) -> bool:
        return self.role_name == ROLE_SUPER_ADMIN

    @property
    def is_department_admin(self) -> bool:
        return self.role_name == ROLE_DEPARTMENT_ADMIN


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> CurrentUser:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        ) from exc

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token payload",
        )

    stmt = (
        select(User)
        .options(
            selectinload(User.role).selectinload(Role.role_permissions).selectinload(RolePermission.permission),
            selectinload(User.department_memberships),
        )
        .where(User.id == user_id, User.deleted_at.is_(None))
    )
    user = db.scalar(stmt)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or does not exist",
        )

    department_ids = [m.department_id for m in user.department_memberships]
    admin_dept_ids = [m.department_id for m in user.department_memberships if m.is_department_admin]
    perm_codes = {rp.permission.code for rp in user.role.role_permissions}

    return CurrentUser(
        user=user,
        role_name=user.role.name,
        organization_id=user.organization_id,
        department_ids=department_ids,
        admin_department_ids=admin_dept_ids,
        permissions=perm_codes,
    )


def require_roles(*allowed_roles: str) -> Callable[[CurrentUser], CurrentUser]:
    def dependency(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if current_user.role_name not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role privileges for this operation",
            )
        return current_user

    return dependency


def require_permissions(*required_codes: str) -> Callable[[CurrentUser], CurrentUser]:
    def dependency(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if current_user.is_super_admin:
            return current_user
        missing = [code for code in required_codes if code not in current_user.permissions]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Missing required permissions",
            )
        return current_user

    return dependency
