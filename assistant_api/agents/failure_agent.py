import httpx
from datetime import datetime, timezone
from typing import Dict, Any, List
from assistant_api.config import MOCK_SERVER_URL
from assistant_api.agents.base_agent import BaseAgent
from assistant_api.agents.schemas import FailureEvidence, FailureItem

# Symptom keywords found in alarm descriptions mapped to failure mode keywords
SYMPTOM_TO_FAILURE_MAP = {
    "vibration": ["vibration", "bearing", "misalignment", "imbalance"],
    "temperature": ["temperature", "overheating", "thermal", "cooling"],
    "pressure": ["pressure", "leak", "seal", "lubrication"],
    "flow": ["flow", "blockage", "cavitation", "pump"],
    "current": ["current", "electrical", "motor", "winding"],
    "noise": ["noise", "bearing", "looseness", "resonance"],
}

class FailureAgent(BaseAgent):
    def __init__(self):
        super().__init__("failure_agent")

    @classmethod
    def build_payload(cls, state: dict) -> dict:
        entities = state.get("resolved_entities") or {}
        time_range = entities.get("time_range") or state.get("time_range") or {}
        return {
            "asset_id": entities.get("asset_id") or state.get("asset_id"),
            "asset_ids": entities.get("asset_ids") or state.get("asset_ids") or [],
            "token": state.get("token"),
            "query": entities.get("query_text") or entities.get("query") or state.get("query_text") or "",
            "asset_type": entities.get("asset_type"),
            "from": time_range.get("from"),
            "to": time_range.get("to"),
            "site_id": state.get("site_id") or "SITE-PLANTA"
        }

    def _extract_symptoms(self, alarms: List[dict]) -> set:
        """Extract symptom keywords from alarm descriptions to match against failure modes."""
        symptoms = set()
        for alarm in alarms:
            desc = (alarm.get("description") or alarm.get("message") or "").lower()
            for keyword in SYMPTOM_TO_FAILURE_MAP:
                if keyword in desc:
                    symptoms.add(keyword)
        return symptoms

    def _extract_symptoms_from_text(self, text: str) -> set:
        """Extract symptoms from the user's natural query text."""
        symptoms = set()
        if not text:
            return symptoms
        text_lower = text.lower()
        for keyword in SYMPTOM_TO_FAILURE_MAP:
            if keyword in text_lower:
                symptoms.add(keyword)
        return symptoms

    def _failure_matches_symptoms(self, failure_desc: str, symptoms: set) -> bool:
        """Check if a failure mode description matches any detected symptom."""
        if not symptoms:
            return True
        desc_lower = failure_desc.lower()
        for symptom in symptoms:
            related_terms = SYMPTOM_TO_FAILURE_MAP.get(symptom, [])
            for term in related_terms:
                if term in desc_lower:
                    return True
        return False

    async def _execute_single_asset(self, client: httpx.AsyncClient, asset_id: str, headers: dict, params: dict, retrieved_at: str, detected_symptoms: set) -> List[FailureItem]:
        items = []
        
        # 1. Fetch incidents
        incidents_url = f"{MOCK_SERVER_URL}/api/v1/incidents"
        inc_params = {}
        if asset_id and asset_id != "None":
            inc_params["asset_id"] = asset_id
        
        try:
            resp = await client.get(incidents_url, params=inc_params, headers=headers)
            if resp.status_code == 200:
                raw_data = resp.json()
                inc_list = raw_data if isinstance(raw_data, list) else raw_data.get("data", [])
                for inc in inc_list:
                    # Filter by time bounds if provided
                    inc_ts = inc.get("timestamp")
                    if inc_ts and params.get("from") and params.get("to"):
                        if not (params["from"] <= inc_ts <= params["to"]):
                            continue
                            
                    # Filter by SOP followed if mentioned in query
                    query_lower = (params.get("query") or "").lower()
                    if "sop was followed" in query_lower or "sop followed" in query_lower:
                        if not inc.get("sop_followed"):
                            continue
                    elif "sop deviation" in query_lower or "sop not followed" in query_lower:
                        if inc.get("sop_followed"):
                            continue
                            
                    items.append(FailureItem(
                        failure_id=inc["incident_id"],
                        timestamp=inc["timestamp"],
                        description=f"{inc['title']} - Root Cause: {inc['root_cause']}. Contributing: {', '.join(inc.get('contributing_factors', []))}",
                        component=inc.get("type", "Asset"),
                        maintenance_status=inc.get("sop_outcome") or f"SOP Followed: {inc.get('sop_followed')}",
                        asset_id=inc["asset_id"],
                        source_id=inc["incident_id"],
                        source_type="incidents_api",
                        retrieved_at=retrieved_at
                    ))
        except Exception as e:
            import logging
            logging.getLogger("advait_failure_agent").error(f"Failed to fetch incidents for {asset_id}: {e}")

        # 2. Fetch failure modes catalog with symptom filtering
        fm_url = f"{MOCK_SERVER_URL}/api/v1/failure-modes"
        fm_params = {}
        if asset_id and asset_id != "None":
            fm_params["asset_id"] = asset_id
        if params.get("asset_type"):
            fm_params["asset_type"] = params["asset_type"]
            
        aligned_ts = retrieved_at
        alarm_url = f"{MOCK_SERVER_URL}/api/v1/alarms/active"
        if params.get("from") and params.get("to"):
            alarm_url = f"{MOCK_SERVER_URL}/api/v1/alarms/history"
            alarm_params = {"asset_id": asset_id, "from": params["from"], "to": params["to"]}
        else:
            alarm_params = {"asset_id": asset_id}
            
        try:
            alarm_resp = await client.get(alarm_url, params=alarm_params, headers=headers)
            if alarm_resp.status_code == 200:
                alarm_data = alarm_resp.json()
                alarm_list = alarm_data if isinstance(alarm_data, list) else alarm_data.get("data", [])
                for alarm in alarm_list:
                    desc = (alarm.get("description") or alarm.get("message") or "").lower()
                    for keyword in SYMPTOM_TO_FAILURE_MAP:
                        if keyword in desc:
                            detected_symptoms.add(keyword)
                    ts = alarm.get("triggered_at") or alarm.get("timestamp") or alarm.get("triggered_time")
                    if ts and aligned_ts == retrieved_at:
                        aligned_ts = ts
        except Exception:
            pass

        try:
            fm_resp = await client.get(fm_url, params=fm_params, headers=headers)
            if fm_resp.status_code == 200:
                fm_data = fm_resp.json()
                failures_list = fm_data.get("data", [])
                for idx, f in enumerate(failures_list):
                    failure_desc = f.get("failure_mode") or "Unknown failure mode"
                    query_lower = (params.get("query") or "").lower()
                    is_fmea_query = any(kw in query_lower for kw in ["fmea", "failure mode", "failure modes", "catalog", "symptom"])
                    
                    if not is_fmea_query and detected_symptoms:
                        if not self._failure_matches_symptoms(failure_desc, detected_symptoms):
                            continue
                    elif not is_fmea_query and not detected_symptoms:
                        # Skip catalog dump
                        continue
                        
                    items.append(FailureItem(
                        failure_id=f.get("fm_id") or f"FM-MOCK-{idx}",
                        timestamp=aligned_ts,
                        description=failure_desc,
                        component=f.get("asset_type") or "Asset",
                        maintenance_status="RESOLVED",
                        asset_id=asset_id,
                        source_id=f.get("fm_id") or f"FM-MOCK-{idx}",
                        source_type="failure_modes_api",
                        retrieved_at=retrieved_at
                    ))
        except Exception as e:
            import logging
            logging.getLogger("advait_failure_agent").error(f"Failed to fetch failure modes for {asset_id}: {e}")

        return items

    async def _execute(self, params: dict) -> Dict[str, Any]:
        asset_id = params.get("asset_id")
        asset_ids = params.get("asset_ids") or []
        token = params.get("token")
        query_text = params.get("query") or ""
        retrieved_at = datetime.now(timezone.utc).isoformat()

        if not token:
            raise ValueError("Missing 'token' parameter.")

        headers = {"Authorization": f"Bearer {token}"}
        query_symptoms = self._extract_symptoms_from_text(query_text)
        all_items = []

        import asyncio
        async with httpx.AsyncClient(timeout=5.0) as client:
            if asset_ids:
                tasks = [self._execute_single_asset(client, aid, headers, params, retrieved_at, set(query_symptoms)) for aid in asset_ids]
                results = await asyncio.gather(*tasks)
                for res in results:
                    all_items.extend(res)
            elif asset_id and asset_id != "None":
                res = await self._execute_single_asset(client, asset_id, headers, params, retrieved_at, set(query_symptoms))
                all_items.extend(res)
            else:
                # Plant scope resolution
                # 1. Fetch incidents
                try:
                    incidents_url = f"{MOCK_SERVER_URL}/api/v1/incidents"
                    resp = await client.get(incidents_url, headers=headers)
                    if resp.status_code == 200:
                        raw_data = resp.json()
                        inc_list = raw_data if isinstance(raw_data, list) else raw_data.get("data", [])
                        for inc in inc_list:
                            inc_ts = inc.get("timestamp")
                            if inc_ts and params.get("from") and params.get("to"):
                                if not (params["from"] <= inc_ts <= params["to"]):
                                    continue
                            query_lower = query_text.lower()
                            if "sop was followed" in query_lower or "sop followed" in query_lower:
                                if not inc.get("sop_followed"):
                                    continue
                            elif "sop deviation" in query_lower or "sop not followed" in query_lower:
                                if inc.get("sop_followed"):
                                    continue
                            all_items.append(FailureItem(
                                failure_id=inc["incident_id"],
                                timestamp=inc["timestamp"],
                                description=f"{inc['title']} - Root Cause: {inc['root_cause']}. Contributing: {', '.join(inc.get('contributing_factors', []))}",
                                component=inc.get("type", "Asset"),
                                maintenance_status=inc.get("sop_outcome") or f"SOP Followed: {inc.get('sop_followed')}",
                                asset_id=inc["asset_id"],
                                source_id=inc["incident_id"],
                                source_type="incidents_api",
                                retrieved_at=retrieved_at
                            ))
                except Exception as e:
                    import logging
                    logging.getLogger("advait_failure_agent").error(f"Failed to fetch plant-scope incidents: {e}")

                # 2. Fetch failure modes catalog
                try:
                    fm_url = f"{MOCK_SERVER_URL}/api/v1/failure-modes"
                    fm_params = {}
                    if params.get("asset_type"):
                        fm_params["asset_type"] = params["asset_type"]
                    resp = await client.get(fm_url, params=fm_params, headers=headers)
                    if resp.status_code == 200:
                        fm_data = resp.json()
                        failures_list = fm_data.get("data", [])
                        for idx, f in enumerate(failures_list):
                            failure_desc = f.get("failure_mode") or "Unknown failure mode"
                            query_lower = query_text.lower()
                            is_fmea_query = any(kw in query_lower for kw in ["fmea", "failure mode", "failure modes", "catalog", "symptom"])
                            if not is_fmea_query and query_symptoms:
                                if not self._failure_matches_symptoms(failure_desc, query_symptoms):
                                    continue
                            elif not is_fmea_query and not query_symptoms:
                                continue
                            all_items.append(FailureItem(
                                failure_id=f.get("fm_id") or f"FM-MOCK-{idx}",
                                timestamp=retrieved_at,
                                description=failure_desc,
                                component=f.get("asset_type") or "Asset",
                                maintenance_status="RESOLVED",
                                asset_id=None,
                                source_id=f.get("fm_id") or f"FM-MOCK-{idx}",
                                source_type="failure_modes_api",
                                retrieved_at=retrieved_at
                            ))
                except Exception as e:
                    import logging
                    logging.getLogger("advait_failure_agent").error(f"Failed to fetch plant-scope failure modes: {e}")

        # Deduplicate failures by failure_id
        seen_failures = set()
        unique_items = []
        for item in all_items:
            if item.failure_id not in seen_failures:
                seen_failures.add(item.failure_id)
                unique_items.append(item)

        evidence = FailureEvidence(failures=unique_items)
        return evidence.model_dump()
