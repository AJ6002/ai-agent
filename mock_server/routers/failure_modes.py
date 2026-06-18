"""
Failure Mode API Router — ADVAIT Mock Server
Endpoints:
  GET  /api/v1/failure-modes          - List all failure modes (filterable by asset_type)
  POST /api/v1/failure-modes/match    - Match symptoms to failure modes for an asset
"""

import json
from pathlib import Path
from fastapi import APIRouter, Request, Query

from mock_server.models.errors import error_response

router = APIRouter(prefix="/api/v1/failure-modes", tags=["Failure Modes"])

DATA_PATH = Path(__file__).parent.parent / "data" / "failure_modes.json"
ASSET_DATA_PATH = Path(__file__).parent.parent / "data" / "assets.json"

with open(DATA_PATH, "r", encoding="utf-8") as f:
    FM_DATA = json.load(f)

with open(ASSET_DATA_PATH, "r", encoding="utf-8") as f:
    ASSET_STORE = json.load(f)

FAILURE_MODES: list[dict] = FM_DATA["failure_modes"]
ASSETS_LIST = ASSET_STORE["assets"]


def _get_asset(asset_id: str) -> dict | None:
    return next((a for a in ASSETS_LIST if a["asset_id"] == asset_id), None)


def _score_match(fm: dict, symptoms: list[str]) -> float:
    """Calculate probability score based on symptom overlap."""
    fm_symptoms = set(fm["symptoms"])
    query_symptoms = set(symptoms)
    matched = fm_symptoms & query_symptoms
    if not matched:
        return 0.0
    # Score = matched / total expected symptoms, weighted by RPN
    coverage = len(matched) / len(fm_symptoms)
    rpn_weight = min(fm["rpn"] / 400, 1.0)  # Normalise RPN to 0-1
    return round(coverage * 0.7 + rpn_weight * 0.3, 2)


# ---------------------------------------------------------------------------
# GET /api/v1/failure-modes
# ---------------------------------------------------------------------------
@router.get("")
async def list_failure_modes(
    request: Request,
    asset_id: str | None = Query(None),
    asset_type: str | None = Query(None),
):
    modes = FAILURE_MODES

    # If asset_id given, derive asset_type from it
    if asset_id:
        asset = _get_asset(asset_id)
        if not asset:
            return error_response(404, "ASSET_NOT_FOUND", f"Asset '{asset_id}' not found.", request)
        asset_type = asset["asset_type"]

    if asset_type:
        modes = [m for m in modes if m["asset_type"].lower() == asset_type.lower()]

    # Return lightweight summary
    summaries = [
        {
            "fm_id": m["fm_id"],
            "asset_type": m["asset_type"],
            "failure_mode": m["failure_mode"],
            "symptoms": m["symptoms"],
            "rpn": m["rpn"],
        }
        for m in modes
    ]

    return {"data": summaries}


# ---------------------------------------------------------------------------
# POST /api/v1/failure-modes/match
# ---------------------------------------------------------------------------
@router.post("/match")
async def match_failure_modes(request: Request):
    body = await request.json()

    asset_id = body.get("asset_id")
    asset_type = body.get("asset_type")
    symptoms: list[str] = body.get("symptoms", [])

    if not asset_id:
        return error_response(400, "INVALID_REQUEST", "Field 'asset_id' is required.", request)
    if not symptoms:
        return error_response(400, "INVALID_REQUEST", "Field 'symptoms' must be a non-empty list.", request)

    # Resolve asset_type if not provided
    if not asset_type:
        asset = _get_asset(asset_id)
        if not asset:
            return error_response(404, "ASSET_NOT_FOUND", f"Asset '{asset_id}' not found.", request)
        asset_type = asset["asset_type"]

    # Filter by asset type and score
    candidates = [m for m in FAILURE_MODES if m["asset_type"].lower() == asset_type.lower()]

    results = []
    for fm in candidates:
        score = _score_match(fm, symptoms)
        if score == 0.0:
            continue
        fm_symptoms = set(fm["symptoms"])
        query_symptoms = set(symptoms)
        matched = list(fm_symptoms & query_symptoms)
        unmatched = list(fm_symptoms - query_symptoms)

        results.append({
            "fm_id": fm["fm_id"],
            "failure_mode": fm["failure_mode"],
            "probability_score": score,
            "rpn": fm["rpn"],
            "symptoms_matched": matched,
            "symptoms_unmatched": unmatched,
            "causes": fm["causes"],
            "effects": fm["effects"],
            "recommended_actions": fm["recommended_actions"],
        })

    # Sort by probability score descending
    results.sort(key=lambda x: x["probability_score"], reverse=True)

    return {
        "asset_id": asset_id,
        "matched_failure_modes": results,
    }
