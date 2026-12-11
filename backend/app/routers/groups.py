"""Security Groups & Permissions router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.security import get_current_admin
from app.db.database import get_db
from app.db.models import AdminSession, AdminUser
from app.schemas import GroupCreateRequest, GroupMemberRequest
from app.services.ad_client import ADConnectionError, ADOperationError
from app.services.audit import record_activity
from app.services.directory_service import DirectoryService

router = APIRouter(prefix="/api/groups", tags=["Groups"])


@router.get("")
def list_groups(
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    svc = DirectoryService(db)
    try:
        return {"mode": svc.mode, "items": svc.list_groups()}
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/{name}")
def get_group(
    name: str,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    svc = DirectoryService(db)
    try:
        return {"mode": svc.mode, "group": svc.get_group(name)}
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("", status_code=status.HTTP_201_CREATED)
def create_group(
    payload: GroupCreateRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        group = svc.create_group(payload.model_dump())
        record_activity(
            db,
            actor_username=admin.username,
            action="GROUP_CREATED",
            target_type="Group",
            target_name=group["name"],
            target_dn=group["dn"],
            mode=svc.mode,
            details={"scope": group["scope"], "group_type": group["group_type"]},
            request=request,
        )
        return {"mode": svc.mode, "group": group}
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/{name}/members")
def add_member(
    name: str,
    payload: GroupMemberRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        group = svc.modify_group_member(name, payload.username, add=True)
        record_activity(
            db,
            actor_username=admin.username,
            action="GROUP_MEMBER_ADDED",
            target_type="Group",
            target_name=name,
            target_dn=group["dn"],
            mode=svc.mode,
            details={"username": payload.username},
            request=request,
        )
        return {"mode": svc.mode, "group": group}
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.delete("/{name}/members/{username}")
def remove_member(
    name: str,
    username: str,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        group = svc.modify_group_member(name, username, add=False)
        record_activity(
            db,
            actor_username=admin.username,
            action="GROUP_MEMBER_REMOVED",
            target_type="Group",
            target_name=name,
            target_dn=group["dn"],
            mode=svc.mode,
            details={"username": username},
            request=request,
        )
        return {"mode": svc.mode, "group": group}
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.delete("/{name}")
def delete_group(
    name: str,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        svc.delete_group(name)
        record_activity(
            db,
            actor_username=admin.username,
            action="GROUP_DELETED",
            target_type="Group",
            target_name=name,
            mode=svc.mode,
            request=request,
        )
        return {"ok": True, "message": f"Group '{name}' deleted."}
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
