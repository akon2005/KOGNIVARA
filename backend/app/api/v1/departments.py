from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.document import Document
from app.models.organization import Department, UserDepartmentMembership
from app.schemas.organization import DepartmentCreate, DepartmentResponse, DepartmentUpdate
from app.security.rbac import ROLE_SUPER_ADMIN, CurrentUser, get_current_user, require_roles
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/departments", tags=["Departments"])


def _serialize_dept(db: Session, dept: Department) -> DepartmentResponse:
    member_count = db.scalar(
        select(func.count(UserDepartmentMembership.id)).where(
            UserDepartmentMembership.department_id == dept.id
        )
    ) or 0
    doc_count = db.scalar(
        select(func.count(Document.id)).where(
            Document.department_id == dept.id,
            Document.deleted_at.is_(None),
        )
    ) or 0
    return DepartmentResponse(
        id=dept.id,
        organization_id=dept.organization_id,
        name=dept.name,
        code=dept.code,
        description=dept.description,
        is_active=dept.is_active,
        member_count=int(member_count),
        document_count=int(doc_count),
        created_at=dept.created_at,
    )


@router.get("", response_model=List[DepartmentResponse])
def list_departments(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[DepartmentResponse]:
    stmt = (
        select(Department)
        .where(
            Department.organization_id == current_user.organization_id,
            Department.deleted_at.is_(None),
        )
        .order_by(Department.name)
    )
    depts = db.scalars(stmt).all()
    return [_serialize_dept(db, d) for d in depts]


@router.post("", response_model=DepartmentResponse, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate,
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> DepartmentResponse:
    code = payload.code.strip().upper()
    existing = db.scalar(
        select(Department).where(
            Department.organization_id == current_user.organization_id,
            Department.code == code,
            Department.deleted_at.is_(None),
        )
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Department code already exists")

    dept = Department(
        organization_id=current_user.organization_id,
        name=payload.name.strip(),
        code=code,
        description=payload.description,
        is_active=True,
    )
    db.add(dept)
    db.flush()
    record_audit_log(
        db,
        action="department.create",
        resource_type="department",
        resource_id=dept.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"code": code, "name": dept.name},
    )
    db.commit()
    return _serialize_dept(db, dept)


@router.patch("/{department_id}", response_model=DepartmentResponse)
def update_department(
    department_id: str,
    payload: DepartmentUpdate,
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> DepartmentResponse:
    dept = db.scalar(
        select(Department).where(
            Department.id == department_id,
            Department.organization_id == current_user.organization_id,
            Department.deleted_at.is_(None),
        )
    )
    if dept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")

    if payload.name is not None:
        dept.name = payload.name.strip()
    if payload.description is not None:
        dept.description = payload.description
    if payload.is_active is not None:
        dept.is_active = payload.is_active

    record_audit_log(
        db,
        action="department.update",
        resource_type="department",
        resource_id=dept.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
    )
    db.commit()
    return _serialize_dept(db, dept)


@router.delete("/{department_id}")
def delete_department(
    department_id: str,
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    dept = db.scalar(
        select(Department).where(
            Department.id == department_id,
            Department.organization_id == current_user.organization_id,
            Department.deleted_at.is_(None),
        )
    )
    if dept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")

    dept.is_active = False
    dept.deleted_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        action="department.delete",
        resource_type="department",
        resource_id=dept.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
    )
    db.commit()
    return {"status": "deleted"}
