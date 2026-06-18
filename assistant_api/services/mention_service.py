import httpx
import logging
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional

from assistant_api.config import MOCK_SERVER_URL, SERVICE_NAME
from assistant_api.services.cache import TTLCache

logger = logging.getLogger(SERVICE_NAME)

class MentionService:
    """
    Service layer coordinating asset auto-complete mention queries.
    Implements TTL caching and structured audit logging.
    """
    def __init__(self):
        self.cache = TTLCache(ttl_seconds=30.0)

    async def search_assets(self, token: str, query: str, user_id: str, role: str) -> List[Dict[str, Any]]:
        query_stripped = query.strip().lower()
        
        # 1. Check in-memory cache
        cache_key = (token, query_stripped)
        cached_value = self.cache.get(cache_key)
        if cached_value is not None:
            # Audit log for cached access
            logger.info(
                "AUDIT_LOG | user=%s | role=%s | action=asset_search | query=%s | source=cache | status=success",
                user_id, role, query_stripped
            )
            return cached_value

        # 2. Query Mock API
        url = f"{MOCK_SERVER_URL}/api/v1/assets/search"
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(
                    url,
                    params={"q": query_stripped},
                    headers={"Authorization": f"Bearer {token}"}
                )
                
                if resp.status_code != 200:
                    logger.warning(
                        "AUDIT_LOG | user=%s | role=%s | action=asset_search | query=%s | source=api | status=failed | code=%d",
                        user_id, role, query_stripped, resp.status_code
                    )
                    return []
                
                # Mock server '/search' endpoint automatically filters by authorized_units
                raw_items = resp.json().get("data", [])
                
                # 3. Transform to standard mention context payload
                results = []
                for item in raw_items:
                    results.append({
                        "label": f"@{item['asset_name']}",
                        "asset_id": item["asset_id"],
                        "asset_name": item["asset_name"],
                        "asset_type": item["asset_type"],
                        "unit_id": item["unit_id"],
                        "site_id": item["site_id"],
                    })
                
                # Cache results
                self.cache.set(cache_key, results)
                
                logger.info(
                    "AUDIT_LOG | user=%s | role=%s | action=asset_search | query=%s | source=api | status=success | count=%d",
                    user_id, role, query_stripped, len(results)
                )
                return results
                
        except Exception as e:
            logger.error(
                "AUDIT_LOG | user=%s | role=%s | action=asset_search | query=%s | source=api | status=error | detail=mock_server_unreachable | error=%s",
                user_id, role, query_stripped, str(e)
            )
            return []
