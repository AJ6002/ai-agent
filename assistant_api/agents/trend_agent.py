import httpx
from datetime import datetime, timezone
from typing import Dict, Any, List
from assistant_api.config import MOCK_SERVER_URL
from assistant_api.agents.base_agent import BaseAgent
from assistant_api.agents.schemas import TrendEvidence, TrendStats

class TrendAgent(BaseAgent):
    def __init__(self):
        super().__init__("trend_agent")

    @classmethod
    def build_payload(cls, state: dict) -> dict:
        entities = state.get("resolved_entities") or {}
        time_range = entities.get("time_range") or state.get("time_range") or {}
        return {
            "asset_id": entities.get("asset_id") or state.get("asset_id"),
            "asset_ids": entities.get("asset_ids") or state.get("asset_ids") or [],
            "token": state.get("token"),
            "scope": entities.get("scope") or "PLANT",
            "asset_type": entities.get("asset_type"),
            "tag_ids": state.get("resolved_tags") or [],
            "from": time_range.get("from"),
            "to": time_range.get("to"),
            "interval": "5m"
        }

    async def _execute(self, params: dict) -> Dict[str, Any]:
        asset_id = params.get("asset_id")
        asset_ids = params.get("asset_ids") or []
        token = params.get("token")
        scope = params.get("scope") or "PLANT"
        asset_type = params.get("asset_type")
        tag_ids = params.get("tag_ids") or []
        from_ts = params.get("from")
        to_ts = params.get("to")
        interval = params.get("interval", "5m")

        if not token:
            raise ValueError("Missing 'token' parameter.")

        headers = {"Authorization": f"Bearer {token}"}
        retrieved_at = datetime.now(timezone.utc).isoformat()

        async def fetch_trends_for_asset(aid: str, tags: List[str]) -> Dict[str, TrendStats]:
            payload = {
                "asset_id": aid,
                "tag_ids": tags,
                "from": from_ts,
                "to": to_ts,
                "interval": interval
            }
            url = f"{MOCK_SERVER_URL}/api/v1/historian/trends"
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(url, json=payload, headers=headers)
                if resp.status_code == 200:
                    raw_data = resp.json()
                    data_obj = raw_data.get("data", raw_data) if isinstance(raw_data, dict) else {}
                    series_list = data_obj.get("series", [])
                    asset_trends = {}
                    for s in series_list:
                        vals = s.get("values", [])
                        tag_id = s.get("tag_id")
                        if tag_id and vals:
                            valid_vals = [float(v) for v in vals if v is not None]
                            raw_ts = s.get("timestamps", [])
                            if valid_vals:
                                asset_trends[tag_id] = TrendStats(
                                    max=max(valid_vals),
                                    min=min(valid_vals),
                                    avg=round(sum(valid_vals) / len(valid_vals), 2),
                                    unit=s.get("unit", "unknown"),
                                    asset_id=aid,
                                    timestamps=raw_ts,
                                    values=valid_vals,
                                    source_id=tag_id,
                                    source_type="historian_api",
                                    retrieved_at=retrieved_at
                                )
                    return asset_trends
                return {}

        trends_dict = {}
        import asyncio

        # If asset_ids is provided, resolve trends for each in parallel
        if asset_ids and scope != "PLANT":
            async with httpx.AsyncClient(timeout=5.0) as client:
                # 1. Fetch tags for each asset
                async def process_asset_trends(aid: str):
                    tags_url = f"{MOCK_SERVER_URL}/api/v1/historian/tags"
                    t_resp = await client.get(tags_url, params={"asset_id": aid}, headers=headers)
                    if t_resp.status_code == 200:
                        tags_list = [t["tag_id"] for t in t_resp.json().get("tags", [])]
                        if tags_list:
                            return await fetch_trends_for_asset(aid, tags_list)
                    return {}

                tasks = [process_asset_trends(aid) for aid in asset_ids]
                results = await asyncio.gather(*tasks)
                for res in results:
                    trends_dict.update(res)

        elif asset_id and asset_id != "None" and scope != "PLANT":
            # Single-asset path
            if tag_ids:
                trends_dict = await fetch_trends_for_asset(asset_id, tag_ids)
            else:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    tags_url = f"{MOCK_SERVER_URL}/api/v1/historian/tags"
                    t_resp = await client.get(tags_url, params={"asset_id": asset_id}, headers=headers)
                    if t_resp.status_code == 200:
                        tags_list = [t["tag_id"] for t in t_resp.json().get("tags", [])]
                        if tags_list:
                            trends_dict = await fetch_trends_for_asset(asset_id, tags_list)

        else:
            # Plant-scope / Fleet-scope path (no default/fallback!)
            # 1. Fetch matching assets from the search endpoint
            search_url = f"{MOCK_SERVER_URL}/api/v1/assets/search"
            url_params = {"q": ""}
            if asset_type:
                url_params["asset_type"] = asset_type
                
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(search_url, params=url_params, headers=headers)
                if resp.status_code == 200:
                    assets_list = resp.json().get("data", [])
                    # 2. For each asset, fetch its tags and retrieve trends
                    for asset in assets_list:
                        aid = asset["asset_id"]
                        tags_url = f"{MOCK_SERVER_URL}/api/v1/historian/tags"
                        t_resp = await client.get(tags_url, params={"asset_id": aid}, headers=headers)
                        if t_resp.status_code == 200:
                            tags_list = [t["tag_id"] for t in t_resp.json().get("tags", [])]
                            if tags_list:
                                asset_trends = await fetch_trends_for_asset(aid, tags_list)
                                trends_dict.update(asset_trends)

        evidence = TrendEvidence(trends=trends_dict)
        return evidence.model_dump()
