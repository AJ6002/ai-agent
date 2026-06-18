import httpx
import asyncio
import logging
from assistant_api.config import GEMINI_API_KEY, GEMINI_API_KEY_2, GEMINI_MODEL, OLLAMA_API_KEY, OLLAMA_MODEL, SERVICE_NAME
from assistant_api.models import IntentClassification

logger = logging.getLogger(SERVICE_NAME)

# ---------------------------------------------------------------------------
# SLASH_COMMANDS — Layer 1 deterministic routing map
# ---------------------------------------------------------------------------
SLASH_COMMANDS: dict[str, str] = {
    "rca":        "DIAGNOSTIC_RCA",
    "alarm":      "ALARM_QUERY",
    "alarms":     "ALARM_QUERY",
    "trend":      "TREND_QUERY",
    "trends":     "TREND_QUERY",
    "doc":        "DOCUMENT_QUERY",
    "docs":       "DOCUMENT_QUERY",
    "asset":      "ASSET_DETAILS",
    "assets":     "ASSET_DISCOVERY",
    "report":     "REPORT_QUERY",
    "reports":    "REPORT_QUERY",
    "compliance": "ASSET_COMPLIANCE_QUERY",
    "count":      "AGGREGATION_QUERY",
}

# ---------------------------------------------------------------------------
# Intent → Default scope (used as fallback when LLM omits query_scope)
# ---------------------------------------------------------------------------
INTENT_METADATA: dict[str, dict] = {
    "ASSET_DISCOVERY":        {"scope": "plant"},
    "ASSET_SEARCH":           {"scope": "plant"},
    "AGGREGATION_QUERY":      {"scope": "plant"},
    "ASSET_COMPLIANCE_QUERY": {"scope": "plant"},
    "SAFETY_COMPLIANCE_ANALYSIS": {"scope": "plant"},
    "DIAGNOSTIC_RCA":         {"scope": "single_asset"},
    "ALARM_QUERY":            {"scope": "single_asset"},
    "TREND_QUERY":            {"scope": "single_asset"},
    "DOCUMENT_QUERY":         {"scope": "single_asset"},
    "ASSET_DETAILS":          {"scope": "single_asset"},
    "ASSET_HIERARCHY":        {"scope": "single_asset"},
    "REPORT_QUERY":           {"scope": "single_asset"},
    "UNKNOWN":                {"scope": "single_asset"},
}

# ---------------------------------------------------------------------------
# Post-classification priority overrides
# Applied after LLM output as a deterministic safety net for known
# count vs. compliance disambiguation failures.
# ---------------------------------------------------------------------------

_COUNT_TRIGGERS = [
    "how many", "how manny", "how mani", "number of", "count of",
    "total number", "total count", "what is the count",
]

_COMPLIANCE_TRIGGERS = [
    "not compliant", "not yet updated", "according to the sop", "comply with",
    "compliant with", "non-compliant", "non compliant", "as per sop",
    "following the sop", "that comply", "sop compliant", "not updated according",
    "whose configuration", "configuration status", "not inspected",
]


def _apply_priority_overrides(result: dict, message: str) -> dict:
    """
    Deterministic post-LLM overrides as a safety net for known edge cases:
      1. count + compliance → AGGREGATION_QUERY  (e.g. "how many evaporators not compliant")
      2. count alone with wrong intent → AGGREGATION_QUERY
      3. compliance alone (no count) with wrong intent → ASSET_COMPLIANCE_QUERY
      4. compare queries → ASSET_COMPARISON (unless safety/compliance triggers are present)

    Issue 4 fix: Tracks overrides and caps confidence to signal reduced certainty.
    """
    message_lower = message.lower()
    original_intent = result.get("primary_intent")

    # Category 2: Set plant scope if plant/fleet/site keywords are present
    plant_keywords = ["which assets", "all assets", "every asset", "across units", "plant", "fleet", "site", "top 10"]
    if any(kw in message_lower for kw in plant_keywords):
        result["query_scope"] = "plant"

    # Avoid overriding if safety or compliance is being checked
    compliance_indicators = ["comply", "compliance", "violated", "safety limits", "sop", "limit violation"]
    has_compliance_indicator = any(ind in message_lower for ind in compliance_indicators)

    if "safety limit" in message_lower or "safety limits" in message_lower:
        result["primary_intent"] = "SAFETY_COMPLIANCE_ANALYSIS"
        result["reasoning_mode"] = "RETRIEVAL_ONLY"
        if result.get("primary_intent") != original_intent:
            result["override_applied"] = True
            result["original_llm_intent"] = original_intent
            result["confidence"] = min(result.get("confidence", 1.0), 0.85)
            logger.info(f"Intent override applied: {original_intent} -> {result['primary_intent']} (confidence capped at 0.85)")
        return result

    if "compare" in message_lower and not has_compliance_indicator:
        result["primary_intent"] = "ASSET_COMPARISON"
        result["reasoning_mode"] = "RETRIEVAL_ONLY"
        if result.get("primary_intent") != original_intent:
            result["override_applied"] = True
            result["original_llm_intent"] = original_intent
            result["confidence"] = min(result.get("confidence", 1.0), 0.85)
            logger.info(f"Intent override applied: {original_intent} -> {result['primary_intent']} (confidence capped at 0.85)")
        return result

    # Overrides for compound discovery + compliance + RCA queries (e.g. "Which assets had incidents last week...")
    if any(q in message_lower for q in ["which assets had", "which compressors had", "which units had"]):
        if any(f in message_lower for f in ["incident", "failure", "trip"]):
            result["primary_intent"] = "ASSET_DISCOVERY"
            sec = result.get("secondary_intents", [])
            for item in ["ASSET_COMPLIANCE_QUERY", "DIAGNOSTIC_RCA"]:
                if item not in sec:
                    sec.append(item)
            result["secondary_intents"] = sec
            result["reasoning_mode"] = "RETRIEVAL_ONLY"
            if result.get("primary_intent") != original_intent:
                result["override_applied"] = True
                result["original_llm_intent"] = original_intent
                result["confidence"] = min(result.get("confidence", 1.0), 0.85)
                logger.info(f"Intent override applied: {original_intent} -> {result['primary_intent']} (confidence capped at 0.85)")
            return result

    has_count = any(ct in message_lower for ct in _COUNT_TRIGGERS)
    has_compliance = has_compliance_indicator or any(ct in message_lower for ct in _COMPLIANCE_TRIGGERS)
    current = result.get("primary_intent")

    if has_count and has_compliance:
        result["primary_intent"] = "AGGREGATION_QUERY"
        result["reasoning_mode"] = "FILTER_AND_COUNT"

    elif has_count and current in [
        "DOCUMENT_QUERY", "ASSET_SEARCH", "ASSET_DISCOVERY",
        "ASSET_COMPLIANCE_QUERY", "UNKNOWN",
    ]:
        result["primary_intent"] = "AGGREGATION_QUERY"
        result["reasoning_mode"] = "FILTER_AND_COUNT"

    elif has_compliance and not has_count and current in [
        "DOCUMENT_QUERY", "ASSET_SEARCH", "AGGREGATION_QUERY",
        "ASSET_DISCOVERY", "UNKNOWN", "ASSET_COMPARISON",
    ]:
        result["primary_intent"] = "ASSET_COMPLIANCE_QUERY"
        result["reasoning_mode"] = "RETRIEVAL_ONLY"

    # Document keywords with wrong intent -> DOCUMENT_QUERY
    _DOC_KEYWORDS = ["datasheet", "checklist", "manual", "handbook"]
    has_doc_keyword = any(dk in message_lower for dk in _DOC_KEYWORDS)
    if has_doc_keyword and current == "ASSET_DETAILS":
        result["primary_intent"] = "DOCUMENT_QUERY"
        result["reasoning_mode"] = "RETRIEVAL_ONLY"

    # Keep reasoning_mode consistent with final intent
    if result["primary_intent"] == "AGGREGATION_QUERY" and result.get("reasoning_mode") != "FILTER_AND_COUNT":
        result["reasoning_mode"] = "FILTER_AND_COUNT"
    elif result["primary_intent"] == "DIAGNOSTIC_RCA" and result.get("reasoning_mode") != "RCA":
        result["reasoning_mode"] = "RCA"

    # Track override if any change was made during this block
    if result.get("primary_intent") != original_intent:
        result["override_applied"] = True
        result["original_llm_intent"] = original_intent
        result["confidence"] = min(result.get("confidence", 1.0), 0.85)
        logger.info(f"Intent override applied: {original_intent} -> {result['primary_intent']} (confidence capped at 0.85)")

    return result



def _build_context_block(
    session_context: dict,
    conversation_context: dict,
    selected_asset_id: str | None,
) -> str:
    """
    Formats the context block injected into the LLM prompt.
    Includes: user role, active asset, last intent, and recent conversation turns.
    """
    lines = []

    role = session_context.get("role", "unknown") if session_context else "unknown"
    lines.append(f"User role: {role}")

    active_asset = selected_asset_id or (
        conversation_context.get("active_asset_id")
        if conversation_context and "error" not in conversation_context
        else None
    )
    lines.append(f"Currently selected asset: {active_asset or 'none'}")

    last_intent = (
        conversation_context.get("last_intent")
        if conversation_context and "error" not in conversation_context
        else None
    )
    if last_intent:
        lines.append(f"Previous intent in this conversation: {last_intent}")

    messages = (
        conversation_context.get("messages", [])
        if conversation_context and "error" not in conversation_context
        else []
    )
    recent = messages[-5:] if messages else []
    if recent:
        lines.append("Recent conversation history (oldest first):")
        for m in recent:
            role_label = m.get("role", "user")
            content = m.get("content", "")
            lines.append(f"  [{role_label}]: {content[:200]}")

    return "\n".join(lines)


async def _call_gemini_intent_classifier(
    message: str,
    session_context: dict = None,
    conversation_context: dict = None,
    selected_asset_id: str | None = None,
) -> dict:
    """
    Layer 2: Gemini LLM Intent Classifier.

    Classifies ALL free-text queries using primary and fallback Gemini API keys to handle rate limits.
    """
    keys = [k for k in [GEMINI_API_KEY, GEMINI_API_KEY_2] if k]
    if not keys:
        logger.warning("No Gemini API keys are configured — LLM classifier unavailable.")
        return {}

    context_block = _build_context_block(
        session_context or {}, conversation_context or {}, selected_asset_id
    )

    prompt = (
        "You are a routing classifier for the ADVAIT industrial asset management platform.\n"
        "Analyze the user query and return a structured intent classification.\n\n"
        "CONTEXT (use this to resolve follow-up or ambiguous queries):\n"
        f"{context_block}\n\n"
        "INTENT CLASSIFICATION RULES (apply strictly in this order):\n"
        "1. COUNT queries ('how many', 'number of', 'total', 'count') → AGGREGATION_QUERY. "
        "This applies even if a compliance/SOP filter is mentioned.\n"
        "2. COMPLIANCE LIST queries (list or show assets that comply/don't comply with a standard, "
        "WITHOUT a count request) → ASSET_COMPLIANCE_QUERY.\n"
        "3. SAFETY LIMIT queries (check if any assets violated safety limits, pull alarm sequences, compare trends before violation, analyze safety compliance) → SAFETY_COMPLIANCE_ANALYSIS.\n"
        "4. DOCUMENT READ queries (user wants to open, fetch, or show a specific document, SOP, "
        "manual, datasheet, or checklist) → DOCUMENT_QUERY. Mentioning SOP as a reference condition does NOT "
        "make it a document query — only if the user explicitly wants to read or view the document/checklist.\n"
        "5. ASSET BROWSE queries (list or show available assets with no compliance filter) → ASSET_DISCOVERY.\n"
        "6. ROOT CAUSE queries ('why did', 'what caused', 'trip', 'failure', 'investigate', "
        "'what happened') → DIAGNOSTIC_RCA.\n"
        "7. ALARM queries (active alarms, alarm history, alarm list, alarm count) → ALARM_QUERY.\n"
        "8. TREND queries (show trend, plot, time series, sensor history, 'last X hours') → TREND_QUERY.\n"
        "9. ASSET DETAILS (status, profile, current reading of one specific named asset) → ASSET_DETAILS.\n"
        "10. REPORT queries (shift report, handover, downtime report, weekly report) → REPORT_QUERY.\n"
        "11. Follow-up queries ('and its alarms?', 'same for Unit-2', 'what about yesterday?', "
        "'show me more') — resolve them using the conversation context and selected asset above.\n"
        "12. COMPARISON queries (user asks to compare two or more assets, e.g. 'Compare Compressor-2 with Compressor-1') → ASSET_COMPARISON.\n"
        "13. MAINTENANCE queries (verify maintenance schedules, check work orders, etc.) → MAINTENANCE_QUERY.\n"
        "14. ASSET DISCOVERY WITH ANALYSIS queries (user asks 'Which assets had incidents/failures...', seeking to list assets matching diagnostic/compliance criteria first) → primary intent ASSET_DISCOVERY, with secondary intents ASSET_COMPLIANCE_QUERY and DIAGNOSTIC_RCA.\n\n"
        "QUERY SCOPE RULES (pick exactly one):\n"
        "- 'single_asset': query is about one specific asset.\n"
        "- 'unit': query refers to a specific unit (e.g. 'in Unit-2', 'Unit-1 assets').\n"
        "- 'plant': query is about the entire facility ('across the plant', 'all assets', "
        "'plant-wide', 'do we have in the plant', 'how many in the plant').\n"
        "- 'site': query refers to a site-level scope.\n\n"
        "Set needs_clarification=true ONLY if the query is genuinely ambiguous even with the "
        "context provided above.\n"
        "Set secondary_intents if the user is clearly asking for more than one type of data "
        "in a single query.\n\n"
        "FEW-SHOT EXAMPLES:\n"
        "Query: \"Find the SOP for bearing replacement\"\n"
        "Result: {\"primary_intent\": \"DOCUMENT_QUERY\", \"secondary_intents\": [], \"visualization_intent\": \"NONE\", \"query_scope\": \"plant\", \"confidence\": 0.95, \"reasoning_mode\": \"RETRIEVAL_ONLY\", \"reason\": \"Request to find an SOP document, plant-wide scope.\", \"needs_clarification\": false}\n\n"
        "Query: \"Retrieve the datasheet for Compressor-1\"\n"
        "Result: {\"primary_intent\": \"DOCUMENT_QUERY\", \"secondary_intents\": [], \"visualization_intent\": \"NONE\", \"query_scope\": \"single_asset\", \"confidence\": 0.95, \"reasoning_mode\": \"RETRIEVAL_ONLY\", \"reason\": \"Request to retrieve the datasheet document for Compressor-1.\", \"needs_clarification\": false}\n\n"
        "Query: \"Show the isolation checklist for Boiler-5\"\n"
        "Result: {\"primary_intent\": \"DOCUMENT_QUERY\", \"secondary_intents\": [], \"visualization_intent\": \"NONE\", \"query_scope\": \"single_asset\", \"confidence\": 0.95, \"reasoning_mode\": \"RETRIEVAL_ONLY\", \"reason\": \"Request to view isolation checklist document for Boiler-5.\", \"needs_clarification\": false}\n\n"
        "Query: \"List all compressors in the plant\"\n"
        "Result: {\"primary_intent\": \"ASSET_DISCOVERY\", \"secondary_intents\": [], \"visualization_intent\": \"NONE\", \"query_scope\": \"plant\", \"confidence\": 0.95, \"reasoning_mode\": \"RETRIEVAL_ONLY\", \"reason\": \"Request to list all assets of type compressor in the plant.\", \"needs_clarification\": false}\n\n"
        "Query: \"Which assets are active in Unit-2?\"\n"
        "Result: {\"primary_intent\": \"ASSET_DISCOVERY\", \"secondary_intents\": [], \"visualization_intent\": \"NONE\", \"query_scope\": \"unit\", \"confidence\": 0.95, \"reasoning_mode\": \"RETRIEVAL_ONLY\", \"reason\": \"Request to list active assets in Unit-2.\", \"needs_clarification\": false}\n\n"
        "Query: \"Which compressors comply with the bearing SOP?\"\n"
        "Result: {\"primary_intent\": \"ASSET_COMPLIANCE_QUERY\", \"secondary_intents\": [], \"visualization_intent\": \"COMPLIANCE_TABLE\", \"query_scope\": \"plant\", \"confidence\": 0.95, \"reasoning_mode\": \"COMPLIANCE_CHECK\", \"reason\": \"Request to check which compressors comply with the bearing SOP.\", \"needs_clarification\": false}\n\n"
        "Query: \"Create a work order for the leaking valve on Compressor-1\"\n"
        "Result: {\"primary_intent\": \"UNKNOWN\", \"secondary_intents\": [], \"visualization_intent\": \"NONE\", \"query_scope\": \"single_asset\", \"confidence\": 0.95, \"reasoning_mode\": \"RULE_BASED\", \"reason\": \"Transactional CMMS actions like work orders are not supported and map to UNKNOWN.\", \"needs_clarification\": false}\n\n"
        f"User query: \"{message}\""
    )

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": {
                "type": "OBJECT",
                "properties": {
                    "primary_intent": {
                        "type": "STRING",
                        "description": (
                            "One of: DIAGNOSTIC_RCA, ALARM_QUERY, TREND_QUERY, DOCUMENT_QUERY, "
                            "ASSET_DETAILS, ASSET_DISCOVERY, ASSET_SEARCH, ASSET_HIERARCHY, "
                            "REPORT_QUERY, AGGREGATION_QUERY, ASSET_COMPLIANCE_QUERY, ASSET_COMPARISON, "
                            "MAINTENANCE_QUERY, SAFETY_COMPLIANCE_ANALYSIS, UNKNOWN"
                        ),
                    },
                    "secondary_intents": {
                        "type": "ARRAY",
                        "items": {"type": "STRING"},
                        "description": "Secondary intents if the query is multi-intent.",
                    },
                    "visualization_intent": {
                        "type": "STRING",
                        "description": "E.g. TREND_CHART, ALARM_TABLE, COMPLIANCE_TABLE, NONE",
                    },
                    "query_scope": {
                        "type": "STRING",
                        "description": "One of: single_asset, unit, plant, site",
                    },
                    "confidence": {
                        "type": "NUMBER",
                        "description": "Confidence score from 0.0 to 1.0",
                    },
                    "reasoning_mode": {
                        "type": "STRING",
                        "description": (
                            "One of: RCA, RETRIEVAL_ONLY, RULE_BASED, "
                            "FILTER_AND_COUNT, COMPLIANCE_CHECK"
                        ),
                    },
                    "reason": {
                        "type": "STRING",
                        "description": "Brief explanation of why this intent was selected.",
                    },
                    "needs_clarification": {
                        "type": "BOOLEAN",
                        "description": (
                            "True if the query is genuinely ambiguous and cannot be resolved "
                            "with the available context."
                        ),
                    },
                },
                "required": [
                    "primary_intent", "secondary_intents", "visualization_intent",
                    "query_scope", "confidence", "reasoning_mode", "reason",
                    "needs_clarification",
                ],
            },
        },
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
                text_response = data["candidates"][0]["content"]["parts"][0]["text"]
                obj = IntentClassification.model_validate_json(text_response)
                return {
                    "primary_intent":       obj.primary_intent,
                    "secondary_intents":    obj.secondary_intents,
                    "visualization_intent": obj.visualization_intent,
                    "query_scope":          obj.query_scope,
                    "confidence":           obj.confidence,
                    "reasoning_mode":       obj.reasoning_mode,
                    "reason":               obj.reason,
                    "routing_layer":        "Layer 2 (LLM Classifier)",
                    "method":               "gemini_structured_api",
                    "needs_clarification":  obj.needs_clarification,
                }

            if resp.status_code == 429:
                logger.warning(f"Gemini API key #{idx+1} hit rate limit (429). Trying next key...")
                continue
            else:
                logger.error(
                    "Gemini API error (key #%d): %d — %s", idx+1, resp.status_code, resp.text[:200]
                )
                continue

        except Exception as e:
            logger.error("Failed to call Gemini API key #%d: %s", idx+1, str(e))
            continue

    return {}


async def _call_ollama_intent_classifier(
    message: str,
    session_context: dict = None,
    conversation_context: dict = None,
    selected_asset_id: str | None = None,
) -> dict:
    """
    Layer 2b: Ollama LLM Intent Classifier.
    Runs as a fallback if the primary Gemini model is unavailable.
    """
    if not OLLAMA_API_KEY:
        logger.warning("Ollama API key is not configured — Ollama classifier unavailable.")
        return {}

    # Fallback to Ollama GPT OSS Model
    url = "http://localhost:11434/api/chat"

    context_block = _build_context_block(
        session_context or {}, conversation_context or {}, selected_asset_id
    )

    system_prompt = (
        "You are a routing classifier for the ADVAIT industrial asset management platform.\n"
        "Analyze the user query and return a structured intent classification.\n\n"
        "CONTEXT (use this to resolve follow-up or ambiguous queries):\n"
        f"{context_block}\n\n"
        "INTENT CLASSIFICATION RULES:\n"
        "1. COUNT queries ('how many', 'number of', 'total', 'count') -> AGGREGATION_QUERY.\n"
        "2. COMPLIANCE LIST queries (list/show assets that comply/don't comply with a standard, WITHOUT a count request) -> ASSET_COMPLIANCE_QUERY.\n"
        "3. SAFETY LIMIT queries (check if any assets violated safety limits, analyze safety compliance) -> SAFETY_COMPLIANCE_ANALYSIS.\n"
        "4. ROOT CAUSE queries ('why did', 'what caused', 'trip', 'failure', 'investigate') -> DIAGNOSTIC_RCA.\n"
        "5. ALARM queries (active alarms, alarm history, alarm list) -> ALARM_QUERY.\n"
        "6. TREND queries (show trend, plot, time series, sensor history) -> TREND_QUERY.\n"
        "7. ASSET DETAILS (status, profile, current reading of a single named asset) -> ASSET_DETAILS.\n"
        "8. REPORT queries (shift report, weekly report) -> REPORT_QUERY.\n"
        "9. DOCUMENT READ queries (user wants to open, fetch, or show a specific document, SOP, manual, datasheet, or checklist) -> DOCUMENT_QUERY.\n"
        "10. COMPARISON queries (user asks to compare two or more assets, e.g. 'Compare Compressor-2 with Compressor-1') -> ASSET_COMPARISON.\n"
        "11. MAINTENANCE queries (verify maintenance schedules, check work orders, etc.) -> MAINTENANCE_QUERY.\n"
        "12. ASSET DISCOVERY WITH ANALYSIS queries (user asks 'Which assets had incidents/failures...', seeking to list assets matching diagnostic/compliance criteria first) -> primary intent ASSET_DISCOVERY, with secondary intents ASSET_COMPLIANCE_QUERY and DIAGNOSTIC_RCA.\n\n"
        "QUERY SCOPE:\n"
        "- 'single_asset': query refers to a specific asset name (e.g. COMP-001) or a specific singular asset context.\n"
        "- 'unit': query explicitly mentions a Unit name (e.g. 'in Unit-2', 'Unit-1 assets').\n"
        "- 'plant': query is plant-wide ('across the plant', 'all assets', 'in the plant').\n\n"
        "FEW-SHOT EXAMPLES:\n"
        "Q: \"how many evaporators comply with SOP in Unit-2?\"\n"
        "A: {\"primary_intent\": \"AGGREGATION_QUERY\", \"secondary_intents\": [], \"visualization_intent\": \"NONE\", \"query_scope\": \"unit\", \"confidence\": 0.95, \"reasoning_mode\": \"FILTER_AND_COUNT\", \"reason\": \"Asking for a count of assets complying with SOP inside Unit-2.\", \"needs_clarification\": false}\n\n"
        "Q: \"Show trend of the compressor temperature over last 24 hours\"\n"
        "A: {\"primary_intent\": \"TREND_QUERY\", \"secondary_intents\": [], \"visualization_intent\": \"TREND_CHART\", \"query_scope\": \"single_asset\", \"confidence\": 0.95, \"reasoning_mode\": \"RETRIEVAL_ONLY\", \"reason\": \"Asking for time series trend data of a single compressor asset.\", \"needs_clarification\": false}\n\n"
        "Q: \"Find the SOP for bearing replacement\"\n"
        "A: {\"primary_intent\": \"DOCUMENT_QUERY\", \"secondary_intents\": [], \"visualization_intent\": \"NONE\", \"query_scope\": \"plant\", \"confidence\": 0.95, \"reasoning_mode\": \"RETRIEVAL_ONLY\", \"reason\": \"Request to find an SOP document, plant-wide scope.\", \"needs_clarification\": false}\n\n"
        "Q: \"List all compressors in the plant\"\n"
        "A: {\"primary_intent\": \"ASSET_DISCOVERY\", \"secondary_intents\": [], \"visualization_intent\": \"NONE\", \"query_scope\": \"plant\", \"confidence\": 0.95, \"reasoning_mode\": \"RETRIEVAL_ONLY\", \"reason\": \"Request to list all assets of type compressor in the plant.\", \"needs_clarification\": false}\n\n"
        "Q: \"Which compressors comply with the bearing SOP?\"\n"
        "A: {\"primary_intent\": \"ASSET_COMPLIANCE_QUERY\", \"secondary_intents\": [], \"visualization_intent\": \"COMPLIANCE_TABLE\", \"query_scope\": \"plant\", \"confidence\": 0.95, \"reasoning_mode\": \"COMPLIANCE_CHECK\", \"reason\": \"Request to check compliance of compressors with the bearing SOP.\", \"needs_clarification\": false}\n\n"
        "Q: \"Create a work order for the leaking valve on Compressor-1\"\n"
        "A: {\"primary_intent\": \"UNKNOWN\", \"secondary_intents\": [], \"visualization_intent\": \"NONE\", \"query_scope\": \"single_asset\", \"confidence\": 0.95, \"reasoning_mode\": \"RULE_BASED\", \"reason\": \"Transactional CMMS action is unsupported and maps to UNKNOWN.\", \"needs_clarification\": false}\n\n"
        "Respond ONLY in valid JSON format with these exact keys:\n"
        "{\n"
        "  \"primary_intent\": \"intent_name\",\n"
        "  \"secondary_intents\": [],\n"
        "  \"visualization_intent\": \"NONE/TREND_CHART/ALARM_TABLE/COMPLIANCE_TABLE\",\n"
        "  \"query_scope\": \"scope_value\",\n"
        "  \"confidence\": 0.0-1.0,\n"
        "  \"reasoning_mode\": \"RCA/FILTER_AND_COUNT/RETRIEVAL_ONLY/RULE_BASED/COMPLIANCE_CHECK/RETRIEVAL_ONLY\",\n"
        "  \"reason\": \"explanation\",\n"
        "  \"needs_clarification\": false\n"
        "}\n"
        "Do not include any extra text, thoughts, markdown backticks, or explanations outside the JSON."
    )

    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": message}
        ],
        "stream": False,
        "format": "json"
    }

    try:
        headers = {
            "Authorization": f"Bearer {OLLAMA_API_KEY}",
            "X-API-Key": OLLAMA_API_KEY,
            "Content-Type": "application/json"
        }
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(url, headers=headers, json=payload)

        if resp.status_code == 200:
            data = resp.json()
            content = data["message"]["content"].strip()
            
            if content.startswith("```"):
                lines = content.split("\n")
                if lines[0].startswith("```"):
                    lines = lines[1:]
                if lines[-1].strip() == "```":
                    lines = lines[:-1]
                content = "\n".join(lines).strip()

            obj = IntentClassification.model_validate_json(content)
            return {
                "primary_intent":       obj.primary_intent,
                "secondary_intents":    obj.secondary_intents,
                "visualization_intent": obj.visualization_intent,
                "query_scope":          obj.query_scope,
                "confidence":           obj.confidence,
                "reasoning_mode":       obj.reasoning_mode,
                "reason":               obj.reason,
                "routing_layer":        "Layer 2b (Ollama Fallback)",
                "method":               "ollama_gpt_oss_api",
                "needs_clarification":  obj.needs_clarification,
            }
        else:
            logger.error(
                "Ollama API error: %d — %s", resp.status_code, resp.text[:200]
            )
    except Exception as e:
        logger.error("Failed to call Ollama intent classifier: %s", str(e))

    return {}


async def _call_ollama_library_intent_classifier(
    message: str,
    session_context: dict = None,
    conversation_context: dict = None,
    selected_asset_id: str | None = None,
) -> dict:
    """
    Layer 2c: Local Ollama Python Library Classifier.
    Invokes qwen3-coder synchronously via 'from ollama import chat' fallback.
    """
    try:
        from ollama import chat
        context_block = _build_context_block(
            session_context or {}, conversation_context or {}, selected_asset_id
        )
        
        system_prompt = (
            "You are a routing classifier for the ADVAIT industrial asset management platform.\n"
            "Analyze the user query and return a structured intent classification.\n\n"
            "CONTEXT (use this to resolve follow-up or ambiguous queries):\n"
            f"{context_block}\n\n"
            "INTENT CLASSIFICATION RULES:\n"
            "1. COUNT queries ('how many', 'number of', 'total', 'count') -> AGGREGATION_QUERY.\n"
            "2. COMPLIANCE LIST queries (list/show assets that comply/don't comply with a standard, WITHOUT a count request) -> ASSET_COMPLIANCE_QUERY.\n"
            "3. ROOT CAUSE queries ('why did', 'what caused', 'trip', 'failure', 'investigate') -> DIAGNOSTIC_RCA.\n"
            "4. ALARM queries (active alarms, alarm history, alarm list) -> ALARM_QUERY.\n"
            "5. TREND queries (show trend, plot, time series, sensor history) -> TREND_QUERY.\n"
            "6. ASSET DETAILS (status, profile, current reading of a single named asset) -> ASSET_DETAILS.\n"
            "7. REPORT queries (shift report, weekly report) -> REPORT_QUERY.\n"
            "8. DOCUMENT READ queries (user wants to open, fetch, or show a specific document, SOP, manual, datasheet, or checklist) -> DOCUMENT_QUERY.\n"
            "9. COMPARISON queries (user asks to compare two or more assets, e.g. 'Compare Compressor-2 with Compressor-1') -> ASSET_COMPARISON.\n"
            "10. MAINTENANCE queries (verify maintenance schedules, check work orders, etc.) -> MAINTENANCE_QUERY.\n"
            "11. ASSET DISCOVERY WITH ANALYSIS queries (user asks 'Which assets had incidents/failures...', seeking to list assets matching diagnostic/compliance criteria first) -> primary intent ASSET_DISCOVERY, with secondary intents ASSET_COMPLIANCE_QUERY and DIAGNOSTIC_RCA.\n\n"
            "QUERY SCOPE:\n"
            "- 'single_asset': query refers to a specific asset name (e.g. COMP-001) or a specific singular asset context.\n"
            "- 'unit': query explicitly mentions a Unit name (e.g. 'in Unit-2', 'Unit-1 assets').\n"
            "- 'plant': query is plant-wide ('across the plant', 'all assets', 'in the plant').\n\n"
            "Respond ONLY in valid JSON format with these exact keys:\n"
            "{\n"
            "  \"primary_intent\": \"intent_name\",\n"
            "  \"secondary_intents\": [],\n"
            "  \"visualization_intent\": \"NONE/TREND_CHART/ALARM_TABLE/COMPLIANCE_TABLE\",\n"
            "  \"query_scope\": \"scope_value\",\n"
            "  \"confidence\": 0.0-1.0,\n"
            "  \"reasoning_mode\": \"RCA/FILTER_AND_COUNT/RETRIEVAL_ONLY/RULE_BASED/COMPLIANCE_CHECK/RETRIEVAL_ONLY\",\n"
            "  \"reason\": \"explanation\",\n"
            "  \"needs_clarification\": false\n"
            "}\n"
            "Do not include any extra text, thoughts, markdown backticks, or explanations outside the JSON."
        )

        response = chat(
            model='qwen3-coder',
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": message}
            ]
        )
        content = response.message.content.strip()
        
        if content.startswith("```"):
            lines = content.split("\n")
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            content = "\n".join(lines).strip()

        obj = IntentClassification.model_validate_json(content)
        return {
            "primary_intent":       obj.primary_intent,
            "secondary_intents":    obj.secondary_intents,
            "visualization_intent": obj.visualization_intent,
            "query_scope":          obj.query_scope,
            "confidence":           obj.confidence,
            "reasoning_mode":       obj.reasoning_mode,
            "reason":               obj.reason,
            "routing_layer":        "Layer 2c (Ollama qwen3-coder Library)",
            "method":               "ollama_library_api",
            "needs_clarification":  obj.needs_clarification,
        }
    except Exception as e:
        logger.error("Failed to call local Ollama qwen3-coder library classifier: %s", str(e))

    return {}


def _rule_based_fallback_intent(message: str) -> dict:
    """
    Layer 3: Rule-Based Fallback Classifier.
    Extracts intents using keyword matches when both Gemini and Ollama services are down.
    """
    message_lower = message.lower()
    
    # 1. RCA Triggers
    rca_keywords = ["why did", "what caused", "trip", "tripped", "failure", "investigate", "incident", "rca", "shut down", "shutdown"]
    # 2. Trend Triggers
    trend_keywords = ["trend", "plot", "time series", "history", "reading", "value", "telemetry", "vibration", "temperature", "pressure", "sensor"]
    # 3. Alarm Triggers
    alarm_keywords = ["alarm", "alarms", "triggered", "active alarms", "fired", "limit violation"]
    # 4. Document Triggers
    doc_keywords = ["sop", "manual", "procedure", "datasheet", "checklist", "specification"]
    # 5. Compliance Triggers
    compliance_keywords = ["compliance", "compliant", "violated", "limit"]
    # 6. Safety Compliance Triggers
    safety_keywords = ["safety limit", "safety limits", "violated safety"]
    
    primary = "UNKNOWN"
    reasoning_mode = "RULE_BASED"
    vis = "NONE"
    
    if any(k in message_lower for k in safety_keywords):
        primary = "SAFETY_COMPLIANCE_ANALYSIS"
        reasoning_mode = "RETRIEVAL_ONLY"
        vis = "COMPLIANCE_TABLE"
    elif any(k in message_lower for k in rca_keywords):
        primary = "DIAGNOSTIC_RCA"
        reasoning_mode = "RCA"
    elif any(k in message_lower for k in alarm_keywords):
        primary = "ALARM_QUERY"
        reasoning_mode = "RETRIEVAL_ONLY"
        vis = "ALARM_TABLE"
    elif any(k in message_lower for k in trend_keywords):
        primary = "TREND_QUERY"
        reasoning_mode = "RETRIEVAL_ONLY"
        vis = "TREND_CHART"
    elif any(k in message_lower for k in doc_keywords):
        primary = "DOCUMENT_QUERY"
        reasoning_mode = "RETRIEVAL_ONLY"
    elif any(k in message_lower for k in compliance_keywords):
        primary = "ASSET_COMPLIANCE_QUERY"
        reasoning_mode = "COMPLIANCE_CHECK"
        vis = "COMPLIANCE_TABLE"
        
    return {
        "primary_intent":       primary,
        "secondary_intents":    [],
        "visualization_intent": vis,
        "query_scope":          "single_asset" if "all" not in message_lower else "plant",
        "confidence":           0.70,
        "reasoning_mode":       reasoning_mode,
        "reason":               f"LLM unavailable; resolved via rule-based keyword match for {primary}.",
        "routing_layer":        "Layer 3 (Rule-Based Fallback)",
        "method":               "rule_based_fallback",
        "needs_clarification":  False,
    }


async def detect_intent(
    message: str,
    parsed_slash: dict = None,
    session_context: dict = None,
    conversation_context: dict = None,
    selected_asset_id: str | None = None,
) -> dict:
    """
    Step 7: Intent Detection — Slash-First, LLM-Primary

    Routing hierarchy:
      Layer 1  : Deterministic Slash Commands (/rca, /trend, /alarm, etc.)
                 0 ms, confidence 1.0, no NLP.
      Layer 2  : Gemini LLM Classifier — handles ALL free-text queries,
                 including follow-ups, conversational, and compound intents.
      Layer 3  : Graceful UNKNOWN fallback if the LLM is unavailable.
      Post     : Deterministic priority overrides (count / compliance safety net).
    """

    # -----------------------------------------------------------------------
    # Layer 1: Deterministic slash routing
    # Applies to both parsed slash commands AND slash prefixes typed inline.
    # -----------------------------------------------------------------------
    def _make_slash_result(cmd: str, primary: str) -> dict:
        vis_intent = (
            "TREND_CHART"      if primary == "TREND_QUERY"
            else "ALARM_TABLE" if primary == "ALARM_QUERY"
            else "COMPLIANCE_TABLE" if primary == "ASSET_COMPLIANCE_QUERY"
            else "NONE"
        )
        scope = INTENT_METADATA.get(primary, {}).get("scope", "single_asset")
        if primary == "ALARM_QUERY":
            from assistant_api.pipeline.mention_parser import parse_mentions
            from assistant_api.pipeline.free_text_parser import parse_free_text
            has_mentions = len(parse_mentions(message)) > 0
            has_candidates = len(parse_free_text(message).get("asset_candidates", [])) > 0
            has_active_selection = selected_asset_id is not None and selected_asset_id != "None"
            has_conv_asset = False
            if conversation_context and "error" not in conversation_context:
                has_conv_asset = conversation_context.get("active_asset_id") is not None
            if not (has_mentions or has_candidates or has_active_selection or has_conv_asset):
                scope = "plant"

        return {
            "primary_intent":       primary,
            "secondary_intents":    [],
            "visualization_intent": vis_intent,
            "query_scope":          scope,
            "confidence":           1.0,
            "reasoning_mode":       "RULE_BASED",
            "reason":               f"Matched deterministic slash command: /{cmd}",
            "routing_layer":        "Layer 1 (Deterministic Routing)",
            "method":               "slash_command",
            "matched_command":      f"/{cmd}",
            "needs_clarification":  False,
        }

    # 1a: Structured slash command (from slash_parser step)
    if parsed_slash and parsed_slash.get("command"):
        cmd = parsed_slash["command"]
        if cmd in SLASH_COMMANDS:
            return _make_slash_result(cmd, SLASH_COMMANDS[cmd])

    # 1b: Slash prefix embedded directly in the raw message
    message_lower = message.lower()
    for cmd, primary in SLASH_COMMANDS.items():
        if message_lower.startswith(f"/{cmd}"):
            return _make_slash_result(cmd, primary)

    # -----------------------------------------------------------------------
    # Layer 2: LLM Intent Classifier — all free-text queries
    # -----------------------------------------------------------------------
    llm_result = await _call_gemini_intent_classifier(
        message,
        session_context=session_context,
        conversation_context=conversation_context,
        selected_asset_id=selected_asset_id,
    )

    if llm_result:
        result = llm_result
    else:
        # Try Ollama fallback before returning UNKNOWN
        logger.info("Primary Gemini LLM unavailable. Attempting Ollama fallback classifier...")
        ollama_result = await _call_ollama_intent_classifier(
            message,
            session_context=session_context,
            conversation_context=conversation_context,
            selected_asset_id=selected_asset_id,
        )
        if ollama_result:
            result = ollama_result
        else:
            logger.info("Ollama HTTP classifier unavailable. Attempting local qwen3-coder library fallback classifier...")
            ollama_lib_result = await _call_ollama_library_intent_classifier(
                message,
                session_context=session_context,
                conversation_context=conversation_context,
                selected_asset_id=selected_asset_id,
            )
            if ollama_lib_result:
                result = ollama_lib_result
            else:
                # -------------------------------------------------------------------
                # Layer 3: Graceful Rule-Based fallback (All LLMs unavailable / timed out)
                # -------------------------------------------------------------------
                logger.warning(
                    "All Gemini, Ollama HTTP, and local qwen3-coder library classifiers unavailable — falling back to rule-based classification for query: %r",
                    message[:120],
                )
                result = _rule_based_fallback_intent(message)

    # -----------------------------------------------------------------------
    # Post-processing: deterministic safety-net overrides
    # Corrects known count / compliance disambiguation failures in LLM output.
    # -----------------------------------------------------------------------
    result = _apply_priority_overrides(result, message)

    # Normalize query_scope: if LLM omitted or returned an invalid value, fall
    # back to the intent's natural default from INTENT_METADATA.
    valid_scopes = {"single_asset", "unit", "plant", "site"}
    if result.get("query_scope") not in valid_scopes:
        result["query_scope"] = INTENT_METADATA.get(
            result.get("primary_intent", "UNKNOWN"), {}
        ).get("scope", "single_asset")

    if result.get("primary_intent") == "ALARM_QUERY":
        from assistant_api.pipeline.mention_parser import parse_mentions
        from assistant_api.pipeline.free_text_parser import parse_free_text
        has_mentions = len(parse_mentions(message)) > 0
        has_candidates = len(parse_free_text(message).get("asset_candidates", [])) > 0
        has_active_selection = selected_asset_id is not None and selected_asset_id != "None"
        has_conv_asset = False
        if conversation_context and "error" not in conversation_context:
            has_conv_asset = conversation_context.get("active_asset_id") is not None
        if not (has_mentions or has_candidates or has_active_selection or has_conv_asset):
            result["query_scope"] = "plant"

    return result
