"""
Alarm API Router — ADVAIT Mock Server
Endpoints:
  GET /api/v1/alarms/active          - Active alarms for an asset
  GET /api/v1/alarms/history         - Historical alarms (filtered by time range)
  GET /api/v1/alarms/trips           - Trip events (filtered by time range)
  GET /api/v1/alarms/limits          - Alarm limits/thresholds for an asset
  GET /api/v1/alarms/sequence        - Sequence of events around a trip
"""

import json
from pathlib import Path
from datetime import datetime, timezone
from fastapi import APIRouter, Request, Query

from mock_server.models.errors import error_response, paginate, check_asset_access

router = APIRouter(prefix="/api/v1/alarms", tags=["Alarms"])

DATA_PATH = Path(__file__).parent.parent / "data" / "alarms.json"
ASSET_DATA_PATH = Path(__file__).parent.parent / "data" / "assets.json"

with open(DATA_PATH, "r", encoding="utf-8") as f:
    ALARM_DATA = json.load(f)

with open(ASSET_DATA_PATH, "r", encoding="utf-8") as f:
    ASSET_STORE = json.load(f)

ASSETS_LIST = ASSET_STORE["assets"]


def _get_asset_unit(asset_id: str) -> str | None:
    asset = next((a for a in ASSETS_LIST if a["asset_id"] == asset_id), None)
    return asset["unit_id"] if asset else None


def _parse_dt(dt_str: str) -> datetime | None:
    try:
        return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    except Exception:
        return None


def _in_range(event_ts: str, from_dt: datetime, to_dt: datetime) -> bool:
    ts = _parse_dt(event_ts)
    if not ts:
        return False
    return from_dt <= ts <= to_dt


def _validate_asset_access(asset_id: str, request: Request):
    """Returns (unit_id, error_response_or_None)."""
    unit_id = _get_asset_unit(asset_id)
    if not unit_id:
        return None, error_response(404, "ASSET_NOT_FOUND", f"Asset '{asset_id}' does not exist.", request)
    if not check_asset_access(unit_id, request):
        return None, error_response(403, "ACCESS_DENIED", f"No access to unit '{unit_id}'.", request)
    return unit_id, None


# ---------------------------------------------------------------------------
# GET /api/v1/alarms/search
# ---------------------------------------------------------------------------
@router.get("/search")
async def search_alarms(
    request: Request,
    site_id: str = Query(...),
    from_: str = Query(None, alias="from"),
    to: str = Query(None),
    severity: str = Query("all", pattern="^(warning|critical|all)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    from typing import Optional
    # Filter assets belonging to this site
    site_assets = [a for a in ASSETS_LIST if a.get("site_id") == site_id]

    results = []
    # If time parameters are given, search history; otherwise active alarms
    use_history = from_ is not None and to is not None

    for asset in site_assets:
        aid = asset["asset_id"]
        uid = asset["unit_id"]
        if not check_asset_access(uid, request):
            continue

        if use_history:
            from_dt = _parse_dt(from_)
            to_dt = _parse_dt(to)
            if from_dt and to_dt:
                asset_history = ALARM_DATA["history"].get(aid, [])
                results.extend([a for a in asset_history if _in_range(a["triggered_at"], from_dt, to_dt)])
        else:
            asset_active = ALARM_DATA["active_alarms"].get(aid, [])
            results.extend(asset_active)

    if severity != "all":
        results = [a for a in results if a.get("severity") == severity]

    # Sort results descending by triggered_at
    results.sort(key=lambda x: x.get("triggered_at", ""), reverse=True)

    return paginate(results, page, page_size)


# ---------------------------------------------------------------------------
# GET /api/v1/alarms/active
# ---------------------------------------------------------------------------
@router.get("/active")
async def get_active_alarms(
    request: Request,
    asset_id: str = Query(...),
    severity: str = Query("all", pattern="^(warning|critical|all)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    _, err = _validate_asset_access(asset_id, request)
    if err:
        return err

    alarms = ALARM_DATA["active_alarms"].get(asset_id, [])

    if severity != "all":
        alarms = [a for a in alarms if a["severity"] == severity]

    return paginate(alarms, page, page_size)


# ---------------------------------------------------------------------------
# GET /api/v1/alarms/history
# ---------------------------------------------------------------------------
@router.get("/history")
async def get_alarm_history(
    request: Request,
    asset_id: str = Query(...),
    from_: str = Query(..., alias="from"),
    to: str = Query(...),
    severity: str = Query("all", pattern="^(warning|critical|all)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    _, err = _validate_asset_access(asset_id, request)
    if err:
        return err

    from_dt = _parse_dt(from_)
    to_dt = _parse_dt(to)

    if not from_dt or not to_dt:
        return error_response(400, "INVALID_REQUEST", "Invalid 'from' or 'to' timestamp format. Use ISO 8601 UTC.", request)

    if from_dt > to_dt:
        return error_response(400, "INVALID_TIME_RANGE", "'from' timestamp must be before 'to' timestamp.", request,
                              details={"from": from_, "to": to})

    alarms = ALARM_DATA["history"].get(asset_id, [])
    filtered = [a for a in alarms if _in_range(a["triggered_at"], from_dt, to_dt)]

    if severity != "all":
        filtered = [a for a in filtered if a["severity"] == severity]

    return paginate(filtered, page, page_size)


# ---------------------------------------------------------------------------
# GET /api/v1/alarms/trips
# ---------------------------------------------------------------------------
@router.get("/trips")
async def get_trip_events(
    request: Request,
    asset_id: str = Query(...),
    from_: str = Query(..., alias="from"),
    to: str = Query(...),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    _, err = _validate_asset_access(asset_id, request)
    if err:
        return err

    from_dt = _parse_dt(from_)
    to_dt = _parse_dt(to)

    if not from_dt or not to_dt:
        return error_response(400, "INVALID_REQUEST", "Invalid timestamp format.", request)
    if from_dt > to_dt:
        return error_response(400, "INVALID_TIME_RANGE", "'from' must be before 'to'.", request)

    trips = ALARM_DATA["trips"].get(asset_id, [])
    filtered = [t for t in trips if _in_range(t["triggered_at"], from_dt, to_dt)]

    return paginate(filtered, page, page_size)


# ---------------------------------------------------------------------------
# GET /api/v1/alarms/limits
# ---------------------------------------------------------------------------
@router.get("/limits")
async def get_alarm_limits(
    request: Request,
    asset_id: str = Query(...),
):
    _, err = _validate_asset_access(asset_id, request)
    if err:
        return err

    limits = ALARM_DATA["limits"].get(asset_id)
    if limits is None:
        return error_response(404, "RESOURCE_NOT_FOUND", f"No alarm limits found for asset '{asset_id}'.", request)

    return {"data": limits}


# ---------------------------------------------------------------------------
# GET /api/v1/alarms/sequence
# ---------------------------------------------------------------------------
@router.get("/sequence")
async def get_alarm_sequence(
    request: Request,
    asset_id: str = Query(...),
    from_: str = Query(..., alias="from"),
    to: str = Query(...),
    window_seconds: int = Query(300, ge=60, le=3600),
):
    _, err = _validate_asset_access(asset_id, request)
    if err:
        return err

    seq_data = ALARM_DATA["sequences"].get(asset_id)
    if not seq_data:
        return {
            "reference_event": None,
            "sequence": [],
            "note": f"No trip sequences found for asset '{asset_id}' in the requested window.",
        }

    return seq_data
