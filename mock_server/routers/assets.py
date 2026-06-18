"""
Asset API Router — ADVAIT Mock Server
Endpoints:
  GET /api/v1/assets/search                  - Search assets by name / alias
  GET /api/v1/assets/topology                - Full graph topology of inter-asset relationships
  GET /api/v1/assets/{asset_id}              - Get full asset detail
  GET /api/v1/assets/{asset_id}/hierarchy    - Get hierarchy (parent/children/siblings)
  GET /api/v1/assets/{asset_id}/related      - Get related assets (directional)
  GET /api/v1/assets/{asset_id}/health       - Get composite health score and condition index
"""

import json
from pathlib import Path
from fastapi import APIRouter, Request, Query
from fastapi.responses import JSONResponse

from mock_server.models.errors import error_response, paginate, check_asset_access

router = APIRouter(prefix="/api/v1/assets", tags=["Assets"])

# Load data once
DATA_PATH = Path(__file__).parent.parent / "data" / "assets.json"
with open(DATA_PATH, "r", encoding="utf-8") as f:
    ASSET_DATA = json.load(f)

ASSETS: list[dict] = ASSET_DATA["assets"]
HIERARCHIES: dict = ASSET_DATA["hierarchies"]
RELATED: dict = ASSET_DATA["related"]
TOPOLOGY: list[dict] = ASSET_DATA.get("topology", [])


def _find_asset(asset_id: str) -> dict | None:
    return next((a for a in ASSETS if a["asset_id"] == asset_id), None)


def _search_assets(q: str, asset_type: str | None, site_id: str | None) -> list[dict]:
    q_lower = q.lower().strip()
    results = []
    for asset in ASSETS:
        # Match against asset_id, asset_name, or any alias
        searchable = [asset["asset_id"].lower(), asset["asset_name"].lower()]
        searchable += [alias.lower() for alias in asset.get("aliases", [])]
        if any(q_lower in s for s in searchable):
            # Apply optional filters
            if asset_type and asset["asset_type"].lower() != asset_type.lower():
                continue
            if site_id and asset["site_id"] != site_id:
                continue
            results.append(asset)
    return results


def _asset_summary(asset: dict) -> dict:
    """Return a lightweight summary (used in search results)."""
    return {
        "asset_id": asset["asset_id"],
        "asset_name": asset["asset_name"],
        "asset_type": asset["asset_type"],
        "site_id": asset["site_id"],
        "unit_id": asset["unit_id"],
        "status": asset["status"],
        "criticality": asset["criticality"],
        "commissioned_date": asset.get("commissioned_date"),
    }


# ---------------------------------------------------------------------------
# GET /api/v1/assets/search
# ---------------------------------------------------------------------------
@router.get("/search")
async def search_assets(
    request: Request,
    q: str = Query("", description="Search query — name, alias, or ID fragment"),
    site_id: str | None = Query(None),
    asset_type: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    matches = _search_assets(q, asset_type, site_id)

    # Filter by user access
    user = getattr(request.state, "user", {})
    authorized_units = user.get("authorized_units", [])
    accessible = [a for a in matches if a["unit_id"] in authorized_units]

    summaries = [_asset_summary(a) for a in accessible]
    return paginate(summaries, page, page_size)


# ---------------------------------------------------------------------------
# GET /api/v1/assets/lookup  (internal — unfiltered by user access)
# Used by pre-orchestration pipeline so permission_resolver can block,
# rather than search silently hiding unauthorized assets.
# ---------------------------------------------------------------------------
@router.get("/lookup")
async def lookup_assets(
    request: Request,
    q: str = Query("", description="Search query — name, alias, or ID fragment"),
    asset_type: str | None = Query(None),
    site_id: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """Returns all matching assets WITHOUT unit-access filtering.
    The caller (pipeline permission_resolver) is responsible for authorization."""
    matches = _search_assets(q, asset_type, site_id)
    summaries = [_asset_summary(a) for a in matches]
    return paginate(summaries, page, page_size)



# ---------------------------------------------------------------------------
# GET /api/v1/assets/{asset_id}
# ---------------------------------------------------------------------------
@router.get("/{asset_id}")
async def get_asset(request: Request, asset_id: str):
    asset = _find_asset(asset_id)

    if not asset:
        return error_response(404, "ASSET_NOT_FOUND", f"Asset with ID '{asset_id}' does not exist.", request)

    # Access control
    if not check_asset_access(asset["unit_id"], request):
        return error_response(
            403, "ACCESS_DENIED",
            f"You do not have access to assets in unit '{asset['unit_id']}'.",
            request,
        )

    return asset


# ---------------------------------------------------------------------------
# GET /api/v1/assets/{asset_id}/hierarchy
# ---------------------------------------------------------------------------
@router.get("/{asset_id}/hierarchy")
async def get_asset_hierarchy(request: Request, asset_id: str):
    asset = _find_asset(asset_id)

    if not asset:
        return error_response(404, "ASSET_NOT_FOUND", f"Asset with ID '{asset_id}' does not exist.", request)

    if not check_asset_access(asset["unit_id"], request):
        return error_response(
            403, "ACCESS_DENIED",
            f"You do not have access to assets in unit '{asset['unit_id']}'.",
            request,
        )

    hierarchy = HIERARCHIES.get(asset_id)
    if not hierarchy:
        # Return minimal hierarchy for assets without explicit definition
        return {
            "asset_id": asset_id,
            "asset_name": asset["asset_name"],
            "parent": {"asset_id": asset["unit_id"], "asset_name": asset["unit_id"], "asset_type": "Unit"},
            "children": [],
            "siblings": [],
        }

    return {"asset_id": asset_id, "asset_name": asset["asset_name"], **hierarchy}


# ---------------------------------------------------------------------------
# GET /api/v1/assets/{asset_id}/related
# ---------------------------------------------------------------------------
@router.get("/{asset_id}/related")
async def get_related_assets(request: Request, asset_id: str):
    asset = _find_asset(asset_id)

    if not asset:
        return error_response(404, "ASSET_NOT_FOUND", f"Asset with ID '{asset_id}' does not exist.", request)

    if not check_asset_access(asset["unit_id"], request):
        return error_response(
            403, "ACCESS_DENIED",
            f"You do not have access to assets in unit '{asset['unit_id']}'.",
            request,
        )

    relationships = RELATED.get(asset_id, [])
    return {"asset_id": asset_id, "relationships": relationships}


# ---------------------------------------------------------------------------
# GET /api/v1/assets/topology
# Must be declared AFTER /search and BEFORE /{asset_id} to avoid routing conflict
# ---------------------------------------------------------------------------
@router.get("/topology")
async def get_topology(request: Request):
    """Return complete directed graph of inter-asset relationships."""
    return {
        "node_count": len(ASSETS),
        "edge_count": len(TOPOLOGY),
        "edges": TOPOLOGY
    }


# ---------------------------------------------------------------------------
# GET /api/v1/assets/{asset_id}/health
# ---------------------------------------------------------------------------
@router.get("/{asset_id}/health")
async def get_asset_health(request: Request, asset_id: str):
    """Return composite health score, trend direction, and contributing factors."""
    asset = _find_asset(asset_id)

    if not asset:
        return error_response(404, "ASSET_NOT_FOUND", f"Asset with ID '{asset_id}' does not exist.", request)

    if not check_asset_access(asset["unit_id"], request):
        return error_response(
            403, "ACCESS_DENIED",
            f"You do not have access to assets in unit '{asset['unit_id']}'.",
            request,
        )

    # Import KPI data for health score
    import json as _json
    from pathlib import Path as _Path
    try:
        kpi_path = _Path(__file__).parent.parent / "data" / "kpis.json"
        with open(kpi_path, "r", encoding="utf-8") as _f:
            kpi_data = _json.load(_f)["kpis"]
        kpi = kpi_data.get(asset_id, {})
    except Exception:
        kpi = {}

    health_score = kpi.get("health_score", 100)
    health_trend = kpi.get("health_trend", "STABLE")
    availability = kpi.get("availability")
    mtbf = kpi.get("mtbf_hours")

    # Determine health category
    if health_score >= 85:
        health_category = "GOOD"
    elif health_score >= 65:
        health_category = "FAIR"
    elif health_score >= 40:
        health_category = "POOR"
    else:
        health_category = "CRITICAL"

    return {
        "asset_id": asset_id,
        "asset_name": asset["asset_name"],
        "health_score": health_score,
        "health_category": health_category,
        "health_trend": health_trend,
        "availability_pct": availability,
        "mtbf_hours": mtbf,
        "contributing_factors": [
            f"MTBF: {mtbf} hours" if mtbf else None,
            f"Availability: {availability}%" if availability else None,
            f"Asset status: {asset.get('status', 'unknown')}",
        ],
        "asset_status": asset.get("status"),
        "criticality": asset.get("criticality"),
    }
