from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.security import current_user
from app.models import User
from app.services.geo import resolve_location
from app.services.offices import lookup_offices
from app.services.parser_llm import llm_enabled, parse_with_llm
from app.services.parser_rules import parse_rules


router = APIRouter()


class ParseRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    language: Literal["en", "hi", "te"] | None = None


class GeoRequest(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


@router.get("/config/public")
def public_config():
    return {
        "demo_mode": settings.demo_mode,
        "llm_enabled": llm_enabled(),
        "upload_backend": settings.upload_backend,
    }


@router.post("/reports/parse")
def parse_report(payload: ParseRequest, _user: User = Depends(current_user)):
    text = payload.text.strip()
    if not text:
        raise HTTPException(400, "Spoken text is required.")
    result = parse_with_llm(payload.text, payload.language) if llm_enabled() else None
    if result is None:
        result = parse_rules(payload.text, payload.language)
    return result.as_dict()


@router.post("/geo/resolve")
def geo_resolve(payload: GeoRequest, _user: User = Depends(current_user)):
    try:
        return resolve_location(payload.lat, payload.lng).as_dict()
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/offices/lookup")
def office_lookup(
    category: str = Query(..., min_length=1, max_length=64),
    subcategory: str | None = Query(default=None, max_length=64),
    ward_id: str = Query(default="ward-4", max_length=16),
    _user: User = Depends(current_user),
):
    try:
        return lookup_offices(category, subcategory, ward_id).as_dict()
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
