"""
Maintenance / CMMS API Router — ADVAIT Mock Server
Endpoints:
  GET /api/v1/maintenance/work-orders         - Search all work orders
  GET /api/v1/maintenance/{asset_id}/history  - Work order history for an asset
  GET /api/v1/maintenance/{asset_id}/schedule - Planned / overdue work orders for an asset
"""

import json
from pathlib import Path
from fastapi import APIRouter, Request, Query
from fastapi.responses import JSONResponse

from mock_server.models.errors import error_response, paginate, check_asset_access

router = APIRouter(prefix="/api/v1/maintenance", tags=["Maintenance / CMMS"])

DATA_PATH = Path(__file__).parent.parent / "data" / "work_orders.json"
with open(DATA_PATH, "r", encoding="utf-8") as f:
    WO_DATA = json.load(f)

WORK_ORDERS: list[dict] = WO_DATA["work_orders"]
SCHEDULES: dict = WO_DATA["schedules"]


# ---------------------------------------------------------------------------
# GET /api/v1/maintenance/work-orders
# ---------------------------------------------------------------------------
@router.get("/work-orders")
async def search_work_orders(
    request: Request,
    asset_id: str | None = Query(None, description="Filter by asset ID"),
    status: str | None = Query(None, description="Filter by status: Closed, In Progress, Planned"),
    wo_type: str | None = Query(None, description="Filter by work order type (partial match)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    results = list(WORK_ORDERS)
    if asset_id:
        results = [w for w in results if w["asset_id"] == asset_id]
    if status:
        results = [w for w in results if w["status"].lower() == status.lower()]
    if wo_type:
        results = [w for w in results if wo_type.lower() in w["type"].lower()]
    return paginate(results, page, page_size)


# ---------------------------------------------------------------------------
# GET /api/v1/maintenance/{asset_id}/history
# ---------------------------------------------------------------------------
@router.get("/{asset_id}/history")
async def get_maintenance_history(
    request: Request,
    asset_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    history = [w for w in WORK_ORDERS if w["asset_id"] == asset_id and w["status"] == "Closed"]
    if not history:
        return paginate([], page, page_size)
    return paginate(history, page, page_size)


# ---------------------------------------------------------------------------
# GET /api/v1/maintenance/{asset_id}/schedule
# ---------------------------------------------------------------------------
@router.get("/{asset_id}/schedule")
async def get_maintenance_schedule(request: Request, asset_id: str):
    schedule = SCHEDULES.get(asset_id, [])
    in_progress = [w for w in WORK_ORDERS if w["asset_id"] == asset_id and w["status"] == "In Progress"]
    return {
        "asset_id": asset_id,
        "in_progress": in_progress,
        "planned": schedule,
        "overdue": [s for s in schedule if s.get("overdue", False)],
    }
