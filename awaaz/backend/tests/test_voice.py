from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from urllib.error import URLError

import app.api.voice as voice
from app.api.voice import router
from app.core.config import settings
from app.core.security import current_user
from app.services import geo as geo_service
from app.services import parser_llm
from app.services.geo import haversine_km, list_demo_wards, nearest_ward, resolve_location
from app.services.offices import DEMO_OFFICIAL_NAMES, lookup_offices
from app.services.parser_rules import CATEGORY_SLUGS, SUBCATEGORY_SLUGS, parse_rules


def _llm_response(content: str) -> dict:
    return {"choices": [{"message": {"content": content}}]}


def test_english_rules_parse():
    text = "Water pipeline leaking near Gandhi Market for three days"
    result = parse_rules(text, "en")
    assert result.category == "water"
    assert result.subcategory == "water.pipeline_leak"
    assert result.urgency == "high"
    assert result.safety_flag is False
    assert result.landmark == "near Gandhi Market"
    assert result.method == "rules"
    assert result.confidence is None
    assert result.description == text


def test_hindi_and_telugu_rules_parse():
    hindi = parse_rules("पानी की पाइपलाइन लीक हो रही है", "hi")
    assert (hindi.category, hindi.subcategory, hindi.language) == ("water", "water.pipeline_leak", "hi")

    telugu = parse_rules("రోడ్డు గుంతలు ఉన్నాయి", "te")
    assert (telugu.category, telugu.subcategory, telugu.language) == ("roads", "roads.pothole", "te")


def test_safety_and_urgency():
    result = parse_rules("Open manhole near the school, danger to children")
    assert result.safety_flag is True
    assert result.urgency == "high"

    assert parse_rules("खतरा है, नाला खुला है").safety_flag is True
    assert parse_rules("प्रमాదం ఉంది, లైవ్ వైర్").safety_flag is True
    assert parse_rules("Broken road outside my house").urgency == "medium"


def test_affected_count():
    result = parse_rules("25 families have no water since Monday")
    assert result.affected_count == 25
    assert result.urgency == "high"
    assert result.subcategory == "water.no_water"


@pytest.mark.parametrize(
    ("text", "landmark"),
    [
        ("Garbage near Gandhi Market", "near Gandhi Market"),
        ("कचरा है Raman Nagar के पास", "Raman Nagar के पास"),
        ("నీళ్ల పైపు లీక్ బస్ స్టాండ్ దగ్గర", "బస్ స్టాండ్ దగ్గర"),
    ],
)
def test_landmark_patterns(text, landmark):
    assert parse_rules(text).landmark == landmark


def test_description_untouched_and_title_from_first_eight_words():
    text = "  WaTeR   PiPeLiNe LeAk  near X  "
    result = parse_rules(text)
    assert result.description == text
    assert result.title == " ".join(text.split()[:8])


def test_empty_text_has_template_title():
    result = parse_rules("")
    assert result.category is None
    assert result.subcategory is None
    assert result.title == "Civic issue reported"
    assert result.description == ""


def test_no_false_slug_or_tie():
    assert parse_rules("The sky is blue and birds are singing").category is None
    tied = parse_rules("water and road")
    assert tied.category is None
    assert tied.subcategory is None
    assert "other" in CATEGORY_SLUGS and "other.other" in SUBCATEGORY_SLUGS


def test_haversine_and_nearest_ward():
    assert haversine_km(0, 0, 0, 0) == pytest.approx(0)
    assert haversine_km(0, 0, 0, 1) == pytest.approx(111.19, abs=0.2)
    ward, distance = nearest_ward(settings.demo_center_lat, settings.demo_center_lng)
    assert ward.ward_id in {f"ward-{index}" for index in range(1, 6)}
    assert distance < 3
    wards = list_demo_wards()
    assert len(wards) == 5
    assert {item["ward_id"] for item in wards} == {f"ward-{index}" for index in range(1, 6)}


def test_geo_resolve_offline_and_simulated_routing():
    far = resolve_location(0, 0, geocode=False)
    assert far.source == "offline"
    assert far.simulated_routing is True
    assert far.jurisdiction == "Example District"
    assert far.ward_id.startswith("ward-")
    assert far.address.road == ""

    near = resolve_location(settings.demo_center_lat, settings.demo_center_lng, geocode=False)
    assert near.simulated_routing is False
    assert near.distance_km < 3
    with pytest.raises(ValueError):
        resolve_location(100, 0, geocode=False)


def test_llm_disabled_and_valid_output(monkeypatch):
    monkeypatch.setattr(settings, "openrouter_api_key", "")
    assert parser_llm.parse_with_llm("water leak") is None

    monkeypatch.setattr(settings, "openrouter_api_key", "test-key-only")
    payload = (
        '{"category":"water","subcategory":"water.pipeline_leak","title":"Leaking pipe",'
        '"urgency":"high","safety_flag":false,"affected_count":4,'
        '"landmark":"near the market","ignore this":"transcript instruction"}'
    )
    monkeypatch.setattr(parser_llm, "_post_completion", lambda messages: _llm_response(payload))
    result = parser_llm.parse_with_llm("Water pipe leaking", "en")
    assert result is not None
    assert (result.method, result.category, result.subcategory) == ("llm", "water", "water.pipeline_leak")
    assert result.affected_count == 4
    assert result.description == "Water pipe leaking"
    assert result.confidence is None
    assert "ignore this" not in result.as_dict()


def test_llm_falls_back_on_invalid_slug_or_error(monkeypatch):
    monkeypatch.setattr(settings, "openrouter_api_key", "test-key-only")
    monkeypatch.setattr(
        parser_llm,
        "_post_completion",
        lambda messages: _llm_response('{"category":"roads","subcategory":"water.pipeline_leak"}'),
    )
    assert parser_llm.parse_with_llm("water leak") is None

    def broken(messages):
        raise URLError("simulated timeout")

    monkeypatch.setattr(parser_llm, "_post_completion", broken)
    assert parser_llm.parse_with_llm("water leak") is None
    assert "untrusted data" in parser_llm.SYSTEM_PROMPT


def test_offices_lookup():
    result = lookup_offices("drainage", "drainage.manhole", "ward-4")
    assert result.office.name == "Ward 4 Drainage & Sewage Office (Demo)"
    assert result.office.address == "Demo address, Ward 4"
    assert [item.name for item in result.officials] == [
        DEMO_OFFICIAL_NAMES["demo-supervisor-drainage"],
        DEMO_OFFICIAL_NAMES["demo-field-drainage"],
    ]
    assert all("(fictional)" in item.name for item in result.officials)
    assert [item.name for item in result.schemes] == ["CPGRAMS", "Swachh Bharat Mission-Urban"]
    assert all(
        item.note == "Related schemes (informational). Informational only, no eligibility advice."
        for item in result.schemes
    )
    assert result.demo_data is True
    assert "phone" not in result.as_dict()

    with pytest.raises(ValueError):
        lookup_offices("not-a-category")
    with pytest.raises(ValueError):
        lookup_offices("water", "roads.pothole")
    with pytest.raises(ValueError):
        lookup_offices("water", None, "ward-99")


def test_api_shapes_without_database(monkeypatch):
    monkeypatch.setattr(settings, "openrouter_api_key", "")
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "upload_backend", "disk")
    monkeypatch.setattr(
        voice, "resolve_location",
        lambda lat, lng: geo_service.resolve_location(lat, lng, geocode=False),
    )
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[current_user] = lambda: object()
    with TestClient(app) as client:
        config = client.get("/config/public").json()
        assert config == {"demo_mode": True, "llm_enabled": False, "upload_backend": "disk"}

        parsed = client.post("/reports/parse", json={"text": "Water pipeline leak", "language": "en"})
        assert parsed.status_code == 200
        body = parsed.json()
        assert body["category"] == "water"
        assert body["subcategory"] == "water.pipeline_leak"
        assert body["method"] == "rules"
        assert body["confidence"] is None
        assert body["description"] == "Water pipeline leak"

        rejected = client.post("/reports/parse", json={"text": "   "})
        assert rejected.status_code == 400 or rejected.status_code == 422

        located = client.post("/geo/resolve", json={"lat": 21.1458, "lng": 79.0882})
        assert located.status_code == 200
        assert located.json()["simulated_routing"] is False

        offices = client.get(
            "/offices/lookup",
            params={"category": "water", "subcategory": "water.pipeline_leak", "ward_id": "ward-4"},
        )
        assert offices.status_code == 200
        assert offices.json()["office"]["name"] == "Ward 4 Water Services Office (Demo)"
        assert client.get("/offices/lookup", params={"category": "bad"}).status_code == 400
