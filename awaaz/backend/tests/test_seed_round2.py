from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import IssueCategory
from app.seed import seed_demo


def test_seeded_subcategories_link_to_their_parent():
    seed_demo()
    with SessionLocal() as db:
        child = db.execute(
            select(IssueCategory).where(IssueCategory.slug == "water.pipeline_leak")
        ).scalar_one()
        parent = db.execute(
            select(IssueCategory).where(IssueCategory.slug == "water")
        ).scalar_one()
        assert child.parent_id == parent.id
        orphans = db.execute(
            select(IssueCategory).where(
                IssueCategory.slug.like("%.%"),
                IssueCategory.parent_id.is_(None),
            )
        ).scalars().all()
        assert orphans == []
