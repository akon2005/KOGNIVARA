from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.database import get_db
from app.models.organization import (
    Organization,
    PasswordResetToken,
    RefreshToken,
    Role,
    RolePermission,
    User,
    UserDepartmentMembership,
)
from app.schemas.auth import (
    DepartmentMembershipSummary,
    LoginRequest,
    LogoutRequest,
    PasswordResetConfirmBody,
    PasswordResetRequestBody,
    ProfileUpdateRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserProfileResponse,
)
from app.security.auth import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.security.rbac import ROLE_EMPLOYEE, CurrentUser, get_current_user
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/auth", tags=["Authentication"])


def build_user_profile(db: Session, user: User) -> UserProfileResponse:
    stmt = (
        select(User)
        .options(
            selectinload(User.organization),
            selectinload(User.role).selectinload(Role.role_permissions).selectinload(RolePermission.permission),
            selectinload(User.department_memberships).selectinload(UserDepartmentMembership.department),
        )
        .where(User.id == user.id)
    )
    loaded = db.scalar(stmt)
    assert loaded is not None
    depts = [
        DepartmentMembershipSummary(
            department_id=m.department_id,
            department_name=m.department.name,
            department_code=m.department.code,
            is_department_admin=m.is_department_admin,
            is_primary=m.is_primary,
        )
        for m in loaded.department_memberships
        if m.department is not None
    ]
    perms = sorted({rp.permission.code for rp in loaded.role.role_permissions})
    return UserProfileResponse(
        id=loaded.id,
        organization_id=loaded.organization_id,
        organization_name=loaded.organization.name,
        email=loaded.email,
        full_name=loaded.full_name,
        job_title=loaded.job_title,
        role=loaded.role.name,
        role_display_name=loaded.role.display_name,
        is_active=loaded.is_active,
        permissions=perms,
        departments=depts,
        last_login_at=loaded.last_login_at,
        created_at=loaded.created_at,
    )


def _issue_tokens(db: Session, user: User) -> TokenResponse:
    settings = get_settings()
    access = create_access_token(user.id, user.organization_id, user.role.name)
    raw_refresh = generate_opaque_token()
    refresh_rec = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(refresh_rec)
    db.flush()
    return TokenResponse(
        access_token=access,
        refresh_token=raw_refresh,
        expires_in_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=build_user_profile(db, user),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.scalar(
        select(User)
        .options(selectinload(User.role))
        .where(User.email == payload.email.lower(), User.deleted_at.is_(None))
    )
    client_ip = request.client.host if request.client else None
    if user is None or not verify_password(payload.password, user.hashed_password):
        record_audit_log(
            db,
            action="auth.login",
            resource_type="user",
            actor_email=payload.email.lower(),
            outcome="failure",
            ip_address=client_ip,
            metadata={"reason": "invalid_credentials"},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated")

    user.last_login_at = datetime.now(timezone.utc)
    token_resp = _issue_tokens(db, user)
    record_audit_log(
        db,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
        organization_id=user.organization_id,
        actor_user_id=user.id,
        actor_email=user.email,
        outcome="success",
        ip_address=client_ip,
    )
    db.commit()
    return token_resp


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    org = db.scalar(select(Organization).where(Organization.slug == payload.organization_slug))
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    existing = db.scalar(
        select(User).where(User.organization_id == org.id, User.email == payload.email.lower())
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    role = db.scalar(select(Role).where(Role.name == ROLE_EMPLOYEE))
    if role is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Default role missing")

    user = User(
        organization_id=org.id,
        role_id=role.id,
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        job_title=payload.job_title,
        hashed_password=hash_password(payload.password),
        is_active=True,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()

    if payload.department_id:
        db.add(
            UserDepartmentMembership(
                user_id=user.id,
                department_id=payload.department_id,
                is_department_admin=False,
                is_primary=True,
            )
        )
        db.flush()

    # Load role relationship
    user = db.scalar(select(User).options(selectinload(User.role)).where(User.id == user.id))
    assert user is not None
    token_resp = _issue_tokens(db, user)
    record_audit_log(
        db,
        action="auth.register",
        resource_type="user",
        resource_id=user.id,
        organization_id=org.id,
        actor_user_id=user.id,
        actor_email=user.email,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return token_resp


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(payload: RefreshRequest, db: Session = Depends(get_db)) -> TokenResponse:
    t_hash = hash_token(payload.refresh_token)
    rec = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == t_hash))
    now = datetime.now(timezone.utc)
    if rec is None or rec.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    exp = rec.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp <= now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired")

    user = db.scalar(
        select(User)
        .options(selectinload(User.role))
        .where(User.id == rec.user_id, User.deleted_at.is_(None), User.is_active.is_(True))
    )
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User unavailable")

    # Rotate refresh token
    rec.revoked_at = now
    resp = _issue_tokens(db, user)
    db.commit()
    return resp


@router.post("/logout")
def logout(
    payload: LogoutRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    if payload.refresh_token:
        rec = db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == hash_token(payload.refresh_token),
                RefreshToken.user_id == current_user.id,
            )
        )
        if rec and rec.revoked_at is None:
            rec.revoked_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        action="auth.logout",
        resource_type="user",
        resource_id=current_user.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
    )
    db.commit()
    return {"status": "signed_out"}


@router.get("/me", response_model=UserProfileResponse)
def get_me(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    return build_user_profile(db, current_user.user)


@router.patch("/me", response_model=UserProfileResponse)
def update_me(
    payload: ProfileUpdateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    user = db.get(User, current_user.id)
    assert user is not None
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.job_title is not None:
        user.job_title = payload.job_title.strip()
    if payload.new_password:
        if not payload.current_password or not verify_password(payload.current_password, user.hashed_password):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
        user.hashed_password = hash_password(payload.new_password)

    record_audit_log(
        db,
        action="auth.profile_update",
        resource_type="user",
        resource_id=user.id,
        organization_id=user.organization_id,
        actor_user_id=user.id,
        actor_email=user.email,
    )
    db.commit()
    return build_user_profile(db, user)


@router.post("/password-reset/request")
def request_password_reset(
    payload: PasswordResetRequestBody,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    user = db.scalar(select(User).where(User.email == payload.email.lower(), User.deleted_at.is_(None)))
    if user:
        raw_token = generate_opaque_token()
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
                created_by_ip=request.client.host if request.client else None,
            )
        )
        record_audit_log(
            db,
            action="auth.password_reset_request",
            resource_type="user",
            resource_id=user.id,
            organization_id=user.organization_id,
            actor_email=user.email,
        )
        db.commit()
    return {"message": "If an account exists for that email, a password reset workflow has been initiated."}


@router.post("/password-reset/confirm")
def confirm_password_reset(
    payload: PasswordResetConfirmBody,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    rec = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(payload.token))
    )
    now = datetime.now(timezone.utc)
    if rec is None or rec.used_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or used reset token")
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp <= now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token expired")

    user = db.get(User, rec.user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    user.hashed_password = hash_password(payload.new_password)
    rec.used_at = now
    db.commit()
    return {"message": "Password updated successfully"}
