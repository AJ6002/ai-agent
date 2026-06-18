"""
Compliance API Router — ADVAIT Mock Server
Endpoints:
  GET /api/v1/compliance/{asset_id}/checks  - SOP audit trail checks for an asset
  GET /api/v1/compliance/checks             - Search all compliance checks
"""

import json
from pathlib import Path
from fastapi import APIRouter, Request, Query

from mock_server.models.errors import error_response, paginate

router = APIRouter(prefix="/api/v1/compliance", tags=["Compliance"])

DATA_PATH = Path(__file__).parent.parent / "data" / "compliance.json"
with open(DATA_PATH, "r", encoding="utf-8") as f:
    COMPL_DATA = json.load(f)

CHECKS: list[dict] = COMPL_DATA["compliance_checks"]


# ---------------------------------------------------------------------------
# GET /api/v1/compliance/checks  — global search (must be before /{asset_id})
# ---------------------------------------------------------------------------
@router.get("/checks")
async def search_all_checks(
    request: Request,
    status: str | None = Query(None, description="Filter: PASSED, PASSED_WITH_DEVIATION, FAILED"),
    operator_id: str | None = Query(None, description="Filter by operator user ID"),
    sop_id: str | None = Query(None, description="Filter by SOP document ID"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    results = list(CHECKS)
    if status:
        results = [c for c in results if c["status"].upper() == status.upper()]
    if operator_id:
        results = [c for c in results if c.get("operator_id") == operator_id]
    if sop_id:
        results = [c for c in results if c.get("sop_id") == sop_id]
    return paginate(results, page, page_size)


# ---------------------------------------------------------------------------
# GET /api/v1/compliance/{asset_id}/checks
# ---------------------------------------------------------------------------
@router.get("/{asset_id}/checks")
async def get_asset_compliance_checks(
    request: Request,
    asset_id: str,
    status: str | None = Query(None, description="Filter: PASSED, PASSED_WITH_DEVIATION, FAILED"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    results = [c for c in CHECKS if c["asset_id"] == asset_id]
    if status:
        results = [c for c in results if c["status"].upper() == status.upper()]
    if not results:
        return paginate([], page, page_size)
    return paginate(results, page, page_size)
