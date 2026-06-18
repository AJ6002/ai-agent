import httpx
import asyncio
from datetime import datetime, timezone
from typing import Dict, Any, List
from assistant_api.config import MOCK_SERVER_URL
from assistant_api.agents.base_agent import BaseAgent
from assistant_api.agents.schemas import MaintenanceEvidence, WorkOrderItem

class MaintenanceAgent(BaseAgent):
    def __init__(self):
        super().__init__("maintenance_agent")

    @classmethod
    def build_payload(cls, state: dict) -> dict:
        entities = state.get("resolved_entities") or {}
        return {
            "asset_id": entities.get("asset_id") or state.get("asset_id"),
            "asset_ids": entities.get("asset_ids") or state.get("asset_ids") or [],
            "token": state.get("token"),
            "site_id": state.get("site_id") or "SITE-PLANTA"
        }

    async def _execute_single_asset(self, client: httpx.AsyncClient, asset_id: str, headers: dict, retrieved_at: str) -> List[WorkOrderItem]:
        items = []
        # 1. Fetch historical closed work orders
        history_url = f"{MOCK_SERVER_URL}/api/v1/maintenance/{asset_id}/history"
        try:
            resp = await client.get(history_url, headers=headers)
            if resp.status_code == 200:
                raw_data = resp.json()
                wo_list = raw_data if isinstance(raw_data, list) else raw_data.get("data", [])
                for w in wo_list:
                    items.append(WorkOrderItem(
                        wo_id=w["wo_id"],
                        asset_id=w["asset_id"],
                        type=w["type"],
                        status=w["status"],
                        description=w.get("description"),
                        priority=w.get("priority"),
                        created_at=w.get("created_at"),
                        completed_at=w.get("completed_at"),
                        assigned_to=w.get("assigned_to"),
                        cost_usd=float(w["cost_usd"]) if w.get("cost_usd") is not None else None,
                        source_id=w["wo_id"],
                        source_type="maintenance_api",
                        retrieved_at=retrieved_at
                    ))
        except Exception as e:
            import logging
            logging.getLogger("advait_maintenance_agent").error(f"Failed to fetch maintenance history for {asset_id}: {str(e)}")

        # 2. Fetch planned and overdue work orders
        schedule_url = f"{MOCK_SERVER_URL}/api/v1/maintenance/{asset_id}/schedule"
        try:
            resp = await client.get(schedule_url, headers=headers)
            if resp.status_code == 200:
                schedule = resp.json()
                # in_progress
                in_progress = schedule.get("in_progress", [])
                for w in in_progress:
                    items.append(WorkOrderItem(
                        wo_id=w["wo_id"],
                        asset_id=w["asset_id"],
                        type=w["type"],
                        status=w["status"],
                        description=w.get("description"),
                        priority=w.get("priority"),
                        created_at=w.get("created_at"),
                        completed_at=w.get("completed_at"),
                        assigned_to=w.get("assigned_to"),
                        cost_usd=float(w["cost_usd"]) if w.get("cost_usd") is not None else None,
                        source_id=w["wo_id"],
                        source_type="maintenance_api",
                        retrieved_at=retrieved_at
                    ))
                # planned / overdue
                planned = schedule.get("planned", [])
                for w in planned:
                    items.append(WorkOrderItem(
                        wo_id=w["wo_id"],
                        asset_id=asset_id,
                        type=w["type"],
                        status=w["status"],
                        description=w.get("description"),
                        scheduled_date=w.get("scheduled_date"),
                        overdue=w.get("overdue", False),
                        source_id=w["wo_id"],
                        source_type="maintenance_api",
                        retrieved_at=retrieved_at
                    ))
        except Exception as e:
            import logging
            logging.getLogger("advait_maintenance_agent").error(f"Failed to fetch maintenance schedule for {asset_id}: {str(e)}")

        return items

    async def _execute(self, params: dict) -> Dict[str, Any]:
        asset_id = params.get("asset_id")
        asset_ids = params.get("asset_ids") or []
        token = params.get("token")
        site_id = params.get("site_id") or "SITE-PLANTA"

        if not token:
            raise ValueError("Missing 'token' parameter.")

        headers = {"Authorization": f"Bearer {token}"}
        retrieved_at = datetime.now(timezone.utc).isoformat()
        all_items = []

        async with httpx.AsyncClient(timeout=5.0) as client:
            if asset_ids:
                # Multi-asset parallel fetch
                tasks = [self._execute_single_asset(client, aid, headers, retrieved_at) for aid in asset_ids]
                results = await asyncio.gather(*tasks)
                for res in results:
                    all_items.extend(res)
            elif asset_id and asset_id != "None":
                # Single-asset fetch
                res = await self._execute_single_asset(client, asset_id, headers, retrieved_at)
                all_items.extend(res)
            else:
                # Plant scope search
                url = f"{MOCK_SERVER_URL}/api/v1/maintenance/work-orders"
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    raw_data = resp.json()
                    wo_list = raw_data if isinstance(raw_data, list) else raw_data.get("data", [])
                    for w in wo_list:
                        all_items.append(WorkOrderItem(
                            wo_id=w["wo_id"],
                            asset_id=w["asset_id"],
                            type=w["type"],
                            status=w["status"],
                            description=w.get("description"),
                            priority=w.get("priority"),
                            created_at=w.get("created_at"),
                            completed_at=w.get("completed_at"),
                            assigned_to=w.get("assigned_to"),
                            cost_usd=float(w["cost_usd"]) if w.get("cost_usd") is not None else None,
                            source_id=w["wo_id"],
                            source_type="maintenance_api",
                            retrieved_at=retrieved_at
                        ))
                else:
                    raise RuntimeError(f"Failed to search work orders. Status: {resp.status_code}")

        # Deduplicate work orders by wo_id to prevent duplicates across merged requests
        seen_wo = set()
        unique_items = []
        for item in all_items:
            if item.wo_id not in seen_wo:
                seen_wo.add(item.wo_id)
                unique_items.append(item)

        evidence = MaintenanceEvidence(work_orders=unique_items)
        return evidence.model_dump()
