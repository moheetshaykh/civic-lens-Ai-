"""
complaint_manager.py — OOP Service Layer for Complaint Business Logic.

ComplaintManager handles:
  - Full complaint submission pipeline (AI → DB → Response)
  - State machine transitions: Open → Assigned → In_Progress → Resolved
  - Department routing and priority override
  - Duplicate ticket merging
  - Queue retrieval with filtering and sorting
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.database import DatabaseManager
from app.models import (
    CategoryEnum,
    Citizen,
    Complaint,
    Department,
    PriorityEnum,
    StatusEnum,
)
from app.schemas import (
    AdminAssignRequest,
    AIPreviewResponse,
    ComplaintCreate,
    ComplaintListItem,
    ComplaintResponse,
    ComplaintSubmitResponse,
    MergeDuplicateRequest,
)
from app.services.ai_engine import AIServiceRegistry, CATEGORY_ROUTING

logger = logging.getLogger(__name__)

# Valid state machine transitions
VALID_TRANSITIONS: dict[StatusEnum, set[StatusEnum]] = {
    StatusEnum.open: {StatusEnum.assigned},
    StatusEnum.assigned: {StatusEnum.in_progress, StatusEnum.open},
    StatusEnum.in_progress: {StatusEnum.resolved, StatusEnum.assigned},
    StatusEnum.resolved: set(),  # Terminal state
}


class ComplaintManager:
    """
    Central business-logic service for civic complaint management.

    Uses the Repository Pattern via SQLAlchemy ORM sessions and delegates
    AI processing to AIServiceRegistry.
    """

    def __init__(self) -> None:
        self._ai = AIServiceRegistry.get()
        self._db_mgr = DatabaseManager()

    # ── Ticket Number Generation ─────────────────────────────────────────

    @staticmethod
    def _generate_ticket_number(db: Session) -> str:
        """Generate next sequential CIV-XXXX ticket number."""
        # Use MAX id to avoid collisions when records already exist
        max_id = db.query(func.max(Complaint.id)).scalar() or 0
        return f"CIV-{8001 + max_id}"

    # ── Citizen Resolution ───────────────────────────────────────────────

    @staticmethod
    def _get_or_create_citizen(
        db: Session, name: str, email: Optional[str], phone: Optional[str]
    ) -> Citizen:
        """Return existing citizen by email, or create a new one."""
        if email:
            existing = db.query(Citizen).filter(Citizen.email == email).first()
            if existing:
                return existing

        citizen = Citizen(name=name, email=email, phone=phone)
        db.add(citizen)
        db.flush()  # Assign ID without committing
        return citizen

    # ── Department Routing ───────────────────────────────────────────────

    @staticmethod
    def _route_to_department(db: Session, category: str) -> Optional[Department]:
        """Look up the department responsible for the given category."""
        dept = (
            db.query(Department)
            .filter(Department.specialization == category)
            .first()
        )
        return dept

    # ── Duplicate Candidate Retrieval ────────────────────────────────────

    @staticmethod
    def _get_recent_candidates(db: Session, limit: int = 100) -> list[dict]:
        """
        Retrieve recent non-duplicate complaint descriptions for vector comparison.
        """
        rows = (
            db.query(Complaint.id, Complaint.ticket_number, Complaint.description)
            .filter(Complaint.is_duplicate_flag.is_(False))
            .order_by(Complaint.created_at.desc())
            .limit(limit)
            .all()
        )
        return [
            {"id": r.id, "ticket_number": r.ticket_number, "text": r.description}
            for r in rows
        ]

    # ── Full Submission Pipeline ─────────────────────────────────────────

    def submit_complaint(
        self,
        data: ComplaintCreate,
        db: Session,
        image_path: Optional[str] = None,
    ) -> ComplaintSubmitResponse:
        """
        End-to-end complaint submission:
        1. Resolve/create citizen
        2. Run AI pipeline (classification, summary, vision, duplicate check)
        3. Route to department
        4. Persist to database
        5. Return enriched response

        Args:
            data:       Validated ComplaintCreate payload.
            db:         Active SQLAlchemy session.
            image_path: Optional path to uploaded image file.

        Returns:
            ComplaintSubmitResponse with ticket number and AI preview data.
        """
        # 1. Citizen
        citizen = self._get_or_create_citizen(
            db, data.citizen_name, data.citizen_email, data.citizen_phone
        )

        # 2. AI Pipeline
        candidates = self._get_recent_candidates(db)
        ai_result = self._ai.run_full_pipeline(
            text=f"{data.title}. {data.description}",
            image_path=image_path,
            candidates=candidates,
        )

        # 3. Department Routing
        department = self._route_to_department(db, ai_result["category"])

        # 4. Ticket number
        ticket_number = self._generate_ticket_number(db)

        # 5. Map enums safely
        try:
            category_enum = CategoryEnum(ai_result["category"])
        except ValueError:
            category_enum = None

        try:
            priority_enum = PriorityEnum(ai_result["priority"])
        except ValueError:
            priority_enum = PriorityEnum.medium

        # 6. Build Complaint entity
        complaint = Complaint(
            ticket_number=ticket_number,
            title=data.title,
            description=data.description,
            location_text=data.location_text,
            latitude=data.latitude,
            longitude=data.longitude,
            image_path=image_path,
            category=category_enum.value if category_enum else None,
            priority=priority_enum.value,
            status=StatusEnum.open.value,
            citizen_id=citizen.id,
            department_id=department.id if department else None,
            ai_summary=ai_result["ai_summary"],
            ai_category_confidence=ai_result["category_confidence"],
            ai_priority_confidence=ai_result["priority_confidence"],
            vision_label=ai_result.get("vision_label"),
            vision_confidence=ai_result.get("vision_confidence"),
            is_duplicate_flag=ai_result.get("is_duplicate", False),
            duplicate_of_id=ai_result.get("duplicate_matched_id"),
            duplicate_similarity_score=ai_result.get("duplicate_similarity_score"),
        )

        # Auto-assign if department found
        if department:
            complaint.status = StatusEnum.assigned.value

        db.add(complaint)
        db.commit()
        db.refresh(complaint)

        # Build preview response
        ai_preview = AIPreviewResponse(
            predicted_category=ai_result["category"],
            category_confidence=ai_result["category_confidence"],
            predicted_priority=ai_result["priority"],
            priority_confidence=ai_result["priority_confidence"],
            routing_department=ai_result["routing_department"],
            ai_summary=ai_result["ai_summary"],
            vision_label=ai_result.get("vision_label"),
            vision_confidence=ai_result.get("vision_confidence"),
            is_potential_duplicate=ai_result.get("is_duplicate", False),
            duplicate_ticket_number=ai_result.get("duplicate_matched_ticket"),
            duplicate_similarity=ai_result.get("duplicate_similarity_score"),
        )

        return ComplaintSubmitResponse(
            ticket_number=ticket_number,
            id=complaint.id,
            ai_preview=ai_preview,
        )

    # ── Live AI Preview ──────────────────────────────────────────────────

    def get_ai_preview(
        self, text: str, db: Session, image_path: Optional[str] = None
    ) -> AIPreviewResponse:
        """
        Fast AI preview used by the live textarea debounce.
        Skips DB write — analysis only.
        """
        candidates = self._get_recent_candidates(db, limit=30)
        ai_result = self._ai.run_full_pipeline(
            text=text, image_path=image_path, candidates=candidates
        )
        return AIPreviewResponse(
            predicted_category=ai_result["category"],
            category_confidence=ai_result["category_confidence"],
            predicted_priority=ai_result["priority"],
            priority_confidence=ai_result["priority_confidence"],
            routing_department=ai_result["routing_department"],
            ai_summary=ai_result["ai_summary"],
            vision_label=ai_result.get("vision_label"),
            vision_confidence=ai_result.get("vision_confidence"),
            is_potential_duplicate=ai_result.get("is_duplicate", False),
            duplicate_ticket_number=ai_result.get("duplicate_matched_ticket"),
            duplicate_similarity=ai_result.get("duplicate_similarity_score"),
        )

    # ── State Machine Transitions ────────────────────────────────────────

    def transition_status(
        self, complaint_id: int, new_status: str, db: Session, admin_notes: Optional[str] = None
    ) -> Complaint:
        """
        Set complaint status to target state and optionally attach admin notes/remarks.
        """
        complaint = db.query(Complaint).filter(Complaint.id == complaint_id).first()
        if not complaint:
            raise ValueError(f"Complaint {complaint_id} not found")

        target = StatusEnum(new_status)
        complaint.status = target.value

        if admin_notes is not None:
            complaint.admin_notes = admin_notes.strip()

        if target == StatusEnum.resolved:
            now = datetime.now(timezone.utc)
            complaint.resolved_at = now
            created = complaint.created_at
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            complaint.resolution_time_hours = round(
                (now - created).total_seconds() / 3600, 2
            )

        db.commit()
        db.refresh(complaint)
        return complaint

    # ── Admin Assignment ─────────────────────────────────────────────────

    def assign_department(
        self, request: AdminAssignRequest, db: Session
    ) -> Complaint:
        """
        Assign a department and optionally override priority.
        Advances status: Open → Assigned.
        """
        complaint = db.query(Complaint).filter(Complaint.id == request.complaint_id).first()
        if not complaint:
            raise ValueError(f"Complaint {request.complaint_id} not found")

        dept = db.query(Department).filter(Department.id == request.department_id).first()
        if not dept:
            raise ValueError(f"Department {request.department_id} not found")

        complaint.department_id = dept.id

        if request.priority_override:
            complaint.priority = request.priority_override

        # Advance to Assigned if currently Open
        if complaint.status == StatusEnum.open.value:
            complaint.status = StatusEnum.assigned.value

        db.commit()
        db.refresh(complaint)
        return complaint

    # ── Duplicate Merging ────────────────────────────────────────────────

    def merge_duplicate(self, request: MergeDuplicateRequest, db: Session) -> dict:
        """
        Mark duplicate_id as a duplicate of primary_id.
        The duplicate complaint's status becomes 'Resolved' and is flagged.
        """
        primary = db.query(Complaint).filter(Complaint.id == request.primary_id).first()
        duplicate = db.query(Complaint).filter(Complaint.id == request.duplicate_id).first()

        if not primary:
            raise ValueError(f"Primary complaint {request.primary_id} not found")
        if not duplicate:
            raise ValueError(f"Duplicate complaint {request.duplicate_id} not found")
        if primary.id == duplicate.id:
            raise ValueError("Cannot merge a complaint with itself")

        duplicate.is_duplicate_flag = True
        duplicate.duplicate_of_id = primary.id
        duplicate.status = StatusEnum.resolved.value
        now = datetime.now(timezone.utc)
        duplicate.resolved_at = now
        created = duplicate.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        duplicate.resolution_time_hours = round(
            (now - created).total_seconds() / 3600, 2
        )

        db.commit()
        return {
            "primary_ticket": primary.ticket_number,
            "merged_ticket": duplicate.ticket_number,
            "message": f"{duplicate.ticket_number} merged into {primary.ticket_number}",
        }

    # ── Queue Retrieval ──────────────────────────────────────────────────

    def get_admin_queue(
        self,
        db: Session,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        category: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        """
        Return priority-sorted complaint queue for the admin panel.

        Sorting: Critical first, then High, Medium, Low; then by created_at desc.
        """
        priority_order = {
            PriorityEnum.critical.value: 0,
            PriorityEnum.high.value: 1,
            PriorityEnum.medium.value: 2,
            PriorityEnum.low.value: 3,
        }

        query = db.query(Complaint).options(
            joinedload(Complaint.citizen),
            joinedload(Complaint.department),
        )

        if status:
            query = query.filter(Complaint.status == status)
        if priority:
            query = query.filter(Complaint.priority == priority)
        if category:
            query = query.filter(Complaint.category == category)

        complaints = query.offset(offset).limit(limit).all()

        # Sort by priority in Python after DB fetch
        complaints.sort(
            key=lambda c: (
                priority_order.get(c.priority or "Low", 3),
                -(c.created_at.timestamp() if c.created_at else 0),
            )
        )

        return [self._serialize_list_item(c) for c in complaints]

    def get_citizen_complaints(
        self, citizen_id: int, db: Session
    ) -> list[dict]:
        """Return all complaints for a specific citizen (for tracking dashboard)."""
        complaints = (
            db.query(Complaint)
            .options(joinedload(Complaint.department))
            .filter(Complaint.citizen_id == citizen_id)
            .order_by(Complaint.created_at.desc())
            .all()
        )
        return [self._serialize_detail(c) for c in complaints]

    def get_complaint_by_ticket(self, ticket_number: str, db: Session) -> Optional[dict]:
        """Retrieve a single complaint by its CIV-XXXX ticket number."""
        c = (
            db.query(Complaint)
            .options(joinedload(Complaint.citizen), joinedload(Complaint.department))
            .filter(Complaint.ticket_number == ticket_number)
            .first()
        )
        return self._serialize_detail(c) if c else None

    # ── Serialization Helpers ────────────────────────────────────────────

    @staticmethod
    def _serialize_list_item(c: Complaint) -> dict:
        return {
            "id": c.id,
            "ticket_number": c.ticket_number,
            "title": c.title,
            "category": c.category,
            "priority": c.priority,
            "status": c.status,
            "location_text": c.location_text,
            "ai_summary": c.ai_summary,
            "is_duplicate_flag": c.is_duplicate_flag,
            "duplicate_of_id": c.duplicate_of_id,
            "duplicate_similarity_score": c.duplicate_similarity_score,
            "vision_label": c.vision_label,
            "vision_confidence": c.vision_confidence,
            "created_at": c.created_at.isoformat() if c.created_at else None,
            "updated_at": c.updated_at.isoformat() if c.updated_at else None,
            "citizen_name": c.citizen.name if c.citizen else None,
            "department_name": c.department.name if c.department else None,
            "admin_notes": c.admin_notes,
        }

    @staticmethod
    def _serialize_detail(c: Complaint) -> dict:
        return {
            "id": c.id,
            "ticket_number": c.ticket_number,
            "title": c.title,
            "description": c.description,
            "category": c.category,
            "priority": c.priority,
            "status": c.status,
            "location_text": c.location_text,
            "latitude": c.latitude,
            "longitude": c.longitude,
            "image_path": c.image_path,
            "ai_summary": c.ai_summary,
            "ai_category_confidence": c.ai_category_confidence,
            "ai_priority_confidence": c.ai_priority_confidence,
            "vision_label": c.vision_label,
            "vision_confidence": c.vision_confidence,
            "is_duplicate_flag": c.is_duplicate_flag,
            "duplicate_of_id": c.duplicate_of_id,
            "duplicate_similarity_score": c.duplicate_similarity_score,
            "resolution_time_hours": c.resolution_time_hours,
            "created_at": c.created_at.isoformat() if c.created_at else None,
            "updated_at": c.updated_at.isoformat() if c.updated_at else None,
            "resolved_at": c.resolved_at.isoformat() if c.resolved_at else None,
            "citizen_id": c.citizen_id,
            "department_id": c.department_id,
            "citizen": {
                "id": c.citizen.id,
                "name": c.citizen.name,
                "email": c.citizen.email,
            } if c.citizen else None,
            "department_name": c.department.name if c.department else None,
            "admin_notes": c.admin_notes,
        }
