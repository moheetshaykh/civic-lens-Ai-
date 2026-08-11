"""
models.py — SQLAlchemy ORM entity models for CivicLens AI.

Entities:
  - Citizen          : Portal user submitting complaints
  - Department       : Municipal department receiving assignments
  - AdminUser        : Backend admin/operator
  - Complaint        : Core civic issue ticket with full AI metadata
"""
from __future__ import annotations

import enum
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class CategoryEnum(str, enum.Enum):
    water_drainage = "Water/Drainage"
    waste_management = "Waste Management"
    roads_infrastructure = "Roads & Infrastructure"
    electricity = "Electricity"
    public_safety = "Public Safety"


class PriorityEnum(str, enum.Enum):
    low = "Low"
    medium = "Medium"
    high = "High"
    critical = "Critical"


class StatusEnum(str, enum.Enum):
    open = "Open"
    assigned = "Assigned"
    in_progress = "In_Progress"
    resolved = "Resolved"


# ---------------------------------------------------------------------------
# ORM Entities
# ---------------------------------------------------------------------------

class Citizen(Base):
    """Represents a citizen who submits complaints via the portal."""
    __tablename__ = "citizens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(255), unique=True, nullable=True, index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    hashed_password: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    complaints: Mapped[list["Complaint"]] = relationship(
        "Complaint", back_populates="citizen", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Citizen id={self.id} name={self.name!r}>"


class Department(Base):
    """Municipal department that handles specific complaint categories."""
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    contact_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    specialization: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True, comment="Maps to CategoryEnum value"
    )

    # Relationships
    complaints: Mapped[list["Complaint"]] = relationship(
        "Complaint", back_populates="department"
    )

    def __repr__(self) -> str:
        return f"<Department id={self.id} name={self.name!r}>"


class AdminUser(Base):
    """Backend administrative user/operator account."""
    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    role: Mapped[str] = mapped_column(
        String(40), nullable=False, default="operator",
        comment="operator | supervisor | admin"
    )
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return f"<AdminUser id={self.id} username={self.username!r}>"


class Complaint(Base):
    """
    Core ticket entity representing a civic complaint.

    Workflow states (enforced by ComplaintManager):
        Open → Assigned → In_Progress → Resolved

    AI fields are populated by the AI pipeline during submission.
    All status/category/priority stored as plain VARCHAR strings for
    maximum SQLite/PostgreSQL compatibility.
    """
    __tablename__ = "complaints"

    # ── Primary Key & Identity ───────────────────────────────────────────────
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    ticket_number: Mapped[str] = mapped_column(
        String(20), unique=True, nullable=False, index=True,
        comment="Human-readable ID, e.g. CIV-8001"
    )

    # ── Core Content ─────────────────────────────────────────────────────────
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    location_text: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    image_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # ── Classification — stored as plain strings ──────────────────────────────
    category: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    priority: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, index=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="Open", index=True
    )

    # ── AI Metadata ──────────────────────────────────────────────────────────
    ai_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_category_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ai_priority_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    vision_label: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    vision_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    admin_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True, comment="Public remark / update from admin operator for the citizen")

    # ── Duplicate Detection ──────────────────────────────────────────────────
    is_duplicate_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    duplicate_of_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("complaints.id"), nullable=True
    )
    duplicate_similarity_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # ── Resolution Tracking ──────────────────────────────────────────────────
    resolution_time_hours: Mapped[Optional[float]] = mapped_column(
        Float, nullable=True,
        comment="Hours from created_at to resolved_at; null until resolved"
    )

    # ── Timestamps ───────────────────────────────────────────────────────────
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now(), nullable=False
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # ── Foreign Keys ─────────────────────────────────────────────────────────
    citizen_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("citizens.id"), nullable=True
    )
    department_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("departments.id"), nullable=True
    )

    # ── Relationships ─────────────────────────────────────────────────────────
    citizen: Mapped[Optional["Citizen"]] = relationship("Citizen", back_populates="complaints")
    department: Mapped[Optional["Department"]] = relationship("Department", back_populates="complaints")
    duplicate_parent: Mapped[Optional["Complaint"]] = relationship(
        "Complaint", remote_side=[id], foreign_keys=[duplicate_of_id]
    )

    def __repr__(self) -> str:
        return f"<Complaint {self.ticket_number!r} status={self.status!r} priority={self.priority!r}>"
