from __future__ import annotations

import re

from app.services import OfficeInfo, OfficeLookup, OfficialInfo, SchemeInfo
from app.services.parser_rules import CATEGORY_SLUGS, SUBCATEGORY_SLUGS


DEMO_OFFICIAL_NAMES: dict[str, str] = {
    "demo-supervisor-water": "Ms. Kavya Reddy (fictional)",
    "demo-field-water": "Mr. Imran Sheikh (fictional)",
    "demo-supervisor-roads": "Ms. Ananya Rao (fictional)",
    "demo-field-roads": "Mr. Vikram Nair (fictional)",
    "demo-supervisor-sanitation": "Ms. Meera Iyer (fictional)",
    "demo-field-sanitation": "Mr. Arjun Das (fictional)",
    "demo-supervisor-drainage": "Ms. Sneha Kapoor (fictional)",
    "demo-field-drainage": "Mr. Ravi Menon (fictional)",
    "demo-supervisor-lighting": "Ms. Priya Nair (fictional)",
    "demo-field-lighting": "Mr. Sanjay Verma (fictional)",
}

DEMO_DEPARTMENTS: dict[str, str] = {
    "water": "Water Services",
    "roads": "Roads & Transport",
    "sanitation": "Sanitation",
    "drainage": "Drainage & Sewage",
    "lighting": "Public Lighting",
}

CATEGORY_DEPARTMENT: dict[str, str] = {
    "water": "water",
    "roads": "roads",
    "sanitation": "sanitation",
    "drainage": "drainage",
    "lighting": "lighting",
    "public_spaces": "roads",
    "environment": "sanitation",
    "other": "roads",
}

SCHEMES: tuple[SchemeInfo, ...] = (
    SchemeInfo(
        name="CPGRAMS",
        note="Related schemes (informational). Informational only, no eligibility advice.",
    ),
    SchemeInfo(
        name="Swachh Bharat Mission-Urban",
        note="Related schemes (informational). Informational only, no eligibility advice.",
    ),
)

WARD_ID_RE = re.compile(r"^ward-([1-5])$")


def ward_number(ward_id: str) -> int:
    match = WARD_ID_RE.fullmatch(ward_id.strip())
    if not match:
        raise ValueError("ward_id must look like ward-1 through ward-5.")
    return int(match.group(1))


def lookup_offices(
    category: str,
    subcategory: str | None = None,
    ward_id: str = "ward-4",
) -> OfficeLookup:
    if category not in CATEGORY_SLUGS:
        raise ValueError("Unknown category slug.")
    if subcategory is not None and (
        subcategory not in SUBCATEGORY_SLUGS
        or not subcategory.startswith(f"{category}.")
    ):
        raise ValueError("Subcategory does not belong to the selected category.")

    number = ward_number(ward_id)
    department_key = CATEGORY_DEPARTMENT[category]
    department = DEMO_DEPARTMENTS[department_key]
    office = OfficeInfo(
        name=f"Ward {number} {department} Office (Demo)",
        address=f"Demo address, Ward {number}",
        hours="Mon-Sat 10:00-17:00 (demo)",
    )
    officials = [
        OfficialInfo(role="Department supervisor", name=DEMO_OFFICIAL_NAMES[f"demo-supervisor-{department_key}"]),
        OfficialInfo(role="Field officer", name=DEMO_OFFICIAL_NAMES[f"demo-field-{department_key}"]),
    ]
    return OfficeLookup(office=office, officials=officials, schemes=list(SCHEMES), demo_data=True)
