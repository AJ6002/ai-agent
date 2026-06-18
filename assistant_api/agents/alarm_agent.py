import httpx
from datetime import datetime, timezone
from typing import Dict, Any, List
from assistant_api.config import MOCK_SERVER_URL
from assistant_api.agents.base_agent import BaseAgent
from assistant_api.agents.schemas import AlarmEvidence, AlarmItem

class AlarmAgent(BaseAgent):
    def __init__(self):
        super().__init__("alarm_agent")

    @classmethod
    def build_payload(cls, state: dict) -> dict:
        entities = state.get("resolved_entities") or {}
        time_range = entities.get("time_range") or state.get("time_range") or {}
        
        # Detect active query mode
        query_text = (state.get("message") or state.get("query_text") or "").lower()
        is_active_query = "active" in query_text
        
        return {
            "asset_id": entities.get("asset_id") or state.get("asset_id"),
            "asset_ids": entities.get("asset_ids") or state.get("asset_ids") or [],
            "token": state.get("token"),
            "from": None if is_active_query else time_range.get("from"),
            "to": None if is_active_query else time_range.get("to"),
            "alarm_mode": "active" if is_active_query else "history",
            "site_id": state.get("site_id") or "SITE-PLANTA"
        }

    async def _execute_single_asset(self, client: httpx.AsyncClient, asset_id: str, headers: dict, from_ts: str, to_ts: str, retrieved_at: str) -> List[AlarmItem]:
        if from_ts and to_ts:
            url = f"{MOCK_SERVER_URL}/api/v1/alarms/history"
            url_params = {"asset_id": asset_id, "from": from_ts, "to": to_ts}
        else:
            url = f"{MOCK_SERVER_URL}/api/v1/alarms/active"
            url_params = {"asset_id": asset_id}
        resp = await client.get(url, params=url_params, headers=headers)
        items = []
        if resp.status_code == 200:
            raw_data = resp.json()
            alarms_list = raw_data if isinstance(raw_data, list) else raw_data.get("data", [])
            for idx, a in enumerate(alarms_list):
                alarm_id = a.get("alarm_id") or a.get("id") or f"ALM-{idx:03d}"
                items.append(AlarmItem(
                    timestamp=a.get("triggered_at") or a.get("timestamp") or a.get("triggered_time") or "",
                    description=a.get("description") or a.get("message") or "",
                    severity=a.get("severity", "unknown"),
                    asset_id=a.get("asset_id"),
                    source_id=alarm_id,
                    source_type="alarm_api",
                    retrieved_at=retrieved_at
                ))
        return items

    async def _execute(self, params: dict) -> Dict[str, Any]:
        asset_id = params.get("asset_id")
        asset_ids = params.get("asset_ids") or []
        token = params.get("token")
        from_ts = params.get("from")
        to_ts = params.get("to")
        site_id = params.get("site_id") or "SITE-PLANTA"
        alarm_mode = params.get("alarm_mode") or "history"

        if alarm_mode == "active":
            from_ts = None
            to_ts = None

        if not token:
            raise ValueError("Missing 'token' parameter.")

        headers = {"Authorization": f"Bearer {token}"}
        retrieved_at = datetime.now(timezone.utc).isoformat()
        all_items = []
        scope = "ASSET"

        import asyncio
        async with httpx.AsyncClient(timeout=5.0) as client:
            if asset_ids:
                tasks = [self._execute_single_asset(client, aid, headers, from_ts, to_ts, retrieved_at) for aid in asset_ids]
                results = await asyncio.gather(*tasks)
                for res in results:
                    all_items.extend(res)
            elif asset_id and asset_id != "None":
                res = await self._execute_single_asset(client, asset_id, headers, from_ts, to_ts, retrieved_at)
                all_items.extend(res)
            else:
                # Plant-scope search path — fetch active/historical alarms across site
                url = f"{MOCK_SERVER_URL}/api/v1/alarms/search"
                url_params = {"site_id": site_id}
                if from_ts and to_ts:
                    url_params["from"] = from_ts
                    url_params["to"] = to_ts
                resp = await client.get(url, params=url_params, headers=headers)
                scope = "PLANT"

                if resp.status_code == 200:
                    raw_data = resp.json()
                    alarms_list = raw_data if isinstance(raw_data, list) else raw_data.get("data", [])
                    for idx, a in enumerate(alarms_list):
                        alarm_id = a.get("alarm_id") or a.get("id") or f"ALM-{idx:03d}"
                        all_items.append(AlarmItem(
                            timestamp=a.get("triggered_at") or a.get("timestamp") or a.get("triggered_time") or "",
                            description=a.get("description") or a.get("message") or "",
                            severity=a.get("severity", "unknown"),
                            asset_id=a.get("asset_id"),
                            source_id=alarm_id,
                            source_type="alarm_api",
                            retrieved_at=retrieved_at
                        ))
                else:
                    raise RuntimeError(f"Failed to fetch alarms. Status: {resp.status_code}, Error: {resp.text}")

        # Deduplicate alarms by source_id to prevent duplicates across merged requests
        seen_alarms = set()
        unique_items = []
        for item in all_items:
            if item.source_id not in seen_alarms:
                seen_alarms.add(item.source_id)
                unique_items.append(item)

        evidence = AlarmEvidence(alarms=unique_items, scope=scope)
        return evidence.model_dump()
