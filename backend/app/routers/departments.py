"""Departments & Organizational Units router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.security import get_current_admin
from app.db.database import get_db
from app.db.models import AdminSession, AdminUser
from app.schemas import DepartmentCreateRequest, DepartmentUpdateRequest
from app.services.ad_client import ADConnectionError, ADOperationError
from app.services.audit import record_activity
from app.services.directory_service import DirectoryService

router = APIRouter(prefix="/api/departments", tags=["Departments"])


@router.get("")
def list_departments(
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    svc = DirectoryService(db)
    try:
        items = svc.list_departments()
        return {"mode": svc.mode, "items": items}
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("", status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreateRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        dept = svc.create_department(payload.model_dump())
        record_activity(
            db,
            actor_username=admin.username,
            action="DEPARTMENT_OU_CREATED",
            target_type="Department",
            target_name=dept["name"],
            target_dn=dept["ou_dn"],
            mode=svc.mode,
            details={"vlan_id": dept.get("vlan_id"), "subnet": dept.get("subnet")},
            request=request,
        )
        return {"mode": svc.mode, "department": dept}
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.put("/{name}")
def update_department(
    name: str,
    payload: DepartmentUpdateRequest,
    request: Request,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    admin, _ = auth
    svc = DirectoryService(db)
    try:
        dept = svc.update_department_meta(name, payload.model_dump(exclude_unset=True))
        record_activity(
            db,
            actor_username=admin.username,
            action="DEPARTMENT_UPDATED",
            target_type="Department",
            target_name=name,
            target_dn=dept.get("ou_dn", ""),
            mode=svc.mode,
            details=payload.model_dump(exclude_unset=True),
            request=request,
        )
        return {"mode": svc.mode, "department": dept}
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/{name}/users")
def get_department_users(
    name: str,
    auth: tuple[AdminUser, AdminSession] = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    svc = DirectoryService(db)
    try:
        users = svc.list_users()
        filtered = [
            u
            for u in users
            if u["department"].lower() == name.lower() or f"ou={name.lower()}" in u["ou_dn"].lower()
        ]
        return {"mode": svc.mode, "department": name, "items": filtered}
    except ADConnectionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ADOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
