import httpx
from assistant_api.config import MOCK_SERVER_URL

async def resolve_session(token: str) -> dict:
    """
    Step 5a: Session Resolver
    Retrieves user profile, role, site context, authorized units, and capability permissions.
    """
    url = f"{MOCK_SERVER_URL}/api/v1/session/context"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(url, headers={"Authorization": f"Bearer {token}"})
            if response.status_code == 200:
                return response.json()
            else:
                return {"error": "session_resolve_failed", "status_code": response.status_code}
    except Exception as e:
        return {"error": "mock_server_unreachable", "detail": f"Cannot connect to {MOCK_SERVER_URL}: {str(e)}"}

async def resolve_conversation(conversation_id: str, token: str) -> dict:
    """
    Step 5b: Conversation Context Resolver
    Retrieves previous message history and last known active asset.
    """
    url = f"{MOCK_SERVER_URL}/api/v1/session/conversation/{conversation_id}"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(url, headers={"Authorization": f"Bearer {token}"})
            if response.status_code == 200:
                return response.json()
            else:
                return {"error": "conversation_resolve_failed", "status_code": response.status_code}
    except Exception as e:
        return {"error": "mock_server_unreachable", "detail": f"Cannot connect to {MOCK_SERVER_URL}: {str(e)}"}

async def update_conversation(conversation_id: str, token: str, active_asset_id: str, last_intent: str) -> None:
    """
    Step 11b: Conversation Context Writer
    Writes the resolved asset and intent back to the mock server's in-memory conversation
    store so subsequent turns can retrieve it for context carryover (multi-turn support).
    """
    url = f"{MOCK_SERVER_URL}/api/v1/session/conversation/{conversation_id}"
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            await client.patch(
                url,
                headers={"Authorization": f"Bearer {token}"},
                json={"active_asset_id": active_asset_id, "last_intent": last_intent},
            )
    except Exception:
        # Non-critical — silently fail if mock server doesn't support PATCH
        pass

