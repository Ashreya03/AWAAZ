from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ParseResult:
    category: str | None
    subcategory: str | None
    title: str
    description: str
    urgency: str
    safety_flag: bool
    affected_count: int | None
    landmark: str | None
    language: str | None
    method: str
    matched_keywords: list[str]
    confidence: float | None = None

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Address:
    road: str = ""
    suburb: str = ""
    city: str = ""
    state: str = ""
    postcode: str = ""


@dataclass(frozen=True)
class GeoResult:
    lat: float
    lng: float
    address: Address
    ward_id: str
    jurisdiction: str
    distance_km: float
    simulated_routing: bool
    source: str

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class DemoWard:
    ward_id: str
    name: str
    lat: float
    lng: float


@dataclass(frozen=True)
class OfficeInfo:
    name: str
    address: str
    hours: str


@dataclass(frozen=True)
class OfficialInfo:
    role: str
    name: str


@dataclass(frozen=True)
class SchemeInfo:
    name: str
    note: str


@dataclass(frozen=True)
class OfficeLookup:
    office: OfficeInfo
    officials: list[OfficialInfo]
    schemes: list[SchemeInfo]
    demo_data: bool = True

    def as_dict(self) -> dict:
        return asdict(self)
