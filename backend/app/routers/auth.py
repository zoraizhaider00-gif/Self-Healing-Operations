"""Authentication & First-Time Administrator Setup Router."""

from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    get_current_admin,
    hash_password,
    validate_admin_password_strength,
    verify_password,
)
from app.db.database import get_db
from app.db.models import AdminSession, AdminUser
from app.schemas import (
    AdminProfile,
    AdminSetupRequest,
    ChangeAdminPasswordRequest,
    GenericActionResponse,
    LoginRequest,
    LoginResponse,
    SetupStatusResponse,
)
from app.services.audit import record_activity
from app.services.directory_service import get_or_create_ad_config

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.get("/setup-status", response_model=SetupStatusResponse)
def get_setup_status(db: Session = Depends(get_db)):
    cfg = get_or_create_ad_config(db)
    has_admin = db.query(AdminUser).count() > 0
    return SetupStatusResponse(initialized=has_admin, directory_mode=cfg.directory_mode)


@router.post("/setup", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
def setup_first_admin(payload: AdminSetupRequest, request: Request, db: Session = Depends(get_db)):
    if db.query(AdminUser).count() > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="System administrator is already initialized. Please sign in.",
        )

    pwd_errors = validate_admin_password_strength(payload.password)
    if pwd_errors:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=" ".join(pwd_errors))

    admin = AdminUser(
        username=payload.username.strip(),
        full_name=payload.full_name.strip(),
        email=payload.email.lower(),
        role="Enterprise Administrator",
        password_hash=hash_password(payload.password),
        is_active=True,
        last_login=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)

    cfg = get_or_create_ad_config(db)
    token, expires_at, _ = create_access_token(admin, db, request)
    record_activity(
        db,
        actor_username=admin.username,
        action="ADMIN_INITIAL_SETUP",
        target_type="AdminUser",
        target_name=admin.username,
        mode=cfg.directory_mode,
        details="Initialized root NEXUS AD MANAGER administrator account.",
        request=request,
    )
    return LoginResponse(
        access_token=token,
        expires_at=expires_at,
        admin=AdminProfile(
            id=admin.id,
            username=admin.username,
            full_name=admin.full_name,
            email=admin.email,
            role=admin.role,
            last_login=admin.last_login,
        ),
    )


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    cfg = get_or_create_ad_config(db)
    if db.query(AdminUser).count() == 0:
        raise HTTPException(
            status_code=status.HTTP_412_PRECONDITION_FAILED,
            detail="No administrator exists yet. Complete first-time setup first.",
        )

    admin = db.query(AdminUser).filter(AdminUser.username.ilike(payload.username.strip())).first()
    if not admin or not verify_password(payload.password, admin.password_hash):
        record_activity(
            db,
            actor_username=payload.username.strip() or "unknown",
            action="LOGIN_FAILED",
            target_type="Session",
            target_name=payload.username.strip() or "unknown",
            status="failure",
            mode=cfg.directory_mode,
            details="Invalid username or password.",
            request=request,
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid administrator credentials.")

    if not admin.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator account is disabled.")

    admin.last_login = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()

    token, expires_at, _ = create_access_token(admin, db, request)
    record_activity(
        db,
        actor_username=admin.username,
        action="LOGIN_SUCCESS",
        target_type="Session",
        target_name=admin.username,
        mode=cfg.directory_mode,
        details="Administrator signed in.",
        request=request,
    )
    return LoginResponse(
        access_token=token,
        expires_at=expires_at,
        admin=AdminProfile(
            id=admin.id,
            username=admin.username,
            full_name=admin.full_name,
            email=admin.email,
            role=admin.role,
            last_login=admin.last_login,
        ),
    )


@router.post("/logout", response_model=GenericActionResponse)
def logout(
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, session = auth
    session.revoked = True
    db.commit()
    cfg = get_or_create_ad_config(db)
    record_activity(
        db,
        actor_username=admin.username,
        action="LOGOUT",
        target_type="Session",
        target_name=admin.username,
        mode=cfg.directory_mode,
        details="Administrator signed out and revoked session token.",
        request=request,
    )
    return GenericActionResponse(ok=True, message="Signed out successfully.")


@router.get("/me", response_model=dict)
def get_me(auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin)):
    admin, session = auth
    return {
        "admin": AdminProfile(
            id=admin.id,
            username=admin.username,
            full_name=admin.full_name,
            email=admin.email,
            role=admin.role,
            last_login=admin.last_login,
        ),
        "expires_at": session.expires_at.replace(tzinfo=timezone.utc).isoformat(),
    }


@router.post("/change-password", response_model=GenericActionResponse)
def change_admin_password(
    payload: ChangeAdminPasswordRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    if not verify_password(payload.current_password, admin.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")
    pwd_errors = validate_admin_password_strength(payload.new_password)
    if pwd_errors:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=" ".join(pwd_errors))
    admin.password_hash = hash_password(payload.new_password)
    db.commit()
    cfg = get_or_create_ad_config(db)
    record_activity(
        db,
        actor_username=admin.username,
        action="ADMIN_PASSWORD_CHANGED",
        target_type="AdminUser",
        target_name=admin.username,
        mode=cfg.directory_mode,
        request=request,
    )
    return GenericActionResponse(ok=True, message="Administrator password updated successfully.")
