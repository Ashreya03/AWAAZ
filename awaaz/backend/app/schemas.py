from datetime import datetime
from uuid import UUID

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator

from app.models.entities import ComplaintStatus, Role


class RegisterIn(BaseModel):
    # One identifier field: a username or an email address, both case-insensitive.
    username: str = Field(
        min_length=3,
        max_length=64,
        pattern=r"^(?:[a-zA-Z0-9._-]{3,64}|[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,64})$",
    )
    name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=12, max_length=256)
    preferred_language: str = Field(default="en", pattern=r"^(en|hi|te)$")


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    id: UUID
    username: str
    display_name: str
    role: Role
    department_id: UUID | None
    preferred_language: str
    model_config = ConfigDict(from_attributes=True)


class AuthOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class ComplaintCreate(BaseModel):
    idempotency_key: str = Field(min_length=32, max_length=64, pattern=r"^[a-f0-9-]+$")
    title: str = Field(min_length=8, max_length=180)
    description: str = Field(default="", max_length=10000)
    transcript: str = Field(default="", max_length=10000)
    language: str = Field(default="en", pattern=r"^(en|hi|te)$")
    category_slug: str = Field(min_length=2, max_length=64)
    subcategory_slug: str = Field(default="other", max_length=64)
    priority: str = Field(default="normal", pattern=r"^(low|normal|high)$")
    safety_flags: list[str] = Field(default_factory=list, max_length=12)
    affected_count: int | None = Field(default=None, ge=1, le=1000000)
    location_text: str = Field(min_length=3, max_length=240)
    jurisdiction_id: UUID | None = None
    locality: str = Field(default="", max_length=120)
    village: str = Field(default="", max_length=120)
    ward: str = Field(default="", max_length=120)
    panchayat: str = Field(default="", max_length=120)
    municipality: str = Field(default="", max_length=120)
    district: str = Field(default="", max_length=120)
    state_name: str = Field(default="", max_length=120)
    postal_code: str = Field(default="", max_length=16)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("longitude")
    @classmethod
    def require_coordinate_pair(cls, value, info):
        latitude = info.data.get("latitude")
        if (latitude is None) != (value is None):
            raise ValueError("Provide both coordinates or neither.")
        return value


class ComplaintOut(BaseModel):
    id: UUID
    reference: str
    citizen_id: UUID
    title: str
    original_description: str
    original_transcript: str
    description: str
    language: str
    category_slug: str
    subcategory_slug: str
    priority: str
    safety_flags: list[str]
    affected_count: int | None
    location_text: str
    locality: str
    village: str
    ward: str
    panchayat: str
    municipality: str
    district: str
    state_name: str
    postal_code: str
    latitude: float | None
    longitude: float | None
    routing_state: str
    routing_confidence: float
    status: ComplaintStatus
    assigned_to: UUID | None
    department_id: UUID | None
    suggested_department_id: UUID | None
    authority_decision: str
    due_at: datetime | None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class StatusUpdate(BaseModel):
    status: ComplaintStatus
    message: str = Field(default="", max_length=2000)


class AssignmentIn(BaseModel):
    officer_id: UUID
    reason: str = Field(min_length=8, max_length=1000)


class EventOut(BaseModel):
    id: UUID
    actor_id: UUID | None
    actor_role: str
    event_type: str
    from_status: str | None
    to_status: str | None
    message: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ComplaintDetail(BaseModel):
    complaint: ComplaintOut
    events: list[EventOut]
    evidence: list[dict]


class WorkRecordIn(BaseModel):
    kind: str = Field(pattern=r"^(inspection|progress|delay|resource_request|bottleneck)$")
    summary: str = Field(min_length=3, max_length=180)
    details: str = Field(default="", max_length=5000)
    delay_reason: str | None = Field(default=None, max_length=64)
    next_action: str = Field(default="", max_length=2000)
    waiting_since: datetime | None = None


class CompletionIn(BaseModel):
    description: str = Field(min_length=8, max_length=5000)
    remaining_issues: str = Field(default="", max_length=3000)


class ResolutionDecisionIn(BaseModel):
    confirmed: bool
    note: str = Field(default="", max_length=3000)


class RoutingDecisionIn(BaseModel):
    department_id: UUID
    reason: str = Field(min_length=8, max_length=1000)


class WorkPlanIn(BaseModel):
    work_type: str = Field(min_length=3, max_length=120)
    team: str = Field(default="", max_length=160)
    materials: str = Field(default="", max_length=2000)
    equipment: str = Field(default="", max_length=2000)
    contractor: str = Field(default="", max_length=160)
    dependencies: str = Field(default="", max_length=2000)
    expected_start: datetime | None = None
    expected_end: datetime | None = None


class WorkPlanDecisionIn(BaseModel):
    decision: str = Field(pattern=r"^(approved|forwarded|rejected)$")
    reason: str = Field(min_length=5, max_length=1000)


class LanguageUpdate(BaseModel):
    preferred_language: str = Field(pattern=r"^(en|hi|te)$")


class EscalationIn(BaseModel):
    reason: str = Field(min_length=8, max_length=2000)


class EscalationReviewIn(BaseModel):
    status: str = Field(pattern=r"^(reviewed|declined)$")
    note: str = Field(min_length=5, max_length=2000)


class CategoryCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9_.-]*$")
    labels: dict[str, str] = Field(min_length=1)
    parent_id: UUID | None = None


class AuthorityRuleCreate(BaseModel):
    jurisdiction_id: UUID
    category_id: UUID
    subcategory_slug: str | None = Field(default=None, max_length=64)
    locality_match: str = Field(min_length=2, max_length=160)
    department_id: UUID
    asset_owner: str = Field(min_length=2, max_length=160)
    authority: str = Field(min_length=2, max_length=160)
    confidence: float = Field(ge=0, le=1)


class JurisdictionCreate(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    state_name: str = Field(min_length=2, max_length=120)
    district: str = Field(min_length=2, max_length=120)
    authority: str = Field(min_length=2, max_length=160)


class DepartmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class OfficeCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    department_id: UUID | None = None
    jurisdiction_id: UUID | None = None
    address: str = Field(default="", max_length=2000)
    public_phone: str | None = Field(default=None, max_length=40)
    source_url: AnyHttpUrl | None = None
