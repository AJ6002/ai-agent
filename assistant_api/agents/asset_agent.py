import httpx
from typing import Dict, Any
from assistant_api.config import MOCK_SERVER_URL
from assistant_api.agents.base_agent import BaseAgent
from assistant_api.agents.schemas import AssetEvidence

class AssetAgent(BaseAgent):
    def __init__(self):
        super().__init__("asset_agent")

    @classmethod
    def build_payload(cls, state: dict) -> dict:
        entities = state.get("resolved_entities") or {}
        return {
            "asset_id": entities.get("asset_id") or state.get("asset_id"),
            "token": state.get("token"),
            "scope": entities.get("scope") or "PLANT",
            "asset_type": entities.get("asset_type"),
            "filters": entities.get("filters") or []
        }

    async def _execute(self, params: dict) -> Dict[str, Any]:
        asset_id = params.get("asset_id")
        token = params.get("token")
        scope = params.get("scope") or "PLANT"
        asset_type = params.get("asset_type")
        filters = params.get("filters") or []

        if not token:
            raise ValueError("Missing 'token' parameter.")

        headers = {"Authorization": f"Bearer {token}"}

        async with httpx.AsyncClient(timeout=5.0) as client:
            if asset_id and asset_id != "None" and scope != "PLANT":
                # Single-asset lookup
                url = f"{MOCK_SERVER_URL}/api/v1/assets/{asset_id}"
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    evidence = AssetEvidence(
                        assets=[{
                            "asset_id": data.get("asset_id"),
                            "asset_name": data.get("asset_name"),
                            "status": data.get("status"),
                            "metadata": data
                        }],
                        metadata=data
                    )
                    return evidence.model_dump()
                elif resp.status_code == 404:
                    raise ValueError(f"Asset '{asset_id}' not found.")
                else:
                    raise RuntimeError(f"Failed to fetch asset details. Status: {resp.status_code}, Error: {resp.text}")
            else:
                # Plant-scope / Fleet-scope query contract with filters
                url = f"{MOCK_SERVER_URL}/api/v1/assets/search"
                url_params = {"q": ""}
                if asset_type:
                    url_params["asset_type"] = asset_type
                    
                resp = await client.get(url, params=url_params, headers=headers)
                if resp.status_code == 200:
                    items = resp.json().get("data", [])
                    evidence = AssetEvidence(
                        assets=[{
                            "asset_id": item.get("asset_id"),
                            "asset_name": item.get("asset_name"),
                            "status": item.get("status"),
                            "metadata": item
                        } for item in items],
                        metadata={"total_assets": len(items)}
                    )
                    return evidence.model_dump()
                else:
                    raise RuntimeError(f"Failed to fetch assets. Status: {resp.status_code}, Error: {resp.text}")
