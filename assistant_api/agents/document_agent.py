import httpx
from datetime import datetime, timezone
from typing import Dict, Any, List
from assistant_api.config import MOCK_SERVER_URL
from assistant_api.agents.base_agent import BaseAgent
from assistant_api.agents.schemas import DocumentEvidence, DocumentItem

class DocumentAgent(BaseAgent):
    def __init__(self):
        super().__init__("document_agent")

    @classmethod
    def build_payload(cls, state: dict) -> dict:
        entities = state.get("resolved_entities") or {}
        return {
            "asset_id": entities.get("asset_id") or state.get("asset_id"),
            "asset_ids": entities.get("asset_ids") or state.get("asset_ids") or [],
            "token": state.get("token"),
            "query": entities.get("query_text") or entities.get("query") or state.get("query_text") or "maintenance procedure",
            "top_k": 3
        }

    async def _execute_single_asset(self, client: httpx.AsyncClient, asset_id: str, headers: dict, query: str, top_k: int, retrieved_at: str) -> List[DocumentItem]:
        payload = {
            "query": query,
            "asset_id": asset_id if asset_id and asset_id != "None" else None,
            "top_k": top_k
        }
        url = f"{MOCK_SERVER_URL}/api/v1/documents/search"
        resp = await client.post(url, json=payload, headers=headers)
        items = []
        if resp.status_code == 200:
            raw_data = resp.json()
            data_obj = raw_data.get("data", raw_data) if isinstance(raw_data, dict) else {}
            results_list = data_obj.get("results", [])
            for idx, r in enumerate(results_list):
                scopes = r.get("asset_scope") or []
                chunk_id = r.get("chunk_id") or r.get("document_id") or f"DOC-CHUNK-{idx:03d}"
                items.append(DocumentItem(
                    text=r.get("text") or r.get("content") or "",
                    source=r.get("document_title") or r.get("document_name") or r.get("source") or "SOP manual",
                    page=r.get("page") or r.get("page_number") or 1,
                    asset_id=asset_id,
                    asset_ids=[asset_id] if asset_id else list(scopes) if scopes else None,
                    source_id=chunk_id,
                    source_type="document_api",
                    retrieved_at=retrieved_at
                ))
        return items

    async def _execute(self, params: dict) -> Dict[str, Any]:
        asset_id = params.get("asset_id")
        asset_ids = params.get("asset_ids") or []
        token = params.get("token")
        query = params.get("query") or "maintenance procedure"
        top_k = params.get("top_k", 3)

        if not token:
            raise ValueError("Missing 'token' parameter.")

        headers = {"Authorization": f"Bearer {token}"}
        retrieved_at = datetime.now(timezone.utc).isoformat()
        all_items = []

        import asyncio
        async with httpx.AsyncClient(timeout=5.0) as client:
            if asset_ids:
                tasks = [self._execute_single_asset(client, aid, headers, query, top_k, retrieved_at) for aid in asset_ids]
                results = await asyncio.gather(*tasks)
                for res in results:
                    all_items.extend(res)
            else:
                res = await self._execute_single_asset(client, asset_id, headers, query, top_k, retrieved_at)
                all_items.extend(res)

        # Deduplicate documents by chunk_id/source_id
        seen_docs = set()
        unique_items = []
        for item in all_items:
            if item.source_id not in seen_docs:
                seen_docs.add(item.source_id)
                unique_items.append(item)

        evidence = DocumentEvidence(documents=unique_items)
        return evidence.model_dump()
