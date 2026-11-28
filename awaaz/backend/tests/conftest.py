import os
import shutil
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


_test_root = Path(tempfile.mkdtemp(prefix="awaaz-test-"))
os.environ["AWAAZ_DATABASE_URL"] = "sqlite://"
os.environ["AWAAZ_SECRET_KEY"] = "test-only-signing-key-with-more-than-32-characters"
os.environ["AWAAZ_UPLOAD_DIR"] = str(_test_root / "uploads")
os.environ["AWAAZ_DEMO_SEED"] = "false"

from app.core.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
from app.models.entities import AuthorityRule, Department, IssueCategory, Jurisdiction, Role, User  # noqa: E402
from app.core.security import hash_password  # noqa: E402


@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    upload_root = _test_root / "uploads"
    if upload_root.exists():
        shutil.rmtree(upload_root)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def civic_setup():
    with SessionLocal() as db:
        water = IssueCategory(
            slug="water",
            labels={"en": "Water", "hi": "पानी", "te": "నీరు"},
        )
        db.add(water)
        db.flush()
        pipeline = IssueCategory(
            slug="water.pipeline_leak",
            parent_id=water.id,
            labels={"en": "Pipeline leak", "hi": "पाइपलाइन रिसाव", "te": "పైప్‌లైన్ లీక్"},
        )
        department = Department(name="Water Services")
        db.add_all([pipeline, department])
        db.flush()
        jurisdiction = Jurisdiction(
            name="SIMULATED · Example District",
            state_name="Demo State",
            district="Example District",
            authority="Fictional local authority",
            sample_data=True,
        )
        db.add(jurisdiction)
        db.flush()
        db.add(
            AuthorityRule(
                jurisdiction_id=jurisdiction.id,
                category_id=water.id,
                subcategory_slug=pipeline.slug,
                locality_match="Ward 4",
                department_id=department.id,
                asset_owner="Fictional Water Services",
                authority="Local demo rule",
                confidence=0.9,
            )
        )
        supervisor = User(
            username="supervisor",
            display_name="Test Supervisor",
            password_hash=hash_password("test-password-123"),
            role=Role.SUPERVISOR,
            department_id=department.id,
        )
        officer = User(
            username="officer",
            display_name="Test Officer",
            password_hash=hash_password("test-password-123"),
            role=Role.FIELD_OFFICER,
            department_id=department.id,
        )
        admin = User(
            username="admin",
            display_name="Test Admin",
            password_hash=hash_password("test-password-123"),
            role=Role.DISTRICT_ADMIN,
        )
        db.add_all([supervisor, officer, admin])
        db.commit()
        return {
            "department_id": str(department.id),
            "jurisdiction_id": str(jurisdiction.id),
            "category_id": str(water.id),
            "officer_id": str(officer.id),
        }
