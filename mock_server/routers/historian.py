"""
Historian API Router — ADVAIT Mock Server
Endpoints:
  POST /api/v1/historian/trends  - Historical time-series data
  GET  /api/v1/historian/live    - Latest live tag values
  GET  /api/v1/historian/tags    - Tag catalog for an asset
"""

import json
import math
from pathlib import Path
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Request, Query
from pydantic import BaseModel

from mock_server.models.errors import error_response, check_asset_access

router = APIRouter(prefix="/api/v1/historian", tags=["Historian"])

DATA_PATH = Path(__file__).parent.parent / "data" / "historian.json"
ASSET_DATA_PATH = Path(__file__).parent.parent / "data" / "assets.json"

def _load_hist_data():
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _load_asset_store():
    with open(ASSET_DATA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _get_asset(asset_id: str) -> dict | None:
    asset_store = _load_asset_store()
    return next((a for a in asset_store["assets"] if a["asset_id"] == asset_id), None)


def _validate_asset_access(asset_id: str, request: Request):
    asset = _get_asset(asset_id)
    if not asset:
        return None, error_response(404, "ASSET_NOT_FOUND", f"Asset '{asset_id}' does not exist.", request)
    if not check_asset_access(asset["unit_id"], request):
        return None, error_response(403, "ACCESS_DENIED", f"No access to unit '{asset['unit_id']}'.", request)
    return asset, None


def _parse_dt(dt_str: str) -> datetime | None:
    try:
        return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    except Exception:
        return None


def _filter_series_by_time(series: dict, from_dt: datetime, to_dt: datetime) -> dict:
    """Filter timestamps/values/quality arrays to the requested time window."""
    filtered_ts, filtered_vals, filtered_qual = [], [], []
    for ts, val, qual in zip(series["timestamps"], series["values"], series["quality"]):
        dt = _parse_dt(ts)
        if dt and from_dt <= dt <= to_dt:
            filtered_ts.append(ts)
            filtered_vals.append(val)
            filtered_qual.append(qual)
    return {
        **series,
        "timestamps": filtered_ts,
        "values": filtered_vals,
        "quality": filtered_qual,
    }


def _interval_seconds(interval: str) -> int:
    """Convert interval string like '5m', '1h', '30m' to seconds."""
    interval = interval.strip().lower()
    if interval.endswith("h"):
        return int(interval[:-1]) * 3600
    if interval.endswith("m"):
        return int(interval[:-1]) * 60
    if interval.endswith("s"):
        return int(interval[:-1])
    return 300  # default 5m


def _get_tag_meta(asset_id: str, tag_id: str, hist_data: dict) -> dict | None:
    """Lookup the tag catalog entry to get physical range and unit."""
    for t in hist_data.get("tags", {}).get(asset_id, []):
        if t["tag_id"] == tag_id:
            return t
    return None


def _generate_synthetic_series(
    tag_id: str,
    tag_meta: dict,
    from_dt: datetime,
    to_dt: datetime,
    interval_secs: int,
    live_value: float | None = None,
) -> dict:
    """
    Generate a realistic, varying time-series for any tag over any time window.

    Strategy:
    - Use the tag's physical range (range_min, range_max) to bound values.
    - Operate in the lower 30-50% of the range for "normal" conditions.
    - Layer two sine waves with different periods + small noise (all deterministic
      from the tag_id hash so different tags get different shapes).
    - Optionally anchor the final point to the known live value.
    """
    seed = sum(ord(c) for c in tag_id)  # deterministic per tag
    r_min = float(tag_meta.get("range_min", 0))
    r_max = float(tag_meta.get("range_max", 100))
    unit = tag_meta.get("unit", "")

    # Normal operating band: 20–55 % of physical range
    band_lo = r_min + (r_max - r_min) * 0.20
    band_hi = r_min + (r_max - r_min) * 0.55
    band = band_hi - band_lo

    # Clamp interval so we don't produce thousands of points
    span_secs = (to_dt - from_dt).total_seconds()
    if span_secs <= 0:
        interval_secs = 300
    max_points = 60
    if span_secs / interval_secs > max_points:
        interval_secs = int(span_secs / max_points)

    timestamps = []
    values = []
    quality = []

    t = from_dt
    idx = 0
    while t <= to_dt:
        # Two overlapping sine waves, period proportional to span
        p1 = span_secs * 0.4
        p2 = span_secs * 0.15
        phase1 = (seed % 100) / 100.0 * 2 * math.pi
        phase2 = (seed % 37) / 37.0 * 2 * math.pi
        elapsed = (t - from_dt).total_seconds()

        wave = (
            0.55 * math.sin(2 * math.pi * elapsed / p1 + phase1)
            + 0.30 * math.sin(2 * math.pi * elapsed / p2 + phase2)
        )
        # Normalise wave from [-0.85, 0.85] → [0, 1]
        norm = (wave + 0.85) / 1.70
        val = round(band_lo + norm * band, 2)

        timestamps.append(t.strftime("%Y-%m-%dT%H:%M:%SZ"))
        values.append(val)
        quality.append("good")

        t += timedelta(seconds=interval_secs)
        idx += 1

    # Anchor last point to live value if available and plausible
    if live_value is not None and timestamps:
        lv = float(live_value)
        if band_lo - band * 0.5 <= lv <= band_hi + band * 0.5:
            values[-1] = round(lv, 2)

    return {
        "tag_id": tag_id,
        "description": tag_meta.get("description", tag_id),
        "unit": unit,
        "timestamps": timestamps,
        "values": values,
        "quality": quality,
        "_synthetic": True,
    }


# ---------------------------------------------------------------------------
# Request model for POST /historian/trends
# ---------------------------------------------------------------------------
class TrendRequest(BaseModel):
    asset_id: str
    tag_ids: list[str]
    from_: str = None
    to: str = None
    interval: str = "5m"
    aggregation: str = "avg"

    class Config:
        # Allow "from" as alias since it's a Python keyword
        populate_by_name = True

    @classmethod
    def model_validate_from_request(cls, data: dict):
        data["from_"] = data.pop("from", None)
        return cls(**data)


# ---------------------------------------------------------------------------
# POST /api/v1/historian/trends
# ---------------------------------------------------------------------------
@router.post("/trends")
async def get_trends(request: Request):
    body = await request.json()

    asset_id = body.get("asset_id")
    tag_ids: list = body.get("tag_ids", [])
    from_str = body.get("from")
    to_str = body.get("to")
    interval_str = body.get("interval", "5m")

    if not asset_id:
        return error_response(400, "INVALID_REQUEST", "Field 'asset_id' is required.", request)

    _, err = _validate_asset_access(asset_id, request)
    if err:
        return err

    from_dt = _parse_dt(from_str) if from_str else None
    to_dt = _parse_dt(to_str) if to_str else None

    if from_dt and to_dt and from_dt > to_dt:
        return error_response(400, "INVALID_TIME_RANGE", "'from' must be before 'to'.", request,
                              details={"from": from_str, "to": to_str})

    # Default window: last 24h if no range given
    now_utc = datetime.now(timezone.utc)
    if not from_dt:
        from_dt = now_utc - timedelta(hours=24)
    if not to_dt:
        to_dt = now_utc

    hist_data = _load_hist_data()
    interval_secs = _interval_seconds(interval_str)

    result_series = []
    for tag_id in tag_ids:
        # 1. Try to find a pre-built static trend window that overlaps the range
        matched = None
        for series in hist_data["trends"].values():
            if series["tag_id"] == tag_id:
                candidate = _filter_series_by_time(series, from_dt, to_dt)
                if len(candidate["timestamps"]) > 0:
                    matched = candidate
                    break

        if matched:
            result_series.append(matched)
            continue

        # 2. No static window matched — generate a realistic synthetic series.
        #    Pull tag metadata for physical range and units from the tag catalog.
        tag_meta = _get_tag_meta(asset_id, tag_id, hist_data)
        if tag_meta:
            # Also look up the last known live value to anchor the series end.
            live_value = None
            live_block = hist_data.get("live_values", {}).get(asset_id, {})
            for lv in live_block.get("values", []):
                if lv.get("tag_id") == tag_id:
                    live_value = lv.get("value")
                    break

            synthetic = _generate_synthetic_series(
                tag_id=tag_id,
                tag_meta=tag_meta,
                from_dt=from_dt,
                to_dt=to_dt,
                interval_secs=interval_secs,
                live_value=live_value,
            )
            result_series.append(synthetic)
        else:
            # Tag truly unknown — return empty with note
            result_series.append({
                "tag_id": tag_id,
                "description": f"Tag {tag_id}",
                "unit": "unknown",
                "timestamps": [],
                "values": [],
                "quality": [],
                "note": f"No tag catalog entry found for '{tag_id}' on asset '{asset_id}'.",
            })

    return {
        "asset_id": asset_id,
        "from": from_str,
        "to": to_str,
        "interval": interval_str,
        "series": result_series,
    }



# ---------------------------------------------------------------------------
# GET /api/v1/historian/live
# ---------------------------------------------------------------------------
@router.get("/live")
async def get_live_values(
    request: Request,
    asset_id: str = Query(...),
    tag_ids: str | None = Query(None, description="Comma-separated tag IDs"),
):
    _, err = _validate_asset_access(asset_id, request)
    if err:
        return err

    hist_data = _load_hist_data()
    live = hist_data["live_values"].get(asset_id)
    if not live:
        return error_response(404, "RESOURCE_NOT_FOUND", f"No live data available for asset '{asset_id}'.", request)

    values = live["values"]

    # Optional tag filter
    if tag_ids:
        requested = {t.strip() for t in tag_ids.split(",")}
        values = [v for v in values if v["tag_id"] in requested]

    return {
        "asset_id": asset_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "values": values,
    }


# ---------------------------------------------------------------------------
# GET /api/v1/historian/tags
# ---------------------------------------------------------------------------
@router.get("/tags")
async def get_tag_catalog(
    request: Request,
    asset_id: str = Query(...),
):
    _, err = _validate_asset_access(asset_id, request)
    if err:
        return err

    hist_data = _load_hist_data()
    tags = hist_data["tags"].get(asset_id)
    if not tags:
        return error_response(404, "RESOURCE_NOT_FOUND", f"No tag catalog found for asset '{asset_id}'.", request)

    return {"asset_id": asset_id, "tags": tags}
