from __future__ import annotations

import csv
import io
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.database import get_db
from app.core.notifications import create_in_app_notification
from app.core.security import (
    create_access_token,
    current_user,
    hash_password,
    require_roles,
    verify_password,
)
from app.core.uploads import store_image
from app.models import (
    AuditEvent,
    Complaint,
    Department,
    Evidence,
    IssueCategory,
    Notification,
    ReportEvent,
    Role,
    User,
)
from app.models.entities import (
    AuthorityRule,
    ComplaintStatus,
    Escalation,
    Jurisdiction,
    Resolution,
    ReferenceCounter,
    WorkPlan,
    WorkRecord,
    RoutingHistory,
    utcnow,
)
from app.schemas import (
    AssignmentIn,
    AuthorityRuleCreate,
    AuthOut,
    CategoryCreate,
    DepartmentCreate,
    ComplaintCreate,
    ComplaintDetail,
    ComplaintOut,
    EventOut,
    LoginIn,
    JurisdictionCreate,
    OfficeCreate,
    CompletionIn,
    EscalationIn,
    EscalationReviewIn,
    LanguageUpdate,
    ResolutionDecisionIn,
    RoutingDecisionIn,
    RegisterIn,
    StatusUpdate,
    UserOut,
    WorkPlanIn,
    WorkPlanDecisionIn,
    WorkRecordIn,
)


router = APIRouter()
login_buckets: dict[str, tuple[float, int]] = {}

ALLOWED_TRANSITIONS = {
    ComplaintStatus.SUBMITTED: {ComplaintStatus.ASSIGNED, ComplaintStatus.ROUTING_REVIEW},
    ComplaintStatus.ROUTING_REVIEW: {ComplaintStatus.SUBMITTED, ComplaintStatus.ASSIGNED},
    ComplaintStatus.ASSIGNED: {ComplaintStatus.ACKNOWLEDGED},
    ComplaintStatus.ACKNOWLEDGED: {ComplaintStatus.INSPECTION_PENDING, ComplaintStatus.IN_PROGRESS},
    ComplaintStatus.INSPECTION_PENDING: {ComplaintStatus.INSPECTED, ComplaintStatus.DELAYED},
    ComplaintStatus.INSPECTED: {ComplaintStatus.PLANNED, ComplaintStatus.RESOURCE_WAIT, ComplaintStatus.IN_PROGRESS},
    ComplaintStatus.PLANNED: {ComplaintStatus.RESOURCE_WAIT, ComplaintStatus.IN_PROGRESS, ComplaintStatus.DELAYED},
    ComplaintStatus.IN_PROGRESS: {ComplaintStatus.RESOURCE_WAIT, ComplaintStatus.DELAYED},
    ComplaintStatus.RESOURCE_WAIT: {ComplaintStatus.PLANNED, ComplaintStatus.IN_PROGRESS, ComplaintStatus.DELAYED},
    ComplaintStatus.DELAYED: {ComplaintStatus.PLANNED, ComplaintStatus.IN_PROGRESS, ComplaintStatus.RESOURCE_WAIT},
    ComplaintStatus.COMPLETION_REVIEW: set(),
    ComplaintStatus.AWAITING_CITIZEN: {ComplaintStatus.VERIFIED, ComplaintStatus.DISPUTED},
    ComplaintStatus.DISPUTED: {ComplaintStatus.ASSIGNED, ComplaintStatus.IN_PROGRESS},
    ComplaintStatus.VERIFIED: {ComplaintStatus.CLOSED},
    ComplaintStatus.CLOSED: set(),
}


def _session_data(user: User, token: str) -> AuthOut:
    return AuthOut(
        access_token=token,
        expires_in=settings.token_expiry_minutes * 60,
        user=UserOut.model_validate(user),
    )


def _append_event(
    db: Session,
    complaint: Complaint,
    actor: User,
    event_type: str,
    message: str,
    from_status: ComplaintStatus | None = None,
    to_status: ComplaintStatus | None = None,
) -> None:
    db.add(
        ReportEvent(
            complaint_id=complaint.id,
            actor_id=actor.id,
            actor_role=actor.role.value,
            event_type=event_type,
            from_status=from_status.value if from_status else None,
            to_status=to_status.value if to_status else None,
            message=message,
        )
    )
    db.add(
        AuditEvent(
            actor_id=actor.id,
            entity_type="complaint",
            entity_id=complaint.id,
            action=event_type,
            reason=message[:2000],
        )
    )


def _authorized_complaint(db: Session, user: User, complaint_id: UUID) -> Complaint:
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(404, "Complaint not found.")
    if user.role == Role.CITIZEN and complaint.citizen_id != user.id:
        raise HTTPException(404, "Complaint not found.")
    if user.role == Role.FIELD_OFFICER and complaint.assigned_to != user.id:
        raise HTTPException(404, "Complaint not found.")
    if user.role == Role.SUPERVISOR:
        if not user.department_id or complaint.department_id != user.department_id:
            raise HTTPException(404, "Complaint not found.")
    return complaint


def _next_reference(db: Session) -> str:
    year = datetime.now(timezone.utc).year
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    statement = insert(ReferenceCounter).values(year=year, last_value=1)
    statement = statement.on_conflict_do_update(
        index_elements=[ReferenceCounter.year],
        set_={"last_value": ReferenceCounter.last_value + 1},
    ).returning(ReferenceCounter.last_value)
    value = db.execute(statement).scalar_one()
    return f"AWZ-{year}-{value:06d}"


def _is_past(value: datetime) -> bool:
    current = utcnow()
    if value.tzinfo is None:
        return value < current.replace(tzinfo=None)
    return value < current


def _route_suggestion(
    db: Session,
    category_id: UUID,
    subcategory_slug: str,
    jurisdiction_id: UUID | None,
    district: str,
    state_name: str,
    ward: str,
    location_text: str,
) -> tuple[AuthorityRule | None, Jurisdiction | None]:
    if jurisdiction_id:
        jurisdiction = db.get(Jurisdiction, jurisdiction_id)
        if (
            not jurisdiction
            or not jurisdiction.active
            or jurisdiction.district.strip().lower() != district.strip().lower()
            or (state_name.strip() and jurisdiction.state_name.strip().lower() != state_name.strip().lower())
        ):
            return None, None
    else:
        if not district.strip():
            return None, None
        jurisdiction_query = select(Jurisdiction).where(Jurisdiction.active.is_(True))
        if district.strip():
            jurisdiction_query = jurisdiction_query.where(
                func.lower(Jurisdiction.district) == district.strip().lower()
            )
        if state_name.strip():
            jurisdiction_query = jurisdiction_query.where(
                func.lower(Jurisdiction.state_name) == state_name.strip().lower()
            )
        matches = db.execute(jurisdiction_query).scalars().all()
        jurisdiction = matches[0] if len(matches) == 1 else None
    if not jurisdiction:
        return None, None
    location_terms = {part.strip().lower() for part in (ward, location_text) if part.strip()}
    rules = db.execute(
        select(AuthorityRule).where(
            AuthorityRule.jurisdiction_id == jurisdiction.id,
            AuthorityRule.category_id == category_id,
            AuthorityRule.active.is_(True),
        )
    ).scalars().all()
    rules.sort(key=lambda item: item.subcategory_slug != subcategory_slug)
    for rule in rules:
        if rule.subcategory_slug and rule.subcategory_slug != subcategory_slug:
            continue
        pattern = rf"(?<![a-z0-9]){re.escape(rule.locality_match.strip().lower())}(?![a-z0-9])"
        if any(re.search(pattern, term) for term in location_terms):
            return rule, jurisdiction
    return None, jurisdiction


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {"status": "ok", "database": "connected"}


@router.get("/categories")
def categories(db: Session = Depends(get_db)):
    rows = db.execute(
        select(IssueCategory).where(IssueCategory.active.is_(True)).order_by(IssueCategory.slug)
    ).scalars().all()
    return [{"id": row.id, "slug": row.slug, "labels": row.labels, "parent_id": row.parent_id} for row in rows]


@router.post("/categories", status_code=201)
def create_category(
    payload: CategoryCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.DISTRICT_ADMIN.value)),
):
    labels = {key: value.strip() for key, value in payload.labels.items() if key in {"en", "hi", "te"} and value.strip()}
    if "en" not in labels:
        raise HTTPException(400, "An English category label is required.")
    if db.execute(select(IssueCategory.id).where(IssueCategory.slug == payload.slug)).first():
        raise HTTPException(409, "That category slug already exists.")
    if payload.parent_id and not db.get(IssueCategory, payload.parent_id):
        raise HTTPException(400, "Choose an existing parent category.")
    category = IssueCategory(slug=payload.slug, labels=labels, parent_id=payload.parent_id)
    db.add(category)
    db.flush()
    db.add(AuditEvent(
        actor_id=user.id,
        entity_type="issue_category",
        entity_id=category.id,
        action="created",
        reason=f"Created category {category.slug}",
    ))
    db.commit()
    db.refresh(category)
    return {"id": category.id, "slug": category.slug, "labels": category.labels, "parent_id": category.parent_id}


@router.post("/authority-rules", status_code=201)
def create_authority_rule(
    payload: AuthorityRuleCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.DISTRICT_ADMIN.value)),
):
    jurisdiction = db.get(Jurisdiction, payload.jurisdiction_id)
    category = db.get(IssueCategory, payload.category_id)
    department = db.get(Department, payload.department_id)
    if not jurisdiction or not jurisdiction.active or not category or not category.active or not department or not department.active:
        raise HTTPException(400, "Choose an active jurisdiction, category, and department.")
    if payload.subcategory_slug:
        subcategory = db.execute(
            select(IssueCategory.id).where(
                IssueCategory.slug == payload.subcategory_slug,
                IssueCategory.parent_id == category.id,
                IssueCategory.active.is_(True),
            )
        ).first()
        if not subcategory:
            raise HTTPException(400, "The subcategory must belong to the selected category.")
    existing = db.execute(
        select(AuthorityRule.id).where(
            AuthorityRule.jurisdiction_id == jurisdiction.id,
            AuthorityRule.category_id == category.id,
            AuthorityRule.subcategory_slug == payload.subcategory_slug,
            AuthorityRule.locality_match == payload.locality_match.strip(),
            AuthorityRule.active.is_(True),
        )
    ).first()
    if existing:
        raise HTTPException(409, "An active rule already exists for that category and locality.")
    rule = AuthorityRule(**payload.model_dump() | {"locality_match": payload.locality_match.strip()})
    db.add(rule)
    db.flush()
    db.add(AuditEvent(
        actor_id=user.id,
        entity_type="authority_rule",
        entity_id=rule.id,
        action="created",
        reason=f"Configured routing for {category.slug} in {jurisdiction.name}: {payload.locality_match.strip()}",
    ))
    db.commit()
    db.refresh(rule)
    return {"id": rule.id, "jurisdiction_id": rule.jurisdiction_id, "category_id": rule.category_id, "subcategory_slug": rule.subcategory_slug, "locality_match": rule.locality_match, "department_id": rule.department_id, "asset_owner": rule.asset_owner, "authority": rule.authority, "confidence": rule.confidence}


@router.get("/jurisdictions")
def list_jurisdictions(
    db: Session = Depends(get_db),
    _user: User = Depends(current_user),
):
    rows = db.execute(select(Jurisdiction).where(Jurisdiction.active.is_(True)).order_by(Jurisdiction.state_name, Jurisdiction.district)).scalars().all()
    return [{"id": row.id, "name": row.name, "state_name": row.state_name, "district": row.district, "authority": row.authority, "sample_data": row.sample_data} for row in rows]


@router.post("/jurisdictions", status_code=201)
def create_jurisdiction(
    payload: JurisdictionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.DISTRICT_ADMIN.value)),
):
    existing = db.execute(
        select(Jurisdiction.id).where(
            func.lower(Jurisdiction.name) == payload.name.strip().lower(),
            func.lower(Jurisdiction.district) == payload.district.strip().lower(),
            func.lower(Jurisdiction.state_name) == payload.state_name.strip().lower(),
        )
    ).first()
    if existing:
        raise HTTPException(409, "That jurisdiction already exists.")
    jurisdiction = Jurisdiction(
        name=payload.name.strip(),
        state_name=payload.state_name.strip(),
        district=payload.district.strip(),
        authority=payload.authority.strip(),
        sample_data=False,
    )
    db.add(jurisdiction)
    db.flush()
    db.add(AuditEvent(actor_id=user.id, entity_type="jurisdiction", entity_id=jurisdiction.id, action="created", reason=f"Created jurisdiction {jurisdiction.name}"))
    db.commit()
    db.refresh(jurisdiction)
    return {"id": jurisdiction.id, "name": jurisdiction.name, "state_name": jurisdiction.state_name, "district": jurisdiction.district, "authority": jurisdiction.authority}


@router.post("/departments", status_code=201)
def create_department(
    payload: DepartmentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.DISTRICT_ADMIN.value)),
):
    name = payload.name.strip()
    if db.execute(select(Department.id).where(func.lower(Department.name) == name.lower())).first():
        raise HTTPException(409, "That department already exists.")
    department = Department(name=name)
    db.add(department)
    db.flush()
    db.add(AuditEvent(actor_id=user.id, entity_type="department", entity_id=department.id, action="created", reason=f"Created department {department.name}"))
    db.commit()
    db.refresh(department)
    return {"id": department.id, "name": department.name, "active": department.active}


@router.get("/offices")
def list_offices(
    db: Session = Depends(get_db),
    _user: User = Depends(current_user),
):
    from app.models.entities import Office

    return [
        {
            "id": item.id,
            "name": item.name,
            "department_id": item.department_id,
            "jurisdiction_id": item.jurisdiction_id,
            "address": item.address,
            "public_phone": item.public_phone,
            "source_url": item.source_url,
            "verified_at": item.verified_at,
        }
        for item in db.execute(select(Office).where(Office.active.is_(True)).order_by(Office.name)).scalars().all()
    ]


@router.post("/offices", status_code=201)
def create_office(
    payload: OfficeCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.DISTRICT_ADMIN.value)),
):
    from app.models.entities import Office

    if payload.department_id and not db.get(Department, payload.department_id):
        raise HTTPException(400, "Choose an existing department.")
    if payload.jurisdiction_id and not db.get(Jurisdiction, payload.jurisdiction_id):
        raise HTTPException(400, "Choose an existing jurisdiction.")
    office = Office(
        name=payload.name.strip(),
        department_id=payload.department_id,
        jurisdiction_id=payload.jurisdiction_id,
        address=payload.address.strip(),
        public_phone=payload.public_phone.strip() if payload.public_phone else None,
        source_url=str(payload.source_url) if payload.source_url else None,
        verified_at=None,
        active=True,
    )
    db.add(office)
    db.flush()
    db.add(AuditEvent(actor_id=user.id, entity_type="office", entity_id=office.id, action="created", reason=f"Added local office directory record {office.name}; source has not been independently verified."))
    db.commit()
    return {"id": office.id, "name": office.name, "source_url": office.source_url, "verified_at": office.verified_at}


@router.post("/auth/register", response_model=AuthOut, status_code=201)
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    if db.execute(select(User.id).where(User.username == payload.username.lower())).first():
        raise HTTPException(409, "That username is already in use.")
    user = User(
        username=payload.username.lower(),
        display_name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        role=Role.CITIZEN,
        preferred_language=payload.preferred_language,
    )
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "That username is already in use.") from exc
    return _session_data(user, create_access_token(user.id))


@router.post("/auth/login", response_model=AuthOut)
def login(payload: LoginIn, request: Request, db: Session = Depends(get_db)):
    remote = request.client.host if request.client else "unknown"
    key = f"{remote}:{payload.username.lower()}"
    now = time.time()
    started, failures = login_buckets.get(key, (now, 0))
    if now - started > 900:
        started, failures = now, 0
    if failures >= 5:
        raise HTTPException(429, "Too many attempts. Please wait 15 minutes and try again.")
    user = db.execute(select(User).where(User.username == payload.username.lower())).scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        login_buckets[key] = (started, failures + 1)
        raise HTTPException(401, "Username or password is incorrect.")
    login_buckets.pop(key, None)
    return _session_data(user, create_access_token(user.id))


@router.post("/auth/logout", status_code=204)
def logout(_user: User = Depends(current_user)):
    # Bearer tokens are stateless; the client discards its saved session.
    return Response(status_code=204)


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return UserOut.model_validate(user)


@router.patch("/auth/language", response_model=UserOut)
def update_language(
    payload: LanguageUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    user.preferred_language = payload.preferred_language
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@router.get("/departments")
def list_departments(
    db: Session = Depends(get_db),
    _user: User = Depends(current_user),
):
    return db.execute(
        select(Department).where(Department.active.is_(True)).order_by(Department.name)
    ).scalars().all()


@router.get("/staff/officers")
def list_officers(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.SUPERVISOR.value, Role.DISTRICT_ADMIN.value)),
):
    query = select(User).where(User.role == Role.FIELD_OFFICER, User.is_active.is_(True))
    if user.role == Role.SUPERVISOR:
        query = query.where(User.department_id == user.department_id)
    return [
        {"id": staff.id, "display_name": staff.display_name, "department_id": staff.department_id}
        for staff in db.execute(query.order_by(User.display_name)).scalars().all()
    ]


@router.get("/admin/summary")
def admin_summary(
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles(Role.DISTRICT_ADMIN.value)),
):
    complaints = db.execute(select(Complaint)).scalars().all()
    open_cases = [item for item in complaints if item.status != ComplaintStatus.CLOSED]
    overdue = [
        item for item in open_cases
        if item.due_at and _is_past(item.due_at)
    ]
    closed = [item for item in complaints if item.status in {ComplaintStatus.VERIFIED, ComplaintStatus.CLOSED}]
    durations = [
        (item.updated_at - item.created_at).total_seconds() / 3600
        for item in closed
    ]
    by_department: dict[str, int] = {}
    by_issue_cluster: dict[str, int] = {}
    by_department_resolution_hours: dict[str, list[float]] = {}
    for item in open_cases:
        department = db.get(Department, item.department_id) if item.department_id else None
        name = department.name if department else "Routing review"
        by_department[name] = by_department.get(name, 0) + 1
        cluster = f"{item.district or 'Unknown district'} · {item.ward or item.locality or 'Locality unknown'} · {item.category_slug}"
        by_issue_cluster[cluster] = by_issue_cluster.get(cluster, 0) + 1
    for item in closed:
        department = db.get(Department, item.department_id) if item.department_id else None
        name = department.name if department else "Routing review"
        by_department_resolution_hours.setdefault(name, []).append(
            (item.updated_at - item.created_at).total_seconds() / 3600
        )
    return {
        "total": len(complaints),
        "open": len(open_cases),
        "overdue": len(overdue),
        "average_resolution_hours": round(sum(durations) / len(durations), 1) if durations else None,
        "by_department": by_department,
        "issue_clusters": dict(sorted(by_issue_cluster.items(), key=lambda pair: pair[1], reverse=True)[:12]),
        "resolution_hours_by_department": {
            name: round(sum(values) / len(values), 1)
            for name, values in by_department_resolution_hours.items()
            if values
        },
        "overdue_references": [item.reference for item in overdue[:50]],
        "generated_at": utcnow(),
        "simulated_records_included": any(item.reference.startswith("AWZ-2026-SIM-") for item in complaints),
    }


@router.get("/complaints", response_model=list[ComplaintOut])
def list_complaints(
    status_filter: ComplaintStatus | None = Query(default=None, alias="status"),
    priority: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    query = select(Complaint).order_by(Complaint.updated_at.desc()).limit(200)
    if user.role == Role.CITIZEN:
        query = query.where(Complaint.citizen_id == user.id)
    elif user.role == Role.FIELD_OFFICER:
        query = query.where(Complaint.assigned_to == user.id)
    elif user.role == Role.SUPERVISOR:
        if not user.department_id:
            return []
        query = query.where(Complaint.department_id == user.department_id)
    if status_filter:
        query = query.where(Complaint.status == status_filter)
    if priority:
        query = query.where(Complaint.priority == priority)
    return db.execute(query).scalars().all()


@router.post("/complaints", response_model=ComplaintOut, status_code=201)
def create_complaint(
    payload: ComplaintCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.CITIZEN.value)),
):
    prior = db.execute(
        select(Complaint).where(Complaint.idempotency_key == payload.idempotency_key)
    ).scalar_one_or_none()
    if prior:
        if prior.citizen_id != user.id:
            raise HTTPException(409, "Submission key already used.")
        return prior
    category = db.execute(
        select(IssueCategory).where(
            IssueCategory.slug == payload.category_slug,
            IssueCategory.active.is_(True),
        )
    ).scalar_one_or_none()
    if not category:
        raise HTTPException(400, "Choose an active issue category.")
    subcategory_slug = payload.subcategory_slug.strip()
    if subcategory_slug in {"", "other"} or subcategory_slug.endswith(".other"):
        subcategory_slug = f"{category.slug}.other"
    else:
        subcategory = db.execute(
            select(IssueCategory.id).where(
                IssueCategory.slug == subcategory_slug,
                IssueCategory.parent_id == category.id,
                IssueCategory.active.is_(True),
            )
        ).first()
        if not subcategory:
            raise HTTPException(400, "Choose a subcategory within the selected category.")
    rule, jurisdiction = _route_suggestion(
        db, category.id, subcategory_slug, payload.jurisdiction_id,
        payload.district, payload.state_name, payload.ward, payload.location_text
    )
    department = db.get(Department, rule.department_id) if rule else None
    route_confirmed = rule is not None and rule.confidence >= 0.8
    status_value = ComplaintStatus.SUBMITTED if route_confirmed else ComplaintStatus.ROUTING_REVIEW
    complaint = Complaint(
        reference=_next_reference(db),
        idempotency_key=payload.idempotency_key,
        citizen_id=user.id,
        title=payload.title.strip(),
        original_description=payload.description.strip(),
        original_transcript=payload.transcript.strip(),
        description=payload.description.strip(),
        language=payload.language,
        category_id=category.id,
        category_slug=category.slug,
        subcategory_slug=subcategory_slug,
        priority=payload.priority,
        safety_flags=payload.safety_flags,
        affected_count=payload.affected_count,
        location_text=payload.location_text.strip(),
        locality=payload.locality.strip(),
        village=payload.village.strip(),
        ward=payload.ward.strip(),
        panchayat=payload.panchayat.strip(),
        municipality=payload.municipality.strip(),
        district=payload.district.strip(),
        state_name=payload.state_name.strip(),
        postal_code=payload.postal_code.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
        jurisdiction_id=jurisdiction.id if jurisdiction else None,
        department_id=department.id if route_confirmed else None,
        suggested_department_id=department.id if department else None,
        routing_confidence=rule.confidence if rule else 0,
        routing_state="configured" if route_confirmed else "human_review",
        status=status_value,
        due_at=utcnow() + timedelta(days=7),
        authority_decision=(
            f"Configured local rule: {rule.authority}; asset owner: {rule.asset_owner}."
            if route_confirmed else (
                f"Low-confidence routing suggestion to {department.name} ({rule.confidence:.0%}); staff confirmation is required."
                if rule else
                "No configured responsibility rule matched the submitted jurisdiction and location; human review is required."
            )
        ),
    )
    db.add(complaint)
    db.flush()
    _append_event(db, complaint, user, "created", "Citizen submitted a complaint.", to_status=status_value)
    if route_confirmed:
        db.add(
            RoutingHistory(
                complaint_id=complaint.id,
                actor_id=None,
                to_department_id=department.id,
                confidence=rule.confidence,
                reason=complaint.authority_decision,
            )
        )
    else:
        if rule and department:
            db.add(
                RoutingHistory(
                    complaint_id=complaint.id,
                    actor_id=None,
                    to_department_id=department.id,
                    confidence=rule.confidence,
                    reason=complaint.authority_decision,
                )
            )
        create_in_app_notification(
            db, user.id, complaint.id, "routing_review",
            "Your complaint needs a staff member to confirm the responsible authority.",
        )
    try:
        db.commit()
        db.refresh(complaint)
    except IntegrityError:
        db.rollback()
        prior = db.execute(
            select(Complaint).where(Complaint.idempotency_key == payload.idempotency_key)
        ).scalar_one_or_none()
        if prior and prior.citizen_id == user.id:
            return prior
        raise HTTPException(409, "The submission could not be completed. Retry with the same submission key.")
    return complaint


@router.get("/complaints/{complaint_id}", response_model=ComplaintDetail)
def complaint_detail(
    complaint_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    complaint = _authorized_complaint(db, user, complaint_id)
    db.refresh(complaint)
    return ComplaintDetail(
        complaint=ComplaintOut.model_validate(complaint),
        events=[EventOut.model_validate(event) for event in complaint.events],
        evidence=[
            {
                "id": item.id,
                "file_name": item.file_name,
                "description": item.description,
                "content_type": item.content_type,
                "uploaded_by": item.uploaded_by,
                "verification_status": item.verification_status,
                "created_at": item.created_at,
                "url": f"/api/v1/evidence/{item.id}",
            }
            for item in db.execute(
                select(Evidence).where(Evidence.complaint_id == complaint.id).order_by(Evidence.created_at)
            ).scalars().all()
        ],
    )


@router.post("/complaints/{complaint_id}/evidence", status_code=201)
async def upload_evidence(
    complaint_id: UUID,
    description: str = Form(default="", max_length=500),
    evidence_type: str = Query(default="photo", pattern=r"^(photo|inspection|completion|dispute)$"),
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    complaint = _authorized_complaint(db, user, complaint_id)
    if user.role == Role.CITIZEN and complaint.status == ComplaintStatus.CLOSED:
        raise HTTPException(409, "Closed complaints do not accept new evidence.")
    if not files or len(files) > 5:
        raise HTTPException(400, "Attach between 1 and 5 images.")
    stored = []
    try:
        for upload in files:
            key, mime, size, digest = await store_image(upload)
            stored.append(
                Evidence(
                    complaint_id=complaint.id,
                    uploaded_by=user.id,
                    file_name=Path(upload.filename or "evidence").name[:255],
                    storage_key=key,
                    content_type=mime,
                    size_bytes=size,
                    description=description.strip(),
                    evidence_type=evidence_type,
                    sha256=digest,
                )
            )
        db.add_all(stored)
        _append_event(db, complaint, user, "evidence_added", f"Added {len(stored)} image evidence item(s).")
        db.commit()
    except Exception:
        db.rollback()
        for evidence in stored:
            if evidence.storage_key:
                try:
                    (Path(settings.upload_dir).resolve() / evidence.storage_key).unlink(missing_ok=True)
                except OSError:
                    pass
        raise
    return [{"id": item.id, "description": item.description, "created_at": item.created_at} for item in stored]


@router.get("/evidence/{evidence_id}")
def get_evidence(
    evidence_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    evidence = db.get(Evidence, evidence_id)
    if not evidence:
        raise HTTPException(404, "Evidence not found.")
    complaint = _authorized_complaint(db, user, evidence.complaint_id)
    if complaint.id != evidence.complaint_id:
        raise HTTPException(404, "Evidence not found.")
    if settings.upload_backend == "db":
        from app.core.blob_store import read_stored_image

        try:
            content, content_type = read_stored_image(evidence.storage_key)
        except LookupError as exc:
            raise HTTPException(404, "Evidence is unavailable.") from exc
    else:
        root = Path(settings.upload_dir).resolve()
        path = (root / evidence.storage_key).resolve()
        if path.parent != root or not path.is_file():
            raise HTTPException(404, "Evidence is unavailable.")
        content, content_type = path.read_bytes(), evidence.content_type
    return Response(
        content,
        media_type=content_type,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/complaints/{complaint_id}/assignment")
def assign_complaint(
    complaint_id: UUID,
    payload: AssignmentIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.SUPERVISOR.value, Role.DISTRICT_ADMIN.value)),
):
    complaint = _authorized_complaint(db, user, complaint_id)
    if complaint.routing_state == "human_review":
        raise HTTPException(409, "Confirm responsible authority before assigning this complaint.")
    if complaint.status not in {
        ComplaintStatus.SUBMITTED,
        ComplaintStatus.ASSIGNED,
        ComplaintStatus.ACKNOWLEDGED,
        ComplaintStatus.INSPECTION_PENDING,
        ComplaintStatus.INSPECTED,
        ComplaintStatus.PLANNED,
        ComplaintStatus.IN_PROGRESS,
        ComplaintStatus.RESOURCE_WAIT,
        ComplaintStatus.DELAYED,
        ComplaintStatus.DISPUTED,
    }:
        raise HTTPException(409, "This complaint is not in an assignable workflow state.")
    officer = db.get(User, payload.officer_id)
    if not officer or not officer.is_active or officer.role != Role.FIELD_OFFICER or officer.department_id != complaint.department_id:
        raise HTTPException(400, "Choose an active officer from the responsible department.")
    before = complaint.status
    previous_officer_id = complaint.assigned_to
    same_officer = previous_officer_id == officer.id
    complaint.assigned_to = officer.id
    if not same_officer or before in {ComplaintStatus.SUBMITTED, ComplaintStatus.DISPUTED}:
        complaint.status = ComplaintStatus.ASSIGNED
    _append_event(db, complaint, user, "assignment", payload.reason.strip(), before, complaint.status)
    if previous_officer_id and previous_officer_id != officer.id:
        create_in_app_notification(
            db, previous_officer_id, complaint.id, "assignment",
            "The complaint was reassigned by the department supervisor.",
        )
    create_in_app_notification(db, officer.id, complaint.id, "assignment", "A complaint was assigned to you.")
    create_in_app_notification(db, complaint.citizen_id, complaint.id, "assignment", "A responsible field officer was assigned.")
    db.commit()
    db.refresh(complaint)
    return ComplaintOut.model_validate(complaint)


@router.patch("/complaints/{complaint_id}/status", response_model=ComplaintOut)
def update_status(
    complaint_id: UUID,
    payload: StatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    complaint = _authorized_complaint(db, user, complaint_id)
    if user.role not in {Role.FIELD_OFFICER, Role.SUPERVISOR, Role.DISTRICT_ADMIN}:
        raise HTTPException(403, "Only authorized service staff can update work status.")
    if user.role == Role.FIELD_OFFICER and complaint.assigned_to != user.id:
        raise HTTPException(403, "Only the assigned field officer can update this complaint.")
    if user.role == Role.SUPERVISOR and complaint.department_id != user.department_id:
        raise HTTPException(403, "This complaint is outside your department.")
    target = payload.status
    if target not in {ComplaintStatus.ACKNOWLEDGED, ComplaintStatus.INSPECTION_PENDING, ComplaintStatus.CLOSED}:
        raise HTTPException(403, "Use the dedicated workflow action for this status.")
    if target == ComplaintStatus.CLOSED and user.role != Role.DISTRICT_ADMIN:
        raise HTTPException(403, "Only district administration can close a resident-verified complaint.")
    if target not in ALLOWED_TRANSITIONS[complaint.status]:
        raise HTTPException(409, f"Status cannot change from {complaint.status.value} to {target.value}.")
    if target == ComplaintStatus.AWAITING_CITIZEN:
        evidence = db.execute(
            select(Evidence.id).where(
                Evidence.complaint_id == complaint.id,
                Evidence.evidence_type == "completion",
                Evidence.content_type.in_(["image/jpeg", "image/png", "image/webp"]),
            ).limit(1)
        ).first()
        if not evidence:
            raise HTTPException(409, "Add a completion photo before requesting resident verification.")
    before = complaint.status
    complaint.status = target
    _append_event(db, complaint, user, "status", payload.message.strip(), before, target)
    create_in_app_notification(
        db,
        complaint.citizen_id,
        complaint.id,
        "status",
        f"Your complaint status is now {target.value.replace('_', ' ')}.",
    )
    db.commit()
    db.refresh(complaint)
    return complaint


@router.post("/complaints/{complaint_id}/work-records", status_code=201)
def add_work_record(
    complaint_id: UUID,
    payload: WorkRecordIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    complaint = _authorized_complaint(db, user, complaint_id)
    if user.role not in {Role.FIELD_OFFICER, Role.SUPERVISOR, Role.DISTRICT_ADMIN}:
        raise HTTPException(403, "Only service staff can add field records.")
    if user.role == Role.FIELD_OFFICER and complaint.assigned_to != user.id:
        raise HTTPException(403, "Only the assigned field officer can add field records.")
    if payload.kind == "delay" and (not payload.delay_reason or not payload.next_action.strip()):
        raise HTTPException(400, "A delay reason and next action are required.")
    if payload.kind == "inspection" and complaint.status not in {
        ComplaintStatus.ACKNOWLEDGED, ComplaintStatus.INSPECTION_PENDING
    }:
        raise HTTPException(409, "Inspection findings can only be recorded before work starts.")
    if payload.kind == "progress":
        if complaint.status not in {
            ComplaintStatus.INSPECTED, ComplaintStatus.PLANNED, ComplaintStatus.DELAYED,
            ComplaintStatus.RESOURCE_WAIT, ComplaintStatus.IN_PROGRESS,
        }:
            raise HTTPException(409, "Record an inspection before starting or resuming work.")
        latest_plan = db.execute(
            select(WorkPlan)
            .where(WorkPlan.complaint_id == complaint.id)
            .order_by(WorkPlan.created_at.desc())
            .limit(1)
        ).scalars().first()
        if latest_plan and latest_plan.approval_status != "approved":
            raise HTTPException(409, "A supervisor must approve the latest work plan before work resumes.")
    if payload.kind == "resource_request" and complaint.status not in {
        ComplaintStatus.INSPECTED, ComplaintStatus.PLANNED, ComplaintStatus.IN_PROGRESS,
        ComplaintStatus.DELAYED,
    }:
        raise HTTPException(409, "Record an inspection before requesting work resources.")
    if payload.kind == "delay" and complaint.status not in {
        ComplaintStatus.PLANNED, ComplaintStatus.IN_PROGRESS, ComplaintStatus.RESOURCE_WAIT,
    }:
        raise HTTPException(409, "A work plan or active work is required before recording a delay.")
    record = WorkRecord(
        complaint_id=complaint.id,
        actor_id=user.id,
        kind=payload.kind,
        summary=payload.summary.strip(),
        details=payload.details.strip(),
        delay_reason=payload.delay_reason,
        next_action=payload.next_action.strip(),
        waiting_since=payload.waiting_since,
    )
    db.add(record)
    before = complaint.status
    if payload.kind == "inspection":
        complaint.status = ComplaintStatus.INSPECTED
    elif payload.kind == "delay":
        complaint.status = ComplaintStatus.DELAYED
    elif payload.kind == "resource_request":
        complaint.status = ComplaintStatus.RESOURCE_WAIT
    elif payload.kind == "progress" and complaint.status in {ComplaintStatus.INSPECTED, ComplaintStatus.PLANNED, ComplaintStatus.DELAYED, ComplaintStatus.RESOURCE_WAIT}:
        complaint.status = ComplaintStatus.IN_PROGRESS
    _append_event(db, complaint, user, payload.kind, payload.summary.strip(), before, complaint.status)
    create_in_app_notification(db, complaint.citizen_id, complaint.id, payload.kind, payload.summary.strip())
    db.commit()
    return {"id": record.id, "status": complaint.status.value, "created_at": record.timestamp}


@router.post("/complaints/{complaint_id}/work-plan", status_code=201)
def create_work_plan(
    complaint_id: UUID,
    payload: WorkPlanIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.FIELD_OFFICER.value, Role.SUPERVISOR.value, Role.DISTRICT_ADMIN.value)),
):
    complaint = _authorized_complaint(db, user, complaint_id)
    if user.role == Role.FIELD_OFFICER and complaint.assigned_to != user.id:
        raise HTTPException(403, "Only the assigned field officer can create a work plan.")
    if payload.expected_start and payload.expected_end and payload.expected_end < payload.expected_start:
        raise HTTPException(400, "Expected end must not be before expected start.")
    if complaint.status not in {
        ComplaintStatus.INSPECTED, ComplaintStatus.DELAYED, ComplaintStatus.RESOURCE_WAIT,
        ComplaintStatus.IN_PROGRESS, ComplaintStatus.PLANNED,
    }:
        raise HTTPException(409, "Record an inspection before creating a work plan.")
    plan = WorkPlan(
        complaint_id=complaint.id,
        created_by=user.id,
        work_type=payload.work_type,
        team=payload.team,
        materials=payload.materials,
        equipment=payload.equipment,
        contractor=payload.contractor,
        dependencies=payload.dependencies,
        expected_start=payload.expected_start,
        expected_end=payload.expected_end,
        approval_status="pending",
    )
    db.add(plan)
    before = complaint.status
    complaint.status = ComplaintStatus.PLANNED
    _append_event(db, complaint, user, "work_plan", "Work plan submitted for review. Resources are not yet allocated.", before, complaint.status)
    db.commit()
    return {"id": plan.id, "approval_status": plan.approval_status, "status": complaint.status.value}


@router.get("/complaints/{complaint_id}/work")
def complaint_work(
    complaint_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    complaint = _authorized_complaint(db, user, complaint_id)
    plans = db.execute(
        select(WorkPlan).where(WorkPlan.complaint_id == complaint.id).order_by(WorkPlan.created_at.desc())
    ).scalars().all()
    records = db.execute(
        select(WorkRecord).where(WorkRecord.complaint_id == complaint.id).order_by(WorkRecord.timestamp.desc())
    ).scalars().all()
    return {
        "plans": [
            {
                "id": item.id,
                "work_type": item.work_type,
                "team": item.team,
                "materials": item.materials,
                "equipment": item.equipment,
                "contractor": item.contractor,
                "dependencies": item.dependencies,
                "expected_start": item.expected_start,
                "expected_end": item.expected_end,
                "approval_status": item.approval_status,
                "approval_note": item.approval_note,
                "created_at": item.created_at,
            }
            for item in plans
        ],
        "records": [
            {
                "id": item.id,
                "kind": item.kind,
                "summary": item.summary,
                "details": item.details,
                "delay_reason": item.delay_reason,
                "next_action": item.next_action,
                "waiting_since": item.waiting_since,
                "created_at": item.timestamp,
            }
            for item in records
        ],
    }


@router.post("/work-plans/{plan_id}/decision")
def decide_work_plan(
    plan_id: UUID,
    payload: WorkPlanDecisionIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.SUPERVISOR.value, Role.DISTRICT_ADMIN.value)),
):
    plan = db.get(WorkPlan, plan_id)
    if not plan:
        raise HTTPException(404, "Work plan not found.")
    complaint = _authorized_complaint(db, user, plan.complaint_id)
    if plan.approval_status != "pending" and not (
        user.role == Role.DISTRICT_ADMIN and plan.approval_status == "forwarded"
    ):
        raise HTTPException(409, "This work plan has already been reviewed.")
    if payload.decision == "approved" and user.role == Role.SUPERVISOR and complaint.department_id != user.department_id:
        raise HTTPException(404, "Work plan not found.")
    plan.approval_status = payload.decision
    plan.approval_note = payload.reason.strip()
    plan.approved_by = user.id
    plan.approved_at = utcnow()
    _append_event(db, complaint, user, f"work_plan_{payload.decision}", payload.reason.strip())
    if payload.decision == "forwarded":
        recipients = db.execute(
            select(User.id).where(User.role == Role.DISTRICT_ADMIN, User.is_active.is_(True))
        ).scalars().all()
        for recipient in recipients:
            create_in_app_notification(db, recipient, complaint.id, "work_plan_forwarded", payload.reason.strip())
    db.commit()
    return {"id": plan.id, "approval_status": plan.approval_status, "approved_at": plan.approved_at}


@router.post("/complaints/{complaint_id}/completion", status_code=201)
def submit_completion(
    complaint_id: UUID,
    payload: CompletionIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.FIELD_OFFICER.value, Role.SUPERVISOR.value, Role.DISTRICT_ADMIN.value)),
):
    complaint = _authorized_complaint(db, user, complaint_id)
    if user.role == Role.FIELD_OFFICER and complaint.assigned_to != user.id:
        raise HTTPException(403, "Only the assigned field officer can submit completion.")
    if complaint.status not in {
        ComplaintStatus.IN_PROGRESS, ComplaintStatus.DELAYED, ComplaintStatus.RESOURCE_WAIT,
        ComplaintStatus.COMPLETION_REVIEW,
    }:
        raise HTTPException(409, "Work must be in progress before completion can be submitted.")
    photo = db.execute(
        select(Evidence.id).where(
            Evidence.complaint_id == complaint.id,
            Evidence.evidence_type == "completion",
            Evidence.content_type.in_(["image/jpeg", "image/png", "image/webp"]),
        ).limit(1)
    ).first()
    if not photo:
        raise HTTPException(409, "Upload at least one completion photo before submitting completion.")
    resolution = Resolution(
        complaint_id=complaint.id,
        submitted_by=user.id,
        description=payload.description.strip(),
        remaining_issues=payload.remaining_issues.strip(),
        status="awaiting_citizen",
    )
    db.add(resolution)
    before = complaint.status
    complaint.status = ComplaintStatus.AWAITING_CITIZEN
    _append_event(
        db, complaint, user, "completion_submitted",
        payload.description.strip() + (
            f" Remaining issues: {payload.remaining_issues.strip()}"
            if payload.remaining_issues.strip() else ""
        ),
        before, complaint.status,
    )
    create_in_app_notification(
        db, complaint.citizen_id, complaint.id, "completion",
        "The service team submitted completion for your confirmation.",
    )
    db.commit()
    db.refresh(resolution)
    return {"id": resolution.id, "status": complaint.status.value}


@router.post("/complaints/{complaint_id}/resolution")
def decide_resolution(
    complaint_id: UUID,
    payload: ResolutionDecisionIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.CITIZEN.value)),
):
    complaint = _authorized_complaint(db, user, complaint_id)
    if complaint.status != ComplaintStatus.AWAITING_CITIZEN:
        raise HTTPException(409, "This complaint is not waiting for your decision.")
    if not payload.confirmed and len(payload.note.strip()) < 3:
        raise HTTPException(400, "Tell the team what still needs attention.")
    resolution = db.execute(
        select(Resolution)
        .where(Resolution.complaint_id == complaint.id, Resolution.status == "awaiting_citizen")
        .order_by(Resolution.created_at.desc())
    ).scalars().first()
    if not resolution:
        raise HTTPException(409, "No completion submission is awaiting review.")
    resolution.citizen_decision = "verified" if payload.confirmed else "disputed"
    resolution.decision_at = utcnow()
    resolution.decision_note = payload.note.strip()
    resolution.status = resolution.citizen_decision
    before = complaint.status
    complaint.status = ComplaintStatus.VERIFIED if payload.confirmed else ComplaintStatus.DISPUTED
    _append_event(
        db, complaint, user,
        "citizen_verified" if payload.confirmed else "citizen_disputed",
        payload.note.strip() or "Resident confirmed the resolution.",
        before, complaint.status,
    )
    if not payload.confirmed:
        recipients = db.execute(
            select(User.id).where(
                User.role == Role.SUPERVISOR,
                User.department_id == complaint.department_id,
                User.is_active.is_(True),
            )
        ).scalars().all()
        for recipient in recipients:
            create_in_app_notification(
                db, recipient, complaint.id, "dispute",
                "A resident disputed the proposed resolution and requested further work.",
            )
    else:
        create_in_app_notification(
            db, complaint.citizen_id, complaint.id, "verified",
            "Your confirmation was recorded. The district workflow may now close the case.",
        )
    db.commit()
    return {"status": complaint.status.value, "resolution_status": resolution.status}


@router.patch("/complaints/{complaint_id}/route")
def confirm_route(
    complaint_id: UUID,
    payload: RoutingDecisionIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.DISTRICT_ADMIN.value)),
):
    complaint = _authorized_complaint(db, user, complaint_id)
    if complaint.status in {
        ComplaintStatus.AWAITING_CITIZEN, ComplaintStatus.VERIFIED, ComplaintStatus.CLOSED
    }:
        raise HTTPException(409, "Routing cannot be changed after completion has been submitted.")
    department = db.get(Department, payload.department_id)
    if not department or not department.active:
        raise HTTPException(400, "Choose an active department.")
    before_department = complaint.department_id
    before_status = complaint.status
    previous_officer_id = complaint.assigned_to
    if complaint.assigned_to and complaint.department_id != department.id:
        complaint.assigned_to = None
        complaint.status = ComplaintStatus.SUBMITTED
        if previous_officer_id:
            create_in_app_notification(
                db, previous_officer_id, complaint.id, "routing",
                "The complaint was rerouted and removed from your queue.",
            )
    complaint.department_id = department.id
    complaint.routing_state = "corrected"
    complaint.routing_confidence = 1.0
    complaint.authority_decision = f"Staff-confirmed routing: {payload.reason.strip()}"
    if complaint.status == ComplaintStatus.ROUTING_REVIEW:
        complaint.status = ComplaintStatus.SUBMITTED
    db.add(
        RoutingHistory(
            complaint_id=complaint.id,
            actor_id=user.id,
            from_department_id=before_department,
            to_department_id=department.id,
            confidence=1.0,
            reason=payload.reason.strip(),
        )
    )
    _append_event(db, complaint, user, "routing_corrected", complaint.authority_decision, before_status, complaint.status)
    supervisors = db.execute(
        select(User.id).where(
            User.role == Role.SUPERVISOR,
            User.department_id == department.id,
            User.is_active.is_(True),
        )
    ).scalars().all()
    for recipient in supervisors:
        create_in_app_notification(db, recipient, complaint.id, "routing", "A complaint requires department review.")
    create_in_app_notification(
        db, complaint.citizen_id, complaint.id, "routing",
        f"Your complaint was routed to {department.name} for review.",
    )
    db.commit()
    db.refresh(complaint)
    return ComplaintOut.model_validate(complaint)


@router.post("/complaints/{complaint_id}/escalations", status_code=201)
def request_escalation(
    complaint_id: UUID,
    payload: EscalationIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.CITIZEN.value)),
):
    complaint = _authorized_complaint(db, user, complaint_id)
    if complaint.status in {ComplaintStatus.CLOSED, ComplaintStatus.VERIFIED}:
        raise HTTPException(409, "A verified or closed complaint cannot be escalated.")
    escalation = Escalation(
        complaint_id=complaint.id,
        requested_by=user.id,
        reason=payload.reason.strip(),
    )
    db.add(escalation)
    _append_event(db, complaint, user, "escalation_requested", payload.reason.strip())
    admins = db.execute(
        select(User.id).where(User.role == Role.DISTRICT_ADMIN, User.is_active.is_(True))
    ).scalars().all()
    for recipient in admins:
        create_in_app_notification(
            db, recipient, complaint.id, "escalation",
            "A resident requested district-level review.",
        )
    db.commit()
    return {"id": escalation.id, "status": escalation.status}


@router.get("/admin/escalations")
def admin_escalations(
    status_filter: str | None = Query(default=None, alias="status", pattern=r"^(open|reviewed|declined)$"),
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles(Role.DISTRICT_ADMIN.value)),
):
    query = select(Escalation).order_by(Escalation.created_at.desc()).limit(200)
    if status_filter:
        query = query.where(Escalation.status == status_filter)
    rows = db.execute(query).scalars().all()
    return [
        {
            "id": item.id,
            "complaint_id": item.complaint_id,
            "reference": db.get(Complaint, item.complaint_id).reference,
            "title": db.get(Complaint, item.complaint_id).title,
            "reason": item.reason,
            "status": item.status,
            "review_note": item.review_note,
            "created_at": item.created_at,
        }
        for item in rows
    ]


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    notification = db.get(Notification, notification_id)
    if not notification or notification.user_id != user.id:
        raise HTTPException(404, "Notification not found.")
    if not notification.read_at:
        notification.read_at = utcnow()
        db.commit()
    return {"id": notification.id, "read_at": notification.read_at}


@router.patch("/admin/escalations/{escalation_id}")
def review_escalation(
    escalation_id: UUID,
    payload: EscalationReviewIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.DISTRICT_ADMIN.value)),
):
    escalation = db.get(Escalation, escalation_id)
    if not escalation:
        raise HTTPException(404, "Escalation not found.")
    if escalation.status != "open":
        raise HTTPException(409, "This escalation has already been reviewed.")
    escalation.status = payload.status
    escalation.reviewed_by = user.id
    escalation.review_note = payload.note.strip()
    complaint = db.get(Complaint, escalation.complaint_id)
    _append_event(db, complaint, user, "escalation_reviewed", payload.note.strip())
    create_in_app_notification(
        db, escalation.requested_by, complaint.id, "escalation_review",
        f"District review recorded: {payload.status}.",
    )
    db.commit()
    return {"id": escalation.id, "status": escalation.status, "review_note": escalation.review_note}


@router.get("/notifications")
def notifications(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    rows = db.execute(
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
    ).scalars().all()
    return [
        {
            "id": item.id,
            "complaint_id": item.complaint_id,
            "event_type": item.event_type,
            "content": item.content,
            "created_at": item.created_at,
            "read_at": item.read_at,
            "provider_status": item.provider_status,
        }
        for item in rows
    ]


@router.get("/schemes")
def schemes(_user: User = Depends(current_user)):
    # One canonical, fictional informational list for every screen.
    from app.services.offices import SCHEMES

    return [
        {
            "id": scheme.name.lower().replace(" ", "-"),
            "name": scheme.name,
            "description": scheme.note,
            "source_url": None,
        }
        for scheme in SCHEMES
    ]


@router.get("/operations.csv")
def operations_csv(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.SUPERVISOR.value, Role.DISTRICT_ADMIN.value)),
):
    query = select(Complaint).order_by(Complaint.created_at)
    if user.role == Role.SUPERVISOR:
        query = query.where(Complaint.department_id == user.department_id)
    rows = db.execute(query).scalars().all()
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["reference", "issue", "category", "status", "priority", "district", "created_utc"])
    for complaint in rows:
        writer.writerow(
            [
                complaint.reference,
                complaint.title,
                complaint.category_slug,
                complaint.status.value,
                complaint.priority,
                complaint.district,
                complaint.created_at.isoformat(),
            ]
        )
    return Response(
        "\ufeff" + output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="awaaz-operations.csv"', "Cache-Control": "private, no-store"},
    )
