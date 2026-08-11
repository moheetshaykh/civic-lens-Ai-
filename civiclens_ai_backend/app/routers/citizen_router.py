"""
citizen_router.py — Endpoints for citizen-facing complaint submission and tracking.

Routes:
  POST  /api/complaints/submit           Submit new complaint (full AI pipeline)
  POST  /api/ai/preview                  Live AI pre-analysis (debounced textarea)
  GET   /api/complaints/{ticket}         Track complaint by ticket number
  GET   /api/complaints/citizen/{id}     All complaints by citizen ID
  POST  /api/complaints/{id}/upload-image  Upload photo evidence
"""
from __future__ import annotations

import os
import shutil
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import (
    AIPreviewRequest,
    AIPreviewResponse,
    ComplaintCreate,
    ComplaintSubmitResponse,
    OKResponse,
)
from app.services.complaint_manager import ComplaintManager

router = APIRouter(prefix="/api", tags=["Citizen"])
_mgr = ComplaintManager()

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".mp4", ".webp"}
MAX_FILE_SIZE_MB = 20


# ---------------------------------------------------------------------------
# Live AI Preview
# ---------------------------------------------------------------------------

@router.post(
    "/ai/preview",
    response_model=AIPreviewResponse,
    summary="Real-time AI pre-analysis of complaint text",
)
async def ai_preview(
    payload: AIPreviewRequest,
    db: Session = Depends(get_db),
) -> AIPreviewResponse:
    """
    Returns live AI predictions for category, priority, routing, and summary
    as the citizen types in the complaint portal. Consumed by the debounced
    textarea event listener in the frontend.
    """
    return _mgr.get_ai_preview(text=payload.text, db=db, image_path=payload.image_path)


# ---------------------------------------------------------------------------
# Complaint Submission
# ---------------------------------------------------------------------------

@router.post(
    "/complaints/submit",
    response_model=ComplaintSubmitResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a new civic complaint",
)
async def submit_complaint(
    payload: ComplaintCreate,
    db: Session = Depends(get_db),
) -> ComplaintSubmitResponse:
    """
    Full complaint submission endpoint:
    1. Parses and validates citizen + complaint data (Pydantic v2)
    2. Runs full AI pipeline: classification → summary → vision → dedup
    3. Routes to appropriate department
    4. Persists complaint to the database
    5. Returns ticket number and AI analysis preview
    """
    try:
        return _mgr.submit_complaint(data=payload, db=db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Submission failed: {str(exc)}",
        ) from exc


# ---------------------------------------------------------------------------
# Image Upload
# ---------------------------------------------------------------------------

@router.post(
    "/complaints/{complaint_id}/upload-image",
    response_model=dict,
    summary="Upload photo or video evidence for an existing complaint",
)
async def upload_image(
    complaint_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict:
    """
    Accepts an image/video file, validates it, saves to disk, and updates
    the complaint record. Returns the saved file path and AI vision result.
    """
    from app.models import Complaint
    from app.services.ai_engine import AIServiceRegistry

    complaint = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not complaint:
        raise HTTPException(status_code=404, detail=f"Complaint {complaint_id} not found")

    ext = os.path.splitext(file.filename or "")[-1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail=f"File type {ext!r} not allowed. Use: {ALLOWED_EXTENSIONS}",
        )

    # Save file
    save_path = os.path.join(UPLOAD_DIR, f"{complaint_id}{ext}")
    try:
        with open(save_path, "wb") as f:
            shutil.copyfileobj(file.file, f)
    finally:
        file.file.close()

    # Run vision analysis on uploaded image
    ai_registry = AIServiceRegistry.get()
    vision_result = ai_registry.vision_analyzer.analyze(
        text=complaint.description or "",
        image_path=save_path,
    )

    # Update complaint record
    complaint.image_path = save_path
    complaint.vision_label = vision_result.get("vision_label")
    complaint.vision_confidence = vision_result.get("vision_confidence")
    db.commit()

    return {
        "ok": True,
        "message": "Image uploaded and analysed",
        "path": save_path,
        "vision_label": vision_result.get("vision_label"),
        "vision_confidence": vision_result.get("vision_confidence"),
    }


# ---------------------------------------------------------------------------
# Complaint Tracking
# ---------------------------------------------------------------------------

@router.get(
    "/complaints/citizen/{citizen_id}",
    response_model=list[dict],
    summary="Retrieve all complaints for a specific citizen",
)
async def get_citizen_complaints(
    citizen_id: int,
    db: Session = Depends(get_db),
) -> list[dict]:
    """
    Returns all complaints submitted by a citizen — used in the Tracking Dashboard.
    Results are ordered by creation date (newest first).
    """
    return _mgr.get_citizen_complaints(citizen_id=citizen_id, db=db)


@router.get(
    "/complaints/track/{ticket_number}",
    response_model=dict,
    summary="Track a specific complaint by CIV ticket number",
)
async def get_complaint_by_ticket(
    ticket_number: str,
    db: Session = Depends(get_db),
) -> dict:
    """
    Retrieves full complaint detail for a given CIV-XXXX ticket number.
    Used by citizens to track the status and progress of their report.
    """
    result = _mgr.get_complaint_by_ticket(ticket_number=ticket_number, db=db)
    if not result:
        raise HTTPException(
            status_code=404,
            detail=f"Ticket {ticket_number!r} not found",
        )
    return result
