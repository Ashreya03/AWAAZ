from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Role(str, enum.Enum):
    CITIZEN = "citizen"
    FIELD_OFFICER = "field_officer"
    SUPERVISOR = "supervisor"
    DISTRICT_ADMIN = "district_admin"


class ComplaintStatus(str, enum.Enum):
    SUBMITTED = "submitted"
    ROUTING_REVIEW = "routing_review"
    ASSIGNED = "assigned"
    ACKNOWLEDGED = "acknowledged"
    INSPECTION_PENDING = "inspection_pending"
    INSPECTED = "inspected"
    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    RESOURCE_WAIT = "resource_wait"
    DELAYED = "delayed"
    COMPLETION_REVIEW = "completion_review"
    AWAITING_CITIZEN = "awaiting_citizen"
    DISPUTED = "disputed"
    VERIFIED = "verified"
    CLOSED = "closed"


class BaseEntity(Base):
    __abstract__ = True
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Department(BaseEntity):
    __tablename__ = "departments"
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class User(BaseEntity):
    __tablename__ = "users"
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[Role] = mapped_column(Enum(Role, native_enum=False), nullable=False, index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    preferred_language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    department: Mapped[Department | None] = relationship()


class Jurisdiction(BaseEntity):
    __tablename__ = "jurisdictions"
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    state_name: Mapped[str] = mapped_column(String(120), nullable=False)
    district: Mapped[str] = mapped_column(String(120), nullable=False)
    authority: Mapped[str] = mapped_column(String(160), nullable=False)
    sample_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    __table_args__ = (UniqueConstraint("name", "district", "state_name"),)


class Office(BaseEntity):
    __tablename__ = "offices"
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    jurisdiction_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jurisdictions.id"))
    address: Mapped[str] = mapped_column(Text, default="", nullable=False)
    public_phone: Mapped[str | None] = mapped_column(String(40))
    source_url: Mapped[str | None] = mapped_column(String(500))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class OfficeAssignment(BaseEntity):
    __tablename__ = "office_assignments"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    office_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offices.id"), index=True)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    changed_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)


class IssueCategory(BaseEntity):
    __tablename__ = "issue_categories"
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("issue_categories.id"))
    labels: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class AuthorityRule(BaseEntity):
    __tablename__ = "authority_rules"
    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jurisdictions.id"), index=True)
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("issue_categories.id"), index=True)
    subcategory_slug: Mapped[str | None] = mapped_column(String(64), index=True)
    locality_match: Mapped[str] = mapped_column(String(160), nullable=False)
    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("departments.id"))
    asset_owner: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    authority: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class CommunityIssue(BaseEntity):
    __tablename__ = "community_issues"
    reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("issue_categories.id"))
    status: Mapped[str] = mapped_column(String(32), default="open", nullable=False)
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class Complaint(BaseEntity):
    __tablename__ = "complaints"
    reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    citizen_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    community_issue_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("community_issues.id"), index=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    original_description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    original_transcript: Mapped[str] = mapped_column(Text, default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("issue_categories.id"))
    category_slug: Mapped[str] = mapped_column(String(64), default="other", nullable=False)
    subcategory_slug: Mapped[str] = mapped_column(String(64), default="other", nullable=False)
    priority: Mapped[str] = mapped_column(String(16), default="normal", nullable=False)
    safety_flags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    affected_count: Mapped[int | None] = mapped_column(Integer)
    location_text: Mapped[str] = mapped_column(String(240), nullable=False)
    locality: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    village: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    ward: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    panchayat: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    municipality: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    district: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    state_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    postal_code: Mapped[str] = mapped_column(String(16), default="", nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    jurisdiction_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jurisdictions.id"))
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"), index=True)
    suggested_department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    routing_confidence: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    routing_state: Mapped[str] = mapped_column(String(24), default="human_review", nullable=False)
    status: Mapped[ComplaintStatus] = mapped_column(Enum(ComplaintStatus, native_enum=False), default=ComplaintStatus.SUBMITTED, index=True)
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    authority_decision: Mapped[str] = mapped_column(Text, default="", nullable=False)
    events: Mapped[list[ReportEvent]] = relationship(back_populates="complaint", order_by="ReportEvent.created_at")
    evidence: Mapped[list[Evidence]] = relationship(back_populates="complaint")
    __table_args__ = (
        CheckConstraint("latitude IS NULL OR latitude BETWEEN -90 AND 90"),
        CheckConstraint("longitude IS NULL OR longitude BETWEEN -180 AND 180"),
        Index("ix_complaint_scope_status", "department_id", "status"),
    )


class Evidence(BaseEntity):
    __tablename__ = "evidence"
    complaint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("complaints.id"), index=True)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    content_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(24), default="photo", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(24), default="unreviewed", nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    complaint: Mapped[Complaint] = relationship(back_populates="evidence")


class StoredImage(Base):
    """Image bytes for AWAAZ_UPLOAD_BACKEND=db (serverless has no disk)."""
    __tablename__ = "stored_images"
    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    content_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)


class WorkPlan(BaseEntity):
    __tablename__ = "work_plans"
    complaint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("complaints.id"), index=True)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    work_type: Mapped[str] = mapped_column(String(120), nullable=False)
    team: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    materials: Mapped[str] = mapped_column(Text, default="", nullable=False)
    equipment: Mapped[str] = mapped_column(Text, default="", nullable=False)
    contractor: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    approval_status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    dependencies: Mapped[str] = mapped_column(Text, default="", nullable=False)
    expected_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expected_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    approval_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WorkRecord(BaseEntity):
    __tablename__ = "work_records"
    complaint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("complaints.id"), index=True)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    summary: Mapped[str] = mapped_column(String(180), nullable=False)
    details: Mapped[str] = mapped_column(Text, default="", nullable=False)
    delay_reason: Mapped[str | None] = mapped_column(String(64))
    next_action: Mapped[str] = mapped_column(Text, default="", nullable=False)
    waiting_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Resolution(BaseEntity):
    __tablename__ = "resolutions"
    complaint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("complaints.id"), index=True)
    submitted_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    description: Mapped[str] = mapped_column(Text, nullable=False)
    remaining_issues: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="awaiting_citizen", nullable=False)
    citizen_decision: Mapped[str | None] = mapped_column(String(24))
    decision_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str] = mapped_column(Text, default="", nullable=False)


class Escalation(BaseEntity):
    __tablename__ = "escalations"
    complaint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("complaints.id"), index=True)
    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open", nullable=False)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    review_note: Mapped[str] = mapped_column(Text, default="", nullable=False)


class Scheme(BaseEntity):
    __tablename__ = "schemes"
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str] = mapped_column(String(500), nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    demo_record: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class NotificationPreference(BaseEntity):
    __tablename__ = "notification_preferences"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), unique=True)
    in_app_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    email_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sms_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    whatsapp_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    event_types: Mapped[list] = mapped_column(JSON, default=list, nullable=False)


class Notification(BaseEntity):
    __tablename__ = "notifications"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    complaint_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("complaints.id"))
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    content: Mapped[str] = mapped_column(String(240), nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    provider_status: Mapped[str] = mapped_column(String(24), default="in_app_only", nullable=False)


class ReportEvent(BaseEntity):
    __tablename__ = "report_events"
    complaint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("complaints.id"), index=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(32))
    to_status: Mapped[str | None] = mapped_column(String(32))
    message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    complaint: Mapped[Complaint] = relationship(back_populates="events")


class AuditEvent(BaseEntity):
    __tablename__ = "audit_events"
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    entity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(48), nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class RoutingHistory(BaseEntity):
    __tablename__ = "routing_history"
    complaint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("complaints.id"), index=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    from_department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    to_department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)


class ReferenceCounter(Base):
    __tablename__ = "reference_counters"
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_value: Mapped[int] = mapped_column(Integer, nullable=False)
