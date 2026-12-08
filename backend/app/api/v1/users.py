from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.v1.auth import build_user_profile
from app.core.database import get_db
from app.models.organization import Department, Role, User, UserDepartmentMembership
from app.schemas.auth import UserProfileResponse
from app.schemas.organization import UserCreateRequest, UserUpdateRequest
from app.security.auth import hash_password
from app.security.rbac import (
    ROLE_DEPARTMENT_ADMIN,
    ROLE_SUPER_ADMIN,
    CurrentUser,
    require_roles,
)
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("", response_model=List[UserProfileResponse])
def list_users(
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN, ROLE_DEPARTMENT_ADMIN)),
    db: Session = Depends(get_db),
) -> List[UserProfileResponse]:
    stmt = (
        select(User)
        .options(selectinload(User.department_memberships))
        .where(User.organization_id == current_user.organization_id, User.deleted_at.is_(None))
        .order_by(User.created_at.desc())
    )
    users = list(db.scalars(stmt).all())
    if not current_user.is_super_admin:
        # Department admins see only users within their administered departments
        allowed_depts = set(current_user.admin_department_ids or current_user.department_ids)
        users = [
            u for u in users if any(m.department_id in allowed_depts for m in u.department_memberships)
        ]
    return [build_user_profile(db, u) for u in users]


@router.post("", response_model=UserProfileResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN, ROLE_DEPARTMENT_ADMIN)),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    if not current_user.is_super_admin:
        if payload.role_name == ROLE_SUPER_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Department administrators cannot create Super Administrators",
            )
        allowed_depts = set(current_user.admin_department_ids or current_user.department_ids)
        if not payload.department_ids or not set(payload.department_ids).issubset(allowed_depts):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Department administrators can only assign members to their own departments",
            )

    existing = db.scalar(
        select(User).where(
            User.organization_id == current_user.organization_id,
            User.email == payload.email.lower(),
            User.deleted_at.is_(None),
        )
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User with this email already exists")

    role = db.scalar(select(Role).where(Role.name == payload.role_name))
    if role is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role name")

    # Verify departments belong to this organization
    if payload.department_ids:
        valid_count = db.scalar(
            select(func.count(Department.id)).where(
                Department.organization_id == current_user.organization_id,
                Department.id.in_(payload.department_ids),
                Department.deleted_at.is_(None),
            )
        )
        if valid_count != len(set(payload.department_ids)):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid department ID(s)")

    user = User(
        organization_id=current_user.organization_id,
        role_id=role.id,
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        job_title=payload.job_title,
        hashed_password=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()

    admin_set = set(payload.admin_department_ids)
    for idx, dept_id in enumerate(dict.fromkeys(payload.department_ids)):
        db.add(
            UserDepartmentMembership(
                user_id=user.id,
                department_id=dept_id,
                is_department_admin=(dept_id in admin_set or payload.role_name == ROLE_DEPARTMENT_ADMIN),
                is_primary=(idx == 0),
            )
        )

    record_audit_log(
        db,
        action="user.create",
        resource_type="user",
        resource_id=user.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"created_email": user.email, "role": role.name},
    )
    db.commit()
    return build_user_profile(db, user)


@router.get("/{user_id}", response_model=UserProfileResponse)
def get_user(
    user_id: str,
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN, ROLE_DEPARTMENT_ADMIN)),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    user = db.scalar(
        select(User)
        .options(selectinload(User.department_memberships))
        .where(User.id == user_id, User.organization_id == current_user.organization_id, User.deleted_at.is_(None))
    )
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if not current_user.is_super_admin:
        allowed_depts = set(current_user.admin_department_ids or current_user.department_ids)
        if not any(m.department_id in allowed_depts for m in user.department_memberships):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    return build_user_profile(db, user)


@router.patch("/{user_id}", response_model=UserProfileResponse)
def update_user(
    user_id: str,
    payload: UserUpdateRequest,
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN, ROLE_DEPARTMENT_ADMIN)),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    user = db.scalar(
        select(User)
        .options(selectinload(User.department_memberships))
        .where(User.id == user_id, User.organization_id == current_user.organization_id, User.deleted_at.is_(None))
    )
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if not current_user.is_super_admin:
        allowed_depts = set(current_user.admin_department_ids or current_user.department_ids)
        if not any(m.department_id in allowed_depts for m in user.department_memberships):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
        if payload.role_name == ROLE_SUPER_ADMIN:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot assign Super Admin role")

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.job_title is not None:
        user.job_title = payload.job_title
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.role_name is not None:
        role = db.scalar(select(Role).where(Role.name == payload.role_name))
        if role is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role name")
        user.role_id = role.id

    if payload.department_ids is not None:
        for m in list(user.department_memberships):
            db.delete(m)
        db.flush()
        admin_set = set(payload.admin_department_ids or [])
        for idx, dept_id in enumerate(dict.fromkeys(payload.department_ids)):
            db.add(
                UserDepartmentMembership(
                    user_id=user.id,
                    department_id=dept_id,
                    is_department_admin=(dept_id in admin_set),
                    is_primary=(idx == 0),
                )
            )

    record_audit_log(
        db,
        action="user.update",
        resource_type="user",
        resource_id=user.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"updated_fields": payload.model_dump(exclude_none=True)},
    )
    db.commit()
    return build_user_profile(db, user)


@router.delete("/{user_id}")
def deactivate_user(
    user_id: str,
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    user = db.scalar(
        select(User).where(User.id == user_id, User.organization_id == current_user.organization_id)
    )
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot deactivate yourself")
    user.is_active = False
    record_audit_log(
        db,
        action="user.deactivate",
        resource_type="user",
        resource_id=user.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
    )
    db.commit()
    return {"status": "deactivated"}
