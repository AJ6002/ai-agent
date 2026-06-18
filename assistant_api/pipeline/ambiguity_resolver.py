import httpx
import logging
import json
from typing import List, Optional, Dict, Any
from assistant_api.config import GEMINI_API_KEY, GEMINI_API_KEY_2, GEMINI_MODEL, SERVICE_NAME

logger = logging.getLogger(SERVICE_NAME)

async def resolve_ambiguity(
    query: str,
    candidates: List[Dict[str, Any]],
    conversation_history: Optional[List[Dict[str, Any]]] = None,
    current_page: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Layer 2: LLM Ambiguity Resolver.
    Resolves ambiguous references using conversation context and current page details.
    """
    # 1. Candidate Gating: If candidates > 10, return confidence = 0.0 immediately
    if len(candidates) > 10:
        logger.info("Candidate count %d > 10. Skipping Layer 2 LLM resolver.", len(candidates))
        return {"resolved_asset_id": None, "confidence": 0.0, "reason": "Too many candidates (>10)"}

    keys = [k for k in [GEMINI_API_KEY, GEMINI_API_KEY_2] if k]
    if not keys:
        logger.warning("No Gemini API keys configured. LLM ambiguity resolver unavailable.")
        return {"resolved_asset_id": None, "confidence": 0.0, "reason": "No Gemini API keys"}

    # Format conversation context
    history_lines = []
    if conversation_history:
        # Take last 5 turns
        recent = conversation_history[-5:]
        for msg in recent:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            history_lines.append(f"[{role}]: {content[:200]}")
    history_str = "\n".join(history_lines) if history_lines else "None"

    # Format candidates list
    candidates_str = "\n".join([
        f"- ID: {c.get('asset_id')}, Name: {c.get('asset_name')}"
        for c in candidates
    ])

    prompt = (
        "You are an ambiguity resolver for the ADVAIT industrial asset management platform.\n"
        "Your task is to identify which specific asset from the candidates list below the user is referring to.\n\n"
        f"User Query: \"{query}\"\n\n"
        f"Active Page: {current_page or 'Unknown'}\n\n"
        f"Last 5 conversation messages:\n{history_str}\n\n"
        f"Candidates List:\n{candidates_str}\n\n"
        "Instructions:\n"
        "1. Resolve pronouns (e.g., 'it', 'this compressor', 'that pump', 'them') or vague terms.\n"
        "2. If the user is on a specific asset's dashboard (e.g. '/assets/COMP-001' or 'Compressor-1'), "
        "strongly prefer that asset.\n"
        "3. If the conversation history clearly shows focus on a specific asset ID/name, prefer that.\n"
        "4. Assign a confidence score between 0.0 and 1.0 based on how certain you are of the match.\n"
        "   - Use 0.95+ only if there is explicit or extremely clear context (e.g. user just discussed Compressor-1, or active page matches candidate ID).\n"
        "   - Use 0.80 - 0.95 for reasonable auto-resolutions with high probability.\n"
        "   - Use < 0.80 if the query is still highly ambiguous and cannot be resolved with high confidence.\n"
        "5. Respond ONLY with a valid JSON object matching the requested schema.\n"
    )

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": {
                "type": "OBJECT",
                "properties": {
                    "resolved_asset_id": {
                        "type": "STRING",
                        "description": "The matched asset_id from the candidates, or null if cannot resolve.",
                    },
                    "confidence": {
                        "type": "NUMBER",
                        "description": "Confidence score from 0.0 to 1.0",
                    },
                    "reason": {
                        "type": "STRING",
                        "description": "Reasoning for the choice",
                    }
                },
                "required": ["resolved_asset_id", "confidence", "reason"],
            }
        }
    }

    for idx, api_key in enumerate(keys):
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{GEMINI_MODEL}:generateContent?key={api_key}"
        )
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(url, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                result = json.loads(text)
                return {
                    "resolved_asset_id": result.get("resolved_asset_id"),
                    "confidence": float(result.get("confidence", 0.0)),
                    "reason": result.get("reason", ""),
                }
            elif resp.status_code == 429:
                logger.warning("Gemini API key #%d hit rate limit in ambiguity resolver. Trying next...", idx + 1)
                continue
            else:
                logger.error("Gemini error in ambiguity resolver (key #%d): %d — %s", idx + 1, resp.status_code, resp.text[:200])
        except Exception as e:
            logger.error("Error invoking Gemini in ambiguity resolver: %s", str(e), exc_info=True)

    return {"resolved_asset_id": None, "confidence": 0.0, "reason": "Failed to call Gemini"}
