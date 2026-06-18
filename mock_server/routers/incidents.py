"""
Incidents API Router — ADVAIT Mock Server
Endpoints:
  GET /api/v1/incidents                  - Search / list incident database
  GET /api/v1/incidents/{incident_id}    - Retrieve incident detail with full RCA record
"""

import json
from pathlib import Path
from fastapi import APIRouter, Request, Query

from mock_server.models.errors import error_response, paginate

router = APIRouter(prefix="/api/v1/incidents", tags=["Incidents"])

DATA_PATH = Path(__file__).parent.parent / "data" / "incidents.json"
with open(DATA_PATH, "r", encoding="utf-8") as f:
    INC_DATA = json.load(f)

INCIDENTS: list[dict] = INC_DATA["incidents"]


# ---------------------------------------------------------------------------
# GET /api/v1/incidents
# ---------------------------------------------------------------------------
@router.get("")
async def list_incidents(
    request: Request,
    asset_id: str | None = Query(None, description="Filter by asset ID"),
    severity: str | None = Query(None, description="Filter by severity: CRITICAL, MAJOR, MINOR"),
    sop_followed: bool | None = Query(None, description="Filter by SOP compliance status"),
    fm_id: str | None = Query(None, description="Filter by linked failure mode ID"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    results = list(INCIDENTS)
    if asset_id:
        results = [i for i in results if i["asset_id"] == asset_id]
    if severity:
        results = [i for i in results if i["severity"].upper() == severity.upper()]
    if sop_followed is not None:
        results = [i for i in results if i.get("sop_followed") == sop_followed]
    if fm_id:
        results = [i for i in results if fm_id in i.get("fm_ids_linked", [])]
    return paginate(results, page, page_size)


# ---------------------------------------------------------------------------
# GET /api/v1/incidents/{incident_id}
# ---------------------------------------------------------------------------
@router.get("/{incident_id}")
async def get_incident(request: Request, incident_id: str):
    incident = next((i for i in INCIDENTS if i["incident_id"] == incident_id), None)
    if not incident:
        return error_response(404, "RESOURCE_NOT_FOUND", f"Incident '{incident_id}' not found.", request)
    return incident
