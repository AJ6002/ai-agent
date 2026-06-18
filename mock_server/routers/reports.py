"""
Report API Router — ADVAIT Mock Server
Endpoints:
  GET /api/v1/reports  - List and filter reports
"""

import json
from pathlib import Path
from datetime import datetime
from fastapi import APIRouter, Request, Query

from mock_server.models.errors import error_response, paginate

router = APIRouter(prefix="/api/v1/reports", tags=["Reports"])

DATA_PATH = Path(__file__).parent.parent / "data" / "reports.json"
ASSET_DATA_PATH = Path(__file__).parent.parent / "data" / "assets.json"

with open(DATA_PATH, "r", encoding="utf-8") as f:
    REPORT_DATA = json.load(f)

with open(ASSET_DATA_PATH, "r", encoding="utf-8") as f:
    ASSET_STORE = json.load(f)

REPORTS: list[dict] = REPORT_DATA["reports"]
ASSETS_LIST = ASSET_STORE["assets"]


def _check_permission(request: Request) -> bool:
    user = getattr(request.state, "user", {})
    return user.get("permissions", {}).get("can_view_reports", False)


# ---------------------------------------------------------------------------
# GET /api/v1/reports
# ---------------------------------------------------------------------------
@router.get("")
async def list_reports(
    request: Request,
    asset_id: str | None = Query(None),
    unit_id: str | None = Query(None),
    report_type: str | None = Query(None),
    from_: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    if not _check_permission(request):
        return error_response(403, "ACCESS_DENIED", "Your role does not have permission to view reports.", request)

    reports = REPORTS

    # Filter by asset_id (asset scope overlap)
    if asset_id:
        reports = [r for r in reports if asset_id in r.get("asset_scope", [])]

    # Filter by unit_id
    if unit_id:
        reports = [r for r in reports if unit_id in r.get("asset_scope", [])]

    # Filter by report type
    if report_type:
        reports = [r for r in reports if r["report_type"] == report_type]

    # Filter by date range
    if from_ or to:
        def in_range(report_date: str) -> bool:
            try:
                rd = datetime.fromisoformat(report_date)
                if from_:
                    if rd < datetime.fromisoformat(from_):
                        return False
                if to:
                    if rd > datetime.fromisoformat(to):
                        return False
                return True
            except Exception:
                return True  # Don't exclude on parse error

        reports = [r for r in reports if in_range(r["date"])]

    return paginate(reports, page, page_size)
