from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import (
    Base,
    Complaint,
    Department,
    IssueCategory,
    Jurisdiction,
    Role,
    User,
)
from app.models.entities import ComplaintStatus, ReportEvent, AuthorityRule, utcnow


DEMO_PASSWORD = "Awaaz-demo-2026"
DEPARTMENTS = [
    "Sanitation",
    "Water Services",
    "Roads & Transport",
    "Drainage & Sewage",
    "Public Lighting",
    "Public Spaces",
    "Environmental Services",
]
CATEGORIES = {
    "roads": ({"en": "Roads & transportation", "hi": "सड़क और यातायात", "te": "రోడ్లు, రవాణా"}, ["pothole", "road_damage", "transport", "unsafe_road", "footpath", "signage"]),
    "water": ({"en": "Water supply", "hi": "पानी की आपूर्ति", "te": "నీటి సరఫరా"}, ["pipeline_leak", "water_quality", "public_tap", "low_supply", "no_water", "tanker_service"]),
    "sanitation": ({"en": "Sanitation & waste", "hi": "स्वच्छता और कचरा", "te": "పారిశుధ్యం, వ్యర్థాలు"}, ["garbage", "public_toilet", "collection", "open_dump", "missed_collection"]),
    "drainage": ({"en": "Drainage & sewage", "hi": "जल निकासी और सीवेज", "te": "డ్రైనేజీ, మురుగునీరు"}, ["blocked_drain", "sewage", "flooding", "manhole", "sewage_overflow"]),
    "lighting": ({"en": "Electricity & public lighting", "hi": "बिजली और सार्वजनिक रोशनी", "te": "విద్యుత్, ప్రజా దీపాలు"}, ["streetlight", "power", "public_lighting", "exposed_wire", "power_outage"]),
    "public_spaces": ({"en": "Public spaces & facilities", "hi": "सार्वजनिक स्थान और सुविधाएं", "te": "ప్రజా స్థలాలు, సదుపాయాలు"}, ["park", "public_building", "bus_shelter", "public_facility"]),
    "environment": ({"en": "Environment", "hi": "पर्यावरण", "te": "పర్యావరణం"}, ["pollution", "tree", "water_body", "noise"]),
    "other": ({"en": "Other", "hi": "अन्य", "te": "ఇతర"}, ["other"]),
}

SUBCATEGORY_LABELS = {
    "pothole": ("Pothole", "सड़क का गड्ढा", "రోడ్డు గుంత"),
    "road_damage": ("Damaged road", "क्षतिग्रस्त सड़क", "దెబ్బతిన్న రహదారి"),
    "transport": ("Public transport", "सार्वजनिक परिवहन", "ప్రజా రవాణా"),
    "unsafe_road": ("Unsafe road", "असुरक्षित सड़क", "ప్రమాదకర రహదారి"),
    "footpath": ("Footpath", "फुटपाथ", "కాలిబాట"),
    "signage": ("Road signage", "सड़क संकेत", "రోడ్డు సూచికలు"),
    "pipeline_leak": ("Pipeline leak", "पाइपलाइन रिसाव", "పైప్‌లైన్ లీక్"),
    "water_quality": ("Water quality", "पानी की गुणवत्ता", "నీటి నాణ్యత"),
    "public_tap": ("Public tap", "सार्वजनिक नल", "ప్రజా కుళాయి"),
    "low_supply": ("Low water supply", "कम पानी की आपूर्ति", "తక్కువ నీటి సరఫరా"),
    "no_water": ("No water supply", "पानी की आपूर्ति नहीं", "నీటి సరఫరా లేదు"),
    "tanker_service": ("Water tanker service", "पानी टैंकर सेवा", "నీటి ట్యాంకర్ సేవ"),
    "garbage": ("Garbage / waste", "कचरा / अपशिष्ट", "చెత్త / వ్యర్థాలు"),
    "public_toilet": ("Public toilet", "सार्वजनिक शौचालय", "ప్రజా మరుగుదొడ్డి"),
    "collection": ("Waste collection", "कचरा संग्रह", "వ్యర్థాల సేకరణ"),
    "open_dump": ("Open dumping", "खुले में कचरा", "బహిరంగ చెత్త నిల్వ"),
    "missed_collection": ("Missed collection", "कचरा नहीं उठाया", "చెత్త సేకరణ జరగలేదు"),
    "blocked_drain": ("Blocked drain", "बंद नाली", "మూసుకుపోయిన కాలువ"),
    "sewage": ("Sewage", "सीवेज", "మురుగునీరు"),
    "flooding": ("Waterlogging / flooding", "जलभराव / बाढ़", "నీటి నిల్వ / వరద"),
    "manhole": ("Manhole", "मैनहोल", "మ్యాన్‌హోల్"),
    "sewage_overflow": ("Sewage overflow", "सीवेज का बहाव", "మురుగునీరు పొంగిపొర్లడం"),
    "streetlight": ("Streetlight", "सड़क की बत्ती", "వీధి దీపం"),
    "power": ("Electricity", "बिजली", "విద్యుత్"),
    "public_lighting": ("Public lighting", "सार्वजनिक रोशनी", "ప్రజా దీపాలు"),
    "exposed_wire": ("Exposed wire", "खुला तार", "బయటపడిన విద్యుత్ తీగ"),
    "power_outage": ("Power outage", "बिजली कटौती", "విద్యుత్ అంతరాయం"),
    "park": ("Park", "पार्क", "పార్క్"),
    "public_building": ("Public building", "सार्वजनिक भवन", "ప్రజా భవనం"),
    "bus_shelter": ("Bus shelter", "बस आश्रय", "బస్ షెల్టర్"),
    "public_facility": ("Public facility", "सार्वजनिक सुविधा", "ప్రజా సదుపాయం"),
    "pollution": ("Pollution", "प्रदूषण", "కాలుష్యం"),
    "tree": ("Tree / green space", "पेड़ / हरित क्षेत्र", "చెట్టు / పచ్చదనం"),
    "water_body": ("Water body", "जल निकाय", "జల వనరు"),
    "noise": ("Noise", "शोर", "శబ్దం"),
    "other": ("Other", "अन्य", "ఇతర"),
}


def seed_demo() -> None:
    with SessionLocal() as db:
        for name in DEPARTMENTS:
            if not db.execute(select(Department).where(Department.name == name)).scalar_one_or_none():
                db.add(Department(name=name))
        db.flush()
        department_by_name = {
            department.name: department
            for department in db.execute(select(Department)).scalars().all()
        }
        demo_roles = [
            ("demo-citizen", "Demo Resident", Role.CITIZEN, None),
            ("demo-field-water", "Demo Field Officer · Water", Role.FIELD_OFFICER, "Water Services"),
            ("demo-supervisor-water", "Demo Supervisor · Water", Role.SUPERVISOR, "Water Services"),
            ("demo-field-roads", "Demo Field Officer · Roads", Role.FIELD_OFFICER, "Roads & Transport"),
            ("demo-supervisor-roads", "Demo Supervisor · Roads", Role.SUPERVISOR, "Roads & Transport"),
            ("demo-field-sanitation", "Demo Field Officer · Sanitation", Role.FIELD_OFFICER, "Sanitation"),
            ("demo-supervisor-sanitation", "Demo Supervisor · Sanitation", Role.SUPERVISOR, "Sanitation"),
            ("demo-field-drainage", "Demo Field Officer · Drainage", Role.FIELD_OFFICER, "Drainage & Sewage"),
            ("demo-supervisor-drainage", "Demo Supervisor · Drainage", Role.SUPERVISOR, "Drainage & Sewage"),
            ("demo-field-lighting", "Demo Field Officer · Public Lighting", Role.FIELD_OFFICER, "Public Lighting"),
            ("demo-supervisor-lighting", "Demo Supervisor · Public Lighting", Role.SUPERVISOR, "Public Lighting"),
            ("demo-district-admin", "Demo District Administrator", Role.DISTRICT_ADMIN, None),
        ]
        users = {}
        for username, name, role, department_name in demo_roles:
            user = db.execute(select(User).where(User.username == username)).scalar_one_or_none()
            if not user:
                user = User(
                    username=username,
                    display_name=name,
                    password_hash=hash_password(DEMO_PASSWORD),
                    role=role,
                    department_id=department_by_name[department_name].id if department_name else None,
                    preferred_language="te" if username == "demo-citizen" else "en",
                )
                db.add(user)
            users[username] = user
        jurisdiction = db.execute(
            select(Jurisdiction).where(Jurisdiction.name == "SIMULATED · Example District")
        ).scalar_one_or_none()
        if not jurisdiction:
            jurisdiction = Jurisdiction(
                name="SIMULATED · Example District",
                state_name="Demo State",
                district="Example District",
                authority="Fictional demo authority",
                sample_data=True,
            )
            db.add(jurisdiction)
        for slug, (labels, subcategories) in CATEGORIES.items():
            category = db.execute(select(IssueCategory).where(IssueCategory.slug == slug)).scalar_one_or_none()
            if not category:
                category = IssueCategory(slug=slug, labels=labels)
                db.add(category)
                # Flush so category.id exists before children reference it.
                db.flush()
            for subcategory in subcategories:
                sub_slug = f"{slug}.{subcategory}"
                existing = db.execute(
                    select(IssueCategory).where(IssueCategory.slug == sub_slug)
                ).scalar_one_or_none()
                if not existing:
                    english, hindi, telugu = SUBCATEGORY_LABELS[subcategory]
                    db.add(IssueCategory(slug=sub_slug, parent_id=category.id, labels={"en": english, "hi": hindi, "te": telugu}))
                elif existing.parent_id is None:
                    # Repair catalogs seeded by earlier builds.
                    existing.parent_id = category.id
        db.flush()
        simulated_rules = [
            ("water", "Ward 4", "Water Services"),
            ("water", "Ward 5", "Water Services"),
            ("water", "Ward 7", "Water Services"),
            ("water", "Ward 8", "Water Services"),
            ("roads", "Ward 1", "Roads & Transport"),
            ("lighting", "Ward 2", "Public Lighting"),
            ("sanitation", "Ward 3", "Sanitation"),
            ("drainage", "Ward 6", "Drainage & Sewage"),
        ]
        for category_slug, locality, department_name in simulated_rules:
            category = db.execute(select(IssueCategory).where(IssueCategory.slug == category_slug)).scalar_one()
            exists = db.execute(
                select(AuthorityRule.id).where(
                    AuthorityRule.jurisdiction_id == jurisdiction.id,
                    AuthorityRule.category_id == category.id,
                    AuthorityRule.locality_match == locality,
                )
            ).first()
            if not exists:
                db.add(
                    AuthorityRule(
                        jurisdiction_id=jurisdiction.id,
                        category_id=category.id,
                        locality_match=locality,
                        department_id=department_by_name[department_name].id,
                        asset_owner=f"Fictional Example District {department_name}",
                        authority="Simulated local routing rule",
                        confidence=0.82,
                    )
                )
        db.flush()
        if not db.execute(select(Complaint.id).where(Complaint.reference.like("AWZ-%-SIM-%"))).first():
            citizen = users["demo-citizen"]
            field = users["demo-field-water"]
            samples = [
                ("AWZ-2026-SIM-0001", "Water pipe leaking near the community hall", ComplaintStatus.ASSIGNED, "water", "Ward 4, Example District", field),
                ("AWZ-2026-SIM-0002", "Streetlight not working near the bus stop", ComplaintStatus.SUBMITTED, "lighting", "Ward 2, Example District", None),
                ("AWZ-2026-SIM-0003", "Garbage collection missed this week", ComplaintStatus.INSPECTED, "sanitation", "Ward 3, Example District", users["demo-field-sanitation"]),
                ("AWZ-2026-SIM-0004", "Drain overflow after rainfall", ComplaintStatus.RESOURCE_WAIT, "drainage", "Ward 6, Example District", users["demo-field-drainage"]),
                ("AWZ-2026-SIM-0005", "Road surface damaged near school", ComplaintStatus.IN_PROGRESS, "roads", "Ward 1, Example District", users["demo-field-roads"]),
                ("AWZ-2026-SIM-0006", "Water supply repair ready for resident check", ComplaintStatus.AWAITING_CITIZEN, "water", "Ward 5, Example District", field),
                ("AWZ-2026-SIM-0007", "Water leak returned after repair", ComplaintStatus.DISPUTED, "water", "Ward 7, Example District", field),
                ("AWZ-2026-SIM-0008", "Public tap repaired and resident confirmed", ComplaintStatus.VERIFIED, "water", "Ward 8, Example District", field),
            ]
            for index, (reference, title, state, category_slug, location, officer) in enumerate(samples, start=1):
                category = db.execute(select(IssueCategory).where(IssueCategory.slug == category_slug)).scalar_one()
                department_name = {
                    "water": "Water Services",
                    "lighting": "Public Lighting",
                    "sanitation": "Sanitation",
                    "drainage": "Drainage & Sewage",
                    "roads": "Roads & Transport",
                }[category_slug]
                subcategory = {
                    "water": "pipeline_leak",
                    "lighting": "streetlight",
                    "sanitation": "garbage",
                    "drainage": "blocked_drain",
                    "roads": "road_damage",
                }[category_slug]
                db.add(
                    Complaint(
                        reference=reference,
                        idempotency_key=f"simulated-seed-key-{index:04d}",
                        citizen_id=citizen.id,
                        title=title,
                        original_description="SIMULATED DEMO: Fictional example for product walkthrough.",
                        description="SIMULATED DEMO: Fictional example for product walkthrough.",
                        language="te",
                        category_id=category.id,
                        category_slug=category_slug,
                        subcategory_slug=f"{category_slug}.{subcategory}",
                        location_text=location,
                        ward=location.split(",")[0],
                        district="Example District",
                        state_name="Demo State",
                        jurisdiction_id=jurisdiction.id,
                        department_id=department_by_name[department_name].id,
                        status=state,
                        assigned_to=officer.id if officer else None,
                        due_at=utcnow() + timedelta(days=index - 4),
                        routing_state="configured",
                        routing_confidence=0.82,
                        authority_decision="SIMULATED DEMO DATA — not a real government assignment.",
                    )
                )
        db.commit()


if __name__ == "__main__":
    seed_demo()
