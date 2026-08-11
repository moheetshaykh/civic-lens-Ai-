"""
admin_router.py — Admin Command Center API endpoints.

Routes:
  GET  /api/admin/queue                    Priority-sorted complaint queue
  GET  /api/admin/complaints/{id}          Full complaint detail
  POST /api/admin/assign                   Assign dept + priority override
  POST /api/admin/merge-duplicate          Merge duplicate tickets
  PUT  /api/admin/complaints/{id}/status   Advance complaint workflow status
  GET  /api/admin/departments              List all departments
  GET  /api/admin/kpi                      Dashboard KPI metrics
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Complaint, Department
from app.schemas import (
    AdminAssignRequest,
    AdminStatusUpdateRequest,
    DepartmentResponse,
    MergeDuplicateRequest,
    OKResponse,
)
from app.services.complaint_manager import ComplaintManager
from app.services.analytics_engine import AnalyticsManager

router = APIRouter(prefix="/api/admin", tags=["Admin"])
_mgr = ComplaintManager()
_analytics = AnalyticsManager()


# ---------------------------------------------------------------------------
# Priority Queue
# ---------------------------------------------------------------------------

@router.get(
    "/queue",
    response_model=list[dict],
    summary="Retrieve priority-sorted complaint queue",
)
async def get_queue(
    status_filter: str | None = Query(None, alias="status"),
    priority_filter: str | None = Query(None, alias="priority"),
    category_filter: str | None = Query(None, alias="category"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> list[dict]:
    """
    Returns all complaints sorted by: Critical → High → Medium → Low,
    then by creation date (newest first). Supports status/priority/category filtering.
    """
    return _mgr.get_admin_queue(
        db=db,
        status=status_filter,
        priority=priority_filter,
        category=category_filter,
        limit=limit,
        offset=offset,
    )


# ---------------------------------------------------------------------------
# KPI Summary
# ---------------------------------------------------------------------------

@router.get(
    "/kpi",
    response_model=dict,
    summary="Admin command center KPI metrics",
)
async def get_kpi(db: Session = Depends(get_db)) -> dict:
    """Returns real-time KPI metrics for the admin dashboard header bar."""
    kpi = _analytics.get_kpi_summary(db)
    return kpi.model_dump()


# ---------------------------------------------------------------------------
# Complaint Detail
# ---------------------------------------------------------------------------

@router.get(
    "/complaints/{complaint_id}",
    response_model=dict,
    summary="Get full complaint detail by ID",
)
async def get_complaint(
    complaint_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """Full detail for a complaint — populates the admin right-panel Intelligence view."""
    c = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not c:
        raise HTTPException(status_code=404, detail=f"Complaint {complaint_id} not found")
    return ComplaintManager._serialize_detail(c)


# ---------------------------------------------------------------------------
# Department Assignment
# ---------------------------------------------------------------------------

@router.post(
    "/assign",
    response_model=dict,
    summary="Assign a complaint to a department (with optional priority override)",
)
async def assign_complaint(
    payload: AdminAssignRequest,
    db: Session = Depends(get_db),
) -> dict:
    """
    Assigns the complaint to a department. If a priority_override is provided,
    it overwrites the AI-predicted priority. Advances status Open → Assigned.
    """
    try:
        complaint = _mgr.assign_department(request=payload, db=db)
        return ComplaintManager._serialize_detail(complaint)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Status Transition
# ---------------------------------------------------------------------------

@router.put(
    "/complaints/{complaint_id}/status",
    response_model=dict,
    summary="Advance complaint workflow status",
)
async def update_status(
    complaint_id: int,
    payload: AdminStatusUpdateRequest,
    db: Session = Depends(get_db),
) -> dict:
    """
    Enforces FSM state transitions:
      Open → Assigned → In_Progress → Resolved

    Returns 422 if the requested transition is invalid.
    """
    try:
        complaint = _mgr.transition_status(
            complaint_id=complaint_id,
            new_status=payload.new_status,
            admin_notes=payload.admin_notes,
            db=db,
        )
        return ComplaintManager._serialize_detail(complaint)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Duplicate Merge
# ---------------------------------------------------------------------------

@router.post(
    "/merge-duplicate",
    response_model=dict,
    summary="Mark one ticket as a duplicate of another and merge",
)
async def merge_duplicate(
    payload: MergeDuplicateRequest,
    db: Session = Depends(get_db),
) -> dict:
    """
    Marks duplicate_id as a duplicate of primary_id.
    The duplicate ticket is auto-resolved; the primary continues its workflow.
    """
    try:
        return _mgr.merge_duplicate(request=payload, db=db)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Departments
# ---------------------------------------------------------------------------

@router.get(
    "/departments",
    response_model=list[DepartmentResponse],
    summary="List all municipal departments",
)
async def list_departments(db: Session = Depends(get_db)) -> list[DepartmentResponse]:
    """Used by the admin assignment dropdown to populate department options."""
    depts = db.query(Department).order_by(Department.name).all()
    return [DepartmentResponse.model_validate(d) for d in depts]
