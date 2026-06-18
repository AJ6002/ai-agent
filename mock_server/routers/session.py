"""
Session API Router — ADVAIT Mock Server
Endpoints:
  GET /api/v1/session/context                        - Get user context from token
  GET /api/v1/session/conversation/{conversation_id} - Get conversation history
"""

import json
from pathlib import Path
from fastapi import APIRouter, Request
from datetime import datetime, timezone

from mock_server.models.errors import error_response

router = APIRouter(prefix="/api/v1/session", tags=["Session"])

DATA_PATH = Path(__file__).parent.parent / "data" / "sessions.json"
with open(DATA_PATH, "r", encoding="utf-8") as f:
    SESSION_DATA = json.load(f)

CONVERSATIONS: dict = SESSION_DATA["conversations"]


# ---------------------------------------------------------------------------
# GET /api/v1/session/context
# ---------------------------------------------------------------------------
@router.get("/context")
async def get_session_context(request: Request):
    """Return the authenticated user's full session context."""
    user = getattr(request.state, "user", None)
    if not user:
        return error_response(401, "UNAUTHORIZED", "No valid session found.", request)

    return {
        **user,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }


# ---------------------------------------------------------------------------
# GET /api/v1/session/conversation/{conversation_id}
# ---------------------------------------------------------------------------
@router.get("/conversation/{conversation_id}")
async def get_conversation(request: Request, conversation_id: str):
    """Return conversation history and last known asset/intent context."""
    conv = CONVERSATIONS.get(conversation_id)

    if not conv:
        # Return empty conversation — not a 404, this is valid for new conversations
        return {
            "conversation_id": conversation_id,
            "session_id": getattr(request.state, "user", {}).get("session_id"),
            "active_asset_id": None,
            "last_intent": None,
            "turn_count": 0,
            "last_message_at": None,
            "recent_messages": [],
        }

    return conv


# ---------------------------------------------------------------------------
# PATCH /api/v1/session/conversation/{conversation_id}
# ---------------------------------------------------------------------------
@router.patch("/conversation/{conversation_id}")
async def update_conversation(request: Request, conversation_id: str):
    """
    Update the in-memory conversation record with the latest resolved asset and intent.
    Used by the pipeline's Step 11b writeback to enable multi-turn context carryover.
    """
    body = await request.json()
    active_asset_id = body.get("active_asset_id")
    last_intent = body.get("last_intent")

    if conversation_id not in CONVERSATIONS:
        # Upsert: create a new entry if this is a fresh conversation
        CONVERSATIONS[conversation_id] = {
            "conversation_id": conversation_id,
            "session_id": getattr(request.state, "user", {}).get("session_id"),
            "active_asset_id": active_asset_id,
            "last_intent": last_intent,
            "turn_count": 1,
            "last_message_at": datetime.now(timezone.utc).isoformat(),
            "recent_messages": [],
        }
    else:
        # Update existing entry
        if active_asset_id is not None:
            CONVERSATIONS[conversation_id]["active_asset_id"] = active_asset_id
        if last_intent is not None:
            CONVERSATIONS[conversation_id]["last_intent"] = last_intent
        CONVERSATIONS[conversation_id]["turn_count"] = CONVERSATIONS[conversation_id].get("turn_count", 0) + 1
        CONVERSATIONS[conversation_id]["last_message_at"] = datetime.now(timezone.utc).isoformat()

    return {"status": "updated", "conversation_id": conversation_id}

