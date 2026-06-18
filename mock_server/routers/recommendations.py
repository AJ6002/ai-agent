"""
Recommendations API Router — ADVAIT Mock Server
Endpoints:
  GET /api/v1/recommendations  - Retrieve failure-mode-tied workflow recommendations
"""

import json
from pathlib import Path
from fastapi import APIRouter, Request, Query

from mock_server.models.errors import paginate

router = APIRouter(prefix="/api/v1/recommendations", tags=["Recommendations"])

DATA_PATH = Path(__file__).parent.parent / "data" / "recommendations.json"
with open(DATA_PATH, "r", encoding="utf-8") as f:
    REC_DATA = json.load(f)

RECOMMENDATIONS: list[dict] = REC_DATA["recommendations"]


# ---------------------------------------------------------------------------
# GET /api/v1/recommendations
# ---------------------------------------------------------------------------
@router.get("")
async def list_recommendations(
    request: Request,
    fm_id: str | None = Query(None, description="Filter by failure mode ID (e.g. FM-COMP-001)"),
    failure_mode: str | None = Query(None, description="Partial text match on failure_mode field"),
    asset_type: str | None = Query(None, description="Filter by asset type: Compressor, Pump, Gas Turbine, Boiler"),
    priority: str | None = Query(None, description="Filter by priority: CRITICAL, HIGH, MEDIUM, LOW"),
    action_type: str | None = Query(None, description="Filter by action type: INSPECTION, REPLACEMENT, CLEANING, etc."),
    trigger: str | None = Query(None, description="Filter by trigger condition e.g. HIGH_VIBRATION"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    results = list(RECOMMENDATIONS)

    if fm_id:
        results = [r for r in results if r.get("fm_id") == fm_id]
    if failure_mode:
        results = [r for r in results if failure_mode.lower() in r.get("failure_mode", "").lower()]
    if asset_type:
        results = [r for r in results if r.get("asset_type", "").lower() == asset_type.lower()]
    if priority:
        results = [r for r in results if r.get("priority", "").upper() == priority.upper()]
    if action_type:
        results = [r for r in results if r.get("action_type", "").upper() == action_type.upper()]
    if trigger:
        results = [r for r in results if trigger.upper() in [t.upper() for t in r.get("trigger_conditions", [])]]

    return paginate(results, page, page_size)
