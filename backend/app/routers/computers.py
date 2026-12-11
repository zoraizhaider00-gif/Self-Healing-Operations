"""Domain Computers Management router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.security import get_current_admin
from app.db.database import get_db
from app.db.models import AdminSession, AdminUser
from app.schemas import ComputerCreateRequest, ComputerMoveRequest
from app.services.ad_client import ADConnectionError, ADOperationError
from app.services.audit import record_activity
from app.services.directory_service import DirectoryService

router = APIRouter(prefix="/api/computers", tags=["Computers"])


@router.get("")
def list_computers(
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    svc = DirectoryService(db)
    try:
        return {"mode": svc.mode, "items": svc.list_computers()}
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("", status_code=status.HTTP_201_CREATED)
def create_computer(
    payload: ComputerCreateRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        comp = svc.create_computer(payload.model_dump())
        record_activity(
            db,
            actor_username=admin.username,
            action="COMPUTER_CREATED",
            target_type="Computer",
            target_name=comp["name"],
            target_dn=comp["dn"],
            mode=svc.mode,
            details={"os": comp["os_name"]},
            request=request,
        )
        return {"mode": svc.mode, "computer": comp}
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/{name}/enable")
def enable_computer(
    name: str,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        svc.set_computer_enabled(name, True)
        record_activity(
            db,
            actor_username=admin.username,
            action="COMPUTER_ENABLED",
            target_type="Computer",
            target_name=name,
            mode=svc.mode,
            request=request,
        )
        return {"ok": True, "message": f"Computer '{name}' enabled."}
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/{name}/disable")
def disable_computer(
    name: str,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        svc.set_computer_enabled(name, False)
        record_activity(
            db,
            actor_username=admin.username,
            action="COMPUTER_DISABLED",
            target_type="Computer",
            target_name=name,
            mode=svc.mode,
            request=request,
        )
        return {"ok": True, "message": f"Computer '{name}' disabled."}
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/{name}/move")
def move_computer(
    name: str,
    payload: ComputerMoveRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        svc.move_computer(name, payload.ou_dn, payload.department)
        record_activity(
            db,
            actor_username=admin.username,
            action="COMPUTER_MOVED",
            target_type="Computer",
            target_name=name,
            target_dn=payload.ou_dn,
            mode=svc.mode,
            request=request,
        )
        return {"ok": True, "message": f"Computer '{name}' moved to {payload.ou_dn}."}
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
