from typing import Dict, Any, Optional
from datetime import datetime, timezone, timedelta
from assistant_api.services.clarification_store import clarification_store

def check_clarification_needs(
    message: str,
    intent_result: Dict[str, Any],
    asset_context: Dict[str, Any],
    entities: Dict[str, Any],
    session_context: Dict[str, Any],
    conversation_id: str = "conv-playground-001"
) -> Optional[Dict[str, Any]]:
    """
    Phase 3.5 Clarification Manager.
    Evaluates the resolved pipeline context to determine if critical inputs are missing 
    or ambiguous, applying confidence-based thresholds to auto-resolve or prompt the user.
    """
    primary_intent = intent_result.get("primary_intent", "UNKNOWN")
    resolved_asset_id = asset_context.get("asset_id")
    resolved_asset_name = asset_context.get("asset_name", "Asset")
    candidates = asset_context.get("candidates", [])
    confidence = asset_context.get("confidence", 1.0)
    
    # 1. Evaluate requirements based on intent rules
    # Intent Requirement Rules:
    # - SAFETY_COMPLIANCE_ANALYSIS and ASSET_COMPLIANCE_QUERY require time_range, but DO NOT require asset
    # - DIAGNOSTIC_RCA and TREND_QUERY (and ALARM_QUERY) require asset (unless plant bypass applies) and time_range
    requires_asset = primary_intent in ["DIAGNOSTIC_RCA", "TREND_QUERY", "ALARM_QUERY"]
    requires_time = primary_intent in ["SAFETY_COMPLIANCE_ANALYSIS", "ASSET_COMPLIANCE_QUERY", "DIAGNOSTIC_RCA"]

    # If plant bypass was triggered, asset_id = None is valid and status is "resolved".
    # Therefore, if resolved, is_plant_bypass override is respected.
    is_plant_bypass = asset_context.get("resolution_source") == "bypass_rule"
    if is_plant_bypass:
        requires_asset = False

    missing_fields = []
    widgets = []
    gap_type = None

    # Check asset issues
    needs_asset_clarification = False
    is_asset_ambiguous = False
    
    if requires_asset:
        if asset_context.get("status") == "needs_clarification":
            needs_asset_clarification = True
            is_asset_ambiguous = True
        elif not resolved_asset_id:
            needs_asset_clarification = True
        elif confidence < 0.80:
            needs_asset_clarification = True

    if needs_asset_clarification:
        missing_fields.append("asset_ids")
        options = []
        if candidates:
            for c in candidates:
                cand_id = c.get("asset_id") or c.get("id")
                cand_name = c.get("asset_name") or c.get("name")
                if cand_id and cand_name:
                    options.append({"id": cand_id, "label": cand_name})
        widgets.append({
            "schema_version": "1.0",
            "widget_type": "asset_selector",
            "required": True,
            "multi_select": False,
            "target_parameter": "asset_ids",
            "options": options
        })

    # Check time range issues
    needs_time_clarification = False
    if requires_time:
        time_ctx = entities.get("time", {})
        if not time_ctx.get("expression_found") and not time_ctx.get("from_ts"):
            needs_time_clarification = True
            missing_fields.append("time_range")
            widgets.append({
                "schema_version": "1.0",
                "widget_type": "time_range_selector",
                "required": True,
                "target_parameter": "time_range"
            })

    # Check multi asset comparison issues (ASSET_COMPARISON)
    needs_comparison_clarification = False
    is_conflicting = False
    if primary_intent == "ASSET_COMPARISON":
        resolved_entities = entities.get("resolved_entities", {})
        asset_ids = resolved_entities.get("asset_ids", []) or asset_context.get("asset_ids", [])
        if len(asset_ids) < 2:
            needs_comparison_clarification = True
            missing_fields.append("asset_ids")
            # Populate options from assets.json filtered to same type as any already-resolved asset
            import json
            from pathlib import Path
            try:
                assets_path = Path(__file__).parent.parent.parent / "mock_server" / "data" / "assets.json"
                all_assets = json.loads(assets_path.read_text(encoding="utf-8")).get("assets", [])
                resolved_type = asset_context.get("asset_type")
                if resolved_type:
                    all_assets = [a for a in all_assets if a.get("asset_type") == resolved_type]
                selector_options = [{"id": a["asset_id"], "label": a["asset_name"]} for a in all_assets]
            except Exception:
                selector_options = []
            widgets.append({
                "schema_version": "1.0",
                "widget_type": "multi_asset_selector",
                "required": True,
                "multi_select": True,
                "target_parameter": "asset_ids",
                "options": selector_options
            })
        else:
            # Check for conflicting asset types (e.g. Pump compared to Compressor)
            assets_list = asset_context.get("assets", [])
            if len(assets_list) >= 2:
                types = {a.get("asset_type") for a in assets_list if a.get("asset_type")}
                if len(types) > 1:
                    is_conflicting = True

    # 2. Classify Gap Type
    if is_conflicting:
        gap_type = "CONFLICTING"
    elif len(widgets) > 1 or primary_intent == "REPORT_QUERY":
        gap_type = "INCOMPLETE"
    elif is_asset_ambiguous:
        gap_type = "AMBIGUOUS"
    elif len(widgets) == 1:
        gap_type = "MISSING"

    # If nothing is missing and no conflicts, we are good to proceed
    if not widgets and not is_conflicting:
        return None

    # We need clarification. Create a session in the store.
    pending_context = {
        "intent_result": intent_result,
        "asset_context": asset_context,
        "entities": entities,
        "session_context": session_context
    }
    
    clarification_id = clarification_store.create_clarification(
        conversation_id=conversation_id,
        intent=primary_intent,
        missing_fields=missing_fields,
        pending_context=pending_context,
        original_query=message,
        ttl_minutes=15
    )

    # Build the response payload
    return {
        "status": "clarification_needed",
        "response_type": "clarification",
        "clarification_id": clarification_id,
        "message": "I need a few more details to complete this request:" if not is_conflicting else "Asset types are incompatible for comparison. Please compare assets of the same type.",
        "widgets": widgets,
        "gap_type": gap_type,
        "classification": gap_type,
    }

async def process_clarification_answers(
    clarification_id: str,
    answers: Optional[Dict[str, Any]],
    message: str,
    token: str
) -> Dict[str, Any]:
    """
    Re-injects submitted clarification answers and/or natural language responses
    back into the pre-orchestration context.
    """
    clarification = clarification_store.get_clarification(clarification_id)
    if not clarification or clarification.status == "resolved":
        return {"error": "Invalid or expired clarification session."}
        
    # Mark as resolved
    clarification_store.mark_resolved(clarification_id, resolved_answers=answers)
    
    context = clarification.pending_context
    
    # 1. Process Widget Inputs if provided
    if answers:
        if "asset_ids" in answers:
            asset_ids = answers["asset_ids"]
            if isinstance(asset_ids, list) and len(asset_ids) > 0:
                context["asset_context"]["asset_id"] = asset_ids[0]
                context["asset_context"]["asset_ids"] = asset_ids
                if "resolved_entities" not in context["entities"]:
                    context["entities"]["resolved_entities"] = {}
                context["entities"]["resolved_entities"]["asset_ids"] = asset_ids
                context["entities"]["resolved_entities"]["asset_id"] = asset_ids[0]
                context["asset_context"]["resolve_method"] = "clarification_widget"
                context["asset_context"]["confidence"] = 1.0

        if "time_range" in answers:
            context["entities"]["time"] = {
                "from_ts": answers["time_range"].get("from"),
                "to_ts": answers["time_range"].get("to"),
                "expression_found": "Clarification Widget Input",
                "confidence": 1.0
            }
            
        if "confirm_asset" in answers:
            if answers["confirm_asset"]:
                # Confirmed! Keep the resolved asset from original context, bump confidence
                context["asset_context"]["confidence"] = 1.0

    # 2. Process Natural Language Refinements
    if message and message.strip() and message != "Submitted clarification parameters":
        from assistant_api.pipeline.entity_resolver import resolve_entities
        from assistant_api.pipeline.mention_parser import parse_mentions
        from assistant_api.pipeline.free_text_parser import parse_free_text
        from assistant_api.pipeline.asset_resolver import resolve_asset
        
        # Extract new constraints from user response text
        new_entities = resolve_entities(message)
        new_mentions = parse_mentions(message)
        new_candidates = parse_free_text(message).get("asset_candidates", [])
        
        # Merge time ranges if found
        if new_entities.get("time", {}).get("expression_found"):
            context["entities"]["time"] = new_entities["time"]
            
        # Re-run asset resolution under original query intents + new text inputs
        query_scope = context.get("intent_result", {}).get("query_scope", "single_asset")
        
        new_asset_context = await resolve_asset(
            token=token,
            selected_asset_id=None,
            mentions=new_mentions,
            slash_command_param=None,
            candidates=new_candidates,
            conversation_asset_id=None,
            message=message,
            intent=context["intent_result"].get("primary_intent", "UNKNOWN"),
            query_scope=query_scope,
            resolved_entities=new_entities.get("resolved_entities", {}),
        )
        
        if new_asset_context.get("status") == "resolved" and new_asset_context.get("asset_id"):
            context["asset_context"] = new_asset_context
            if "resolved_entities" not in context["entities"]:
                context["entities"]["resolved_entities"] = {}
            context["entities"]["resolved_entities"]["asset_id"] = new_asset_context["asset_id"]
            context["entities"]["resolved_entities"]["asset_ids"] = new_asset_context.get("asset_ids", [new_asset_context["asset_id"]])

    return context
