from __future__ import annotations

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.entities import (
    Department,
    Jurisdiction,
    Office,
    OfficeAssignment,
    Role,
    Scheme,
    User,
    utcnow,
)
from app.seed import DEMO_PASSWORD
from app.services.offices import DEMO_DEPARTMENTS, DEMO_OFFICIAL_NAMES, SCHEMES


JURISDICTION_NAME = "SIMULATED · Example District"
WARD_COUNT = 5
DEMO_ROLES = {
    "supervisor": Role.SUPERVISOR,
    "field": Role.FIELD_OFFICER,
}


def _get_or_create(db, model, **values):
    instance = db.execute(select(model).where(model.name == values["name"])).scalar_one_or_none()
    if instance:
        return instance
    instance = model(**values)
    db.add(instance)
    db.flush()
    return instance


def seed_offices() -> None:
    with SessionLocal() as db:
        jurisdiction = _get_or_create(
            db,
            Jurisdiction,
            name=JURISDICTION_NAME,
            state_name="Demo State",
            district="Example District",
            authority="Fictional demo authority",
            sample_data=True,
            active=True,
        )
        departments = {
            key: _get_or_create(db, Department, name=name, active=True)
            for key, name in DEMO_DEPARTMENTS.items()
        }

        demo_users: dict[str, User] = {}
        for username, display_name in DEMO_OFFICIAL_NAMES.items():
            kind, department_key = username.removeprefix("demo-").split("-", 1)
            user = db.execute(select(User).where(User.username == username)).scalar_one_or_none()
            if not user:
                user = User(
                    username=username,
                    display_name=display_name,
                    password_hash=hash_password(DEMO_PASSWORD),
                    role=DEMO_ROLES[kind],
                    department_id=departments[department_key].id,
                    preferred_language="en",
                    is_active=True,
                )
                db.add(user)
            else:
                user.display_name = display_name
                user.role = DEMO_ROLES[kind]
                user.department_id = departments[department_key].id
                user.is_active = True
            demo_users[username] = user
        db.flush()

        for ward_number in range(1, WARD_COUNT + 1):
            for department_key, department_name in DEMO_DEPARTMENTS.items():
                name = f"SIMULATED · Ward {ward_number} {department_name} Office (Demo)"
                office = db.execute(select(Office).where(Office.name == name)).scalar_one_or_none()
                if office:
                    continue
                office = Office(
                    name=name,
                    department_id=departments[department_key].id,
                    jurisdiction_id=jurisdiction.id,
                    address=f"Demo address, Ward {ward_number}",
                    public_phone=None,
                    source_url=None,
                    verified_at=None,
                    active=True,
                )
                db.add(office)
                db.flush()
                for kind in ("supervisor", "field"):
                    user = demo_users[f"demo-{kind}-{department_key}"]
                    existing = db.execute(
                        select(OfficeAssignment.id).where(
                            OfficeAssignment.user_id == user.id,
                            OfficeAssignment.office_id == office.id,
                        )
                    ).first()
                    if not existing:
                        db.add(
                            OfficeAssignment(
                                user_id=user.id,
                                office_id=office.id,
                                effective_from=utcnow(),
                                effective_until=None,
                                changed_by=user.id,
                                reason="Simulated demo office assignment",
                            )
                        )

        for scheme in SCHEMES:
            exists = db.execute(select(Scheme.id).where(Scheme.name == scheme.name)).first()
            if exists:
                continue
            db.add(
                Scheme(
                    name=scheme.name,
                    description=f"Related schemes (informational). {scheme.note}.",
                    source_url="",
                    verified_at=None,
                    demo_record=True,
                    active=True,
                )
            )
        db.commit()


if __name__ == "__main__":
    seed_offices()
