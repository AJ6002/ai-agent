"""
KPI API Router — ADVAIT Mock Server
Endpoints:
  GET /api/v1/kpis                  - Get KPIs for one or all assets
  GET /api/v1/kpis/worst            - Rank assets by worst MTBF, OEE, or health score
  GET /api/v1/kpis/{asset_id}       - Get KPIs for a specific asset
"""

import json
from pathlib import Path
from fastapi import APIRouter, Request, Query

from mock_server.models.errors import error_response, paginate

router = APIRouter(prefix="/api/v1/kpis", tags=["KPIs"])

DATA_PATH = Path(__file__).parent.parent / "data" / "kpis.json"
with open(DATA_PATH, "r", encoding="utf-8") as f:
    KPI_DATA = json.load(f)

KPIS: dict = KPI_DATA["kpis"]


# ---------------------------------------------------------------------------
# GET /api/v1/kpis/worst — must be defined BEFORE /{asset_id}
# ---------------------------------------------------------------------------
@router.get("/worst")
async def get_worst_assets(
    request: Request,
    metric: str = Query("mtbf_hours", description="Metric to rank by: mtbf_hours, oee, health_score, availability"),
    limit: int = Query(5, ge=1, le=50, description="Number of worst-performing assets to return"),
    asset_type: str | None = Query(None, description="Optional filter by asset type"),
):
    all_kpis = list(KPIS.values())
    # Sort ascending (lowest value = worst performance)
    try:
        ranked = sorted(all_kpis, key=lambda x: x.get(metric, 9999))
    except TypeError:
        ranked = all_kpis

    return {
        "metric": metric,
        "ranked_by": "ascending (worst first)",
        "results": ranked[:limit]
    }


# ---------------------------------------------------------------------------
# GET /api/v1/kpis
# ---------------------------------------------------------------------------
@router.get("")
async def list_kpis(
    request: Request,
    health_trend: str | None = Query(None, description="Filter by health_trend: DEGRADING, STABLE, IMPROVING"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    results = list(KPIS.values())
    if health_trend:
        results = [k for k in results if k.get("health_trend", "").upper() == health_trend.upper()]
    return paginate(results, page, page_size)


# ---------------------------------------------------------------------------
# GET /api/v1/kpis/{asset_id}
# ---------------------------------------------------------------------------
@router.get("/{asset_id}")
async def get_kpi(request: Request, asset_id: str):
    kpi = KPIS.get(asset_id)
    if not kpi:
        return error_response(404, "RESOURCE_NOT_FOUND", f"No KPI data found for asset '{asset_id}'.", request)
    return kpi
