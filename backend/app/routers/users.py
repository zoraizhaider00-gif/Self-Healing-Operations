"""User Management API router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.security import get_current_admin
from app.db.database import get_db
from app.db.models import AdminSession, AdminUser
from app.schemas import PasswordResetRequest, UserCreateRequest, UserUpdateRequest
from app.services.ad_client import ADConnectionError, ADOperationError
from app.services.audit import record_activity
from app.services.directory_service import DirectoryService

router = APIRouter(prefix="/api/users", tags=["Users"])


def _handle_ad_err(exc: Exception):
    if isinstance(exc, ADConnectionError):
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("")
def list_users(
    search: str = "",
    department: str = "",
    status_filter: str = "",
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    svc = DirectoryService(db)
    try:
        users = svc.list_users()
    except (ADConnectionError, ADOperationError) as exc:
        _handle_ad_err(exc)

    if search:
        q = search.lower().strip()
        users = [
            u
            for u in users
            if q in u["username"].lower()
            or q in u["full_name"].lower()
            or q in u["email"].lower()
            or q in u["employee_id"].lower()
            or q in u["department"].lower()
        ]
    if department and department.lower() != "all":
        users = [u for u in users if u["department"].lower() == department.lower()]
    if status_filter and status_filter.lower() != "all":
        users = [u for u in users if u["status"].lower() == status_filter.lower()]
    return {"mode": svc.mode, "items": users, "total": len(users)}


@router.get("/{username}")
def get_user(
    username: str,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    svc = DirectoryService(db)
    try:
        return {"mode": svc.mode, "user": svc.get_user(username)}
    except (ADConnectionError, ADOperationError) as exc:
        _handle_ad_err(exc)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        created = svc.create_user(payload.model_dump())
        record_activity(
            db,
            actor_username=admin.username,
            action="USER_CREATED",
            target_type="User",
            target_name=created["username"],
            target_dn=created["dn"],
            mode=svc.mode,
            details={"department": created["department"], "email": created["email"]},
            request=request,
        )
        return {"mode": svc.mode, "user": created}
    except (ADConnectionError, ADOperationError) as exc:
        record_activity(
            db,
            actor_username=admin.username,
            action="USER_CREATE_FAILED",
            target_type="User",
            target_name=payload.username,
            status="failure",
            mode=svc.mode,
            details=str(exc),
            request=request,
        )
        _handle_ad_err(exc)


@router.put("/{username}")
def update_user(
    username: str,
    payload: UserUpdateRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        updated = svc.update_user(username, payload.model_dump(exclude_unset=True))
        record_activity(
            db,
            actor_username=admin.username,
            action="USER_UPDATED",
            target_type="User",
            target_name=updated["username"],
            target_dn=updated["dn"],
            mode=svc.mode,
            details=payload.model_dump(exclude_unset=True),
            request=request,
        )
        return {"mode": svc.mode, "user": updated}
    except (ADConnectionError, ADOperationError) as exc:
        _handle_ad_err(exc)


@router.post("/{username}/enable")
def enable_user(
    username: str,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        user = svc.set_user_enabled(username, True)
        record_activity(
            db,
            actor_username=admin.username,
            action="USER_ENABLED",
            target_type="User",
            target_name=user["username"],
            target_dn=user["dn"],
            mode=svc.mode,
            request=request,
        )
        return {"mode": svc.mode, "user": user}
    except (ADConnectionError, ADOperationError) as exc:
        _handle_ad_err(exc)


@router.post("/{username}/disable")
def disable_user(
    username: str,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        user = svc.set_user_enabled(username, False)
        record_activity(
            db,
            actor_username=admin.username,
            action="USER_DISABLED",
            target_type="User",
            target_name=user["username"],
            target_dn=user["dn"],
            mode=svc.mode,
            request=request,
        )
        return {"mode": svc.mode, "user": user}
    except (ADConnectionError, ADOperationError) as exc:
        _handle_ad_err(exc)


@router.post("/{username}/unlock")
def unlock_user(
    username: str,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        user = svc.unlock_user(username)
        record_activity(
            db,
            actor_username=admin.username,
            action="USER_UNLOCKED",
            target_type="User",
            target_name=user["username"],
            target_dn=user["dn"],
            mode=svc.mode,
            request=request,
        )
        return {"mode": svc.mode, "user": user}
    except (ADConnectionError, ADOperationError) as exc:
        _handle_ad_err(exc)


@router.post("/{username}/reset-password")
def reset_password(
    username: str,
    payload: PasswordResetRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        user = svc.reset_user_password(username, payload.new_password, payload.must_change_password)
        record_activity(
            db,
            actor_username=admin.username,
            action="USER_PASSWORD_RESET",
            target_type="User",
            target_name=user["username"],
            target_dn=user["dn"],
            mode=svc.mode,
            details={"must_change_password": payload.must_change_password},
            request=request,
        )
        return {"mode": svc.mode, "user": user, "message": "Password reset successfully."}
    except (ADConnectionError, ADOperationError) as exc:
        record_activity(
            db,
            actor_username=admin.username,
            action="USER_PASSWORD_RESET_FAILED",
            target_type="User",
            target_name=username,
            status="failure",
            mode=svc.mode,
            details=str(exc),
            request=request,
        )
        _handle_ad_err(exc)
