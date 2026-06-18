"""
ADVAIT Assistant API Pre-Orchestration Pipeline
Coordinates the 11-step analysis flow before calling LangGraph.
"""

from typing import Optional, Dict, Any

from assistant_api.pipeline.input_router import route_input, InputType
from assistant_api.pipeline.mention_parser import parse_mentions
from assistant_api.pipeline.slash_parser import parse_slash_command
from assistant_api.pipeline.free_text_parser import parse_free_text
from assistant_api.pipeline.session_resolver import resolve_session, resolve_conversation
from assistant_api.pipeline.asset_resolver import resolve_asset
from assistant_api.pipeline.entity_resolver import resolve_entities
from assistant_api.pipeline.intent_detector import detect_intent
from assistant_api.pipeline.permission_resolver import check_permissions
from assistant_api.pipeline.command_resolver import resolve_command
from assistant_api.pipeline.task_planner import generate_task_plan


async def run_pipeline(
    message: str,
    session_id: str,
    conversation_id: str,
    token: str,
    selected_asset_id: Optional[str] = None,
    clarification_id: Optional[str] = None,
    answers: Optional[Dict[str, Any]] = None,
    current_page: Optional[str] = None,
    on_progress: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Executes the full 11-step pre-orchestration pipeline.
    
    Args:
        message: Raw input query.
        session_id: Active session identifier.
        conversation_id: Active conversation identifier.
        token: Bearer auth token.
        selected_asset_id: Optional asset selected in UI.
        
    Returns:
        dict containing the fully-resolved context, command, and task plan.
    """
    async def emit(step_id: str, label: str, status: str, details: list = None):
        if on_progress:
            await on_progress("progress", step_id, label, status, details or [])

    # Phase 3.5 Clarification Re-entry (Skip parsing if resuming from a widget or text reply)
    if clarification_id:
        await emit("clarification_resume", "Clarification Resumer", "running", ["Restoring context from clarification answer"])
        from assistant_api.pipeline.clarification_manager import process_clarification_answers
        resumed_context = await process_clarification_answers(clarification_id, answers, message, token)
        if "error" in resumed_context:
            await emit("clarification_resume", "Clarification Resumer", "failed", ["Clarification processing failed"])
            return {"error": "clarification_failed", "detail": resumed_context["error"]}
        
        # Resume with the restored context
        intent_result = resumed_context["intent_result"]
        asset_context = resumed_context["asset_context"]
        entities = resumed_context["entities"]
        
        # Need to parse message just to get input routing
        routing = route_input(message)
        input_type = routing.input_type
        mentions = parse_mentions(message)
        parsed_slash = parse_slash_command(message) if input_type == InputType.SLASH else None
        free_text_entities = parse_free_text(message)
        session_context = await resolve_session(token)
        conversation_context = await resolve_conversation(conversation_id, token)
        primary_intent = intent_result.get("primary_intent")
        await emit("clarification_resume", "Clarification Resumer", "completed", ["Context restored successfully"])
    else:
        # Step 1: Input Routing
        await emit("input_routing", "Input Router", "running", ["Parsing query syntax"])
        routing = route_input(message)
        input_type = routing.input_type
        await emit("input_routing", "Input Router", "completed", [f"{input_type.value} detected"])
    
        # Steps 2-4: Extractors & Parsers
        await emit("parsers", "Query Parsers", "running", ["Extracting mentions, commands, and free-text candidates"])
        mentions = parse_mentions(message)
        
        parsed_slash = None
        if input_type == InputType.SLASH:
            parsed_slash = parse_slash_command(message)
            
        free_text_entities = parse_free_text(message)
        
        parser_details = []
        if mentions:
            parser_details.append(f"Mentions: {', '.join(mentions)}")
        if parsed_slash:
            parser_details.append(f"Command: {parsed_slash.get('command')}")
        if free_text_entities.get("asset_candidates"):
            parser_details.append(f"Candidates: {', '.join(free_text_entities['asset_candidates'])}")
        if not parser_details:
            parser_details.append("No explicit targets/commands found")
        await emit("parsers", "Query Parsers", "completed", parser_details)
        
        # Step 5: Session Context Resolution
        await emit("session_resolver", "Session Context Resolver", "running", ["Resolving user profile credentials"])
        session_context = await resolve_session(token)
        if "error" in session_context:
            await emit("session_resolver", "Session Context Resolver", "failed", ["Invalid session token"])
            return {"error": session_context["error"], "session_context": session_context}
            
        # Retrieve conversation history context if available
        conversation_context = await resolve_conversation(conversation_id, token)
        conversation_asset_id = conversation_context.get("active_asset_id") if "error" not in conversation_context else None
        await emit("session_resolver", "Session Context Resolver", "completed", [
            f"User = {session_context.get('user_name')}",
            f"Site = {session_context.get('site_id')}"
        ])
        
        # Step 6: Entity & Time Resolution
        await emit("entity_resolution", "Entity & Time Resolver", "running", ["Resolving chronological bounds"])
        entities = resolve_entities(message)
        time_window = entities.get("time", {})
        time_details = []
        if time_window.get("expression_found"):
            time_details.append(f"Time Range: {time_window['expression_found']}")
            time_details.append(f"From: {time_window['from_ts']}")
            time_details.append(f"To: {time_window['to_ts']}")
        else:
            time_details.append("No chronological bounds specified")
        await emit("entity_resolution", "Entity & Time Resolver", "completed", time_details)
        
        # Step 7: Intent Detection (Slash-First, LLM-Primary)
        await emit("intent_detection", "Intent Detection Service", "running", ["Calling Gemini to classify intent..."])
        intent_result = await detect_intent(
            message,
            parsed_slash=parsed_slash,
            session_context=session_context,
            conversation_context=conversation_context,
            selected_asset_id=selected_asset_id,
        )
        primary_intent = intent_result["primary_intent"]
        query_scope = intent_result.get("query_scope", "single_asset")
        await emit("intent_detection", "Intent Detection Service", "completed", [
            f"Intent: {primary_intent} (Confidence: {intent_result.get('confidence', 0.0)})"
        ])
    
        # Reconcile scope mismatch (Intent Scope wins) using standard ScopeType enum
        from assistant_api.models import ScopeType
        resolved_entities = entities.get("resolved_entities", {})
        if query_scope:
            norm_scope = query_scope.upper()
            if norm_scope == "SINGLE_ASSET":
                norm_scope = "ASSET"
            try:
                scope_enum = ScopeType(norm_scope)
                resolved_entities["scope"] = scope_enum.value
            except ValueError:
                resolved_entities["scope"] = ScopeType.ASSET.value
    
        # Step 8: Asset Context Resolution (With precedence, query scope check and ambiguity check)
        slash_command_param = parsed_slash.get("arguments") if parsed_slash else None
        asset_context = await resolve_asset(
            token=token,
            selected_asset_id=selected_asset_id,
            mentions=mentions,
            slash_command_param=slash_command_param,
            candidates=free_text_entities["asset_candidates"],
            conversation_asset_id=conversation_asset_id,
            message=message,
            parsed_slash=parsed_slash,
            intent=primary_intent,
            query_scope=query_scope,
            resolved_entities=resolved_entities,
            current_page=current_page,
        )
    
        # Layer 2: LLM Ambiguity Resolution (Only run if Layer 1 resolver returned ambiguity)
        if asset_context.get("status") == "needs_clarification" and "candidates" in asset_context:
            from assistant_api.pipeline.ambiguity_resolver import resolve_ambiguity
            import httpx
            from assistant_api.config import MOCK_SERVER_URL
            
            history = conversation_context.get("messages", []) if isinstance(conversation_context, dict) else []
            llm_res = await resolve_ambiguity(
                query=message,
                candidates=asset_context["candidates"],
                conversation_history=history,
                current_page=current_page,
            )
            resolved_id = llm_res.get("resolved_asset_id")
            confidence = llm_res.get("confidence", 0.0)
            
            if resolved_id and confidence >= 0.80:
                url = f"{MOCK_SERVER_URL}/api/v1/assets/{resolved_id}"
                try:
                    async with httpx.AsyncClient(timeout=3.0) as client:
                        resp = await client.get(url, headers={"Authorization": f"Bearer {token}"})
                        if resp.status_code == 200:
                            top = resp.json()
                            asset_context = {
                                "status": "resolved",
                                "asset_id": top["asset_id"],
                                "resolved_asset": top["asset_id"],
                                "asset_ids": [top["asset_id"]],
                                "asset_name": top["asset_name"],
                                "asset_names": [top["asset_name"]],
                                "asset_type": top.get("asset_type"),
                                "unit_id": top.get("unit_id"),
                                "asset_scope": "single_asset",
                                "resolve_method": "llm_disambiguation",
                                "resolution_strategy": f"LLM Ambiguity Resolution: {llm_res.get('reason')}",
                                "resolution_source": "llm_disambiguation",
                                "confidence": confidence,
                                "assets": [{
                                    "asset_id": top["asset_id"],
                                    "asset_name": top["asset_name"],
                                    "asset_type": top.get("asset_type"),
                                    "unit_id": top.get("unit_id"),
                                    "resolve_method": "llm_disambiguation",
                                    "resolution_strategy": "LLM Ambiguity Resolution",
                                    "confidence": confidence,
                                }],
                                "comparison_mode": False,
                            }
                            if "resolved_entities" not in entities:
                                entities["resolved_entities"] = {}
                            entities["resolved_entities"]["asset_id"] = top["asset_id"]
                            entities["resolved_entities"]["asset_ids"] = [top["asset_id"]]
                except Exception:
                    pass

        # Reconcile scope mismatch (Intent Scope wins) using standard ScopeType enum
        from assistant_api.models import ScopeType
        resolved_entities = entities.get("resolved_entities", {})
        if query_scope:
            norm_scope = query_scope.upper()
            if norm_scope == "SINGLE_ASSET":
                norm_scope = "ASSET"
            try:
                scope_enum = ScopeType(norm_scope)
                resolved_entities["scope"] = scope_enum.value
            except ValueError:
                resolved_entities["scope"] = ScopeType.ASSET.value
    
        # Step 8: Asset Context Resolution
        await emit("asset_resolver", "Asset Resolver", "running", ["Resolving target asset context"])
        slash_command_param = parsed_slash.get("arguments") if parsed_slash else None
        asset_context = await resolve_asset(
            token=token,
            selected_asset_id=selected_asset_id,
            mentions=mentions,
            slash_command_param=slash_command_param,
            candidates=free_text_entities["asset_candidates"],
            conversation_asset_id=conversation_asset_id,
            message=message,
            parsed_slash=parsed_slash,
            intent=primary_intent,
            query_scope=query_scope,
            resolved_entities=resolved_entities,
            current_page=current_page,
        )
    
        # Layer 2: LLM Ambiguity Resolution (Only run if Layer 1 resolver returned ambiguity)
        if asset_context.get("status") == "needs_clarification" and "candidates" in asset_context:
            await emit("asset_resolver", "Asset Resolver", "running", ["LLM disambiguating candidate assets..."])
            from assistant_api.pipeline.ambiguity_resolver import resolve_ambiguity
            import httpx
            from assistant_api.config import MOCK_SERVER_URL
            
            history = conversation_context.get("messages", []) if isinstance(conversation_context, dict) else []
            llm_res = await resolve_ambiguity(
                query=message,
                candidates=asset_context["candidates"],
                conversation_history=history,
                current_page=current_page,
            )
            resolved_id = llm_res.get("resolved_asset_id")
            confidence = llm_res.get("confidence", 0.0)
            
            if resolved_id and confidence >= 0.80:
                url = f"{MOCK_SERVER_URL}/api/v1/assets/{resolved_id}"
                try:
                    async with httpx.AsyncClient(timeout=3.0) as client:
                        resp = await client.get(url, headers={"Authorization": f"Bearer {token}"})
                        if resp.status_code == 200:
                            top = resp.json()
                            asset_context = {
                                "status": "resolved",
                                "asset_id": top["asset_id"],
                                "resolved_asset": top["asset_id"],
                                "asset_ids": [top["asset_id"]],
                                "asset_name": top["asset_name"],
                                "asset_names": [top["asset_name"]],
                                "asset_type": top.get("asset_type"),
                                "unit_id": top.get("unit_id"),
                                "asset_scope": "single_asset",
                                "resolve_method": "llm_disambiguation",
                                "resolution_strategy": f"LLM Ambiguity Resolution: {llm_res.get('reason')}",
                                "resolution_source": "llm_disambiguation",
                                "confidence": confidence,
                                "assets": [{
                                    "asset_id": top["asset_id"],
                                    "asset_name": top["asset_name"],
                                    "asset_type": top.get("asset_type"),
                                    "unit_id": top.get("unit_id"),
                                    "resolve_method": "llm_disambiguation",
                                    "resolution_strategy": "LLM Ambiguity Resolution",
                                    "confidence": confidence,
                                }],
                                "comparison_mode": False,
                            }
                            if "resolved_entities" not in entities:
                                entities["resolved_entities"] = {}
                            entities["resolved_entities"]["asset_id"] = top["asset_id"]
                            entities["resolved_entities"]["asset_ids"] = [top["asset_id"]]
                except Exception:
                    pass
        await emit("asset_resolver", "Asset Resolver", "completed", [
            f"Asset ID = {asset_context.get('asset_id') or 'None'}",
            f"Resolve Method = {asset_context.get('resolve_method') or 'None'}"
        ])

    # Extract time_context and resolved_entities for downstream consumption
    resolved_entities = entities.get("resolved_entities", {}) if entities else {}
    time_context = entities.get("time", {}) if entities else {}

    # Banner generation logic for confidence between 0.80 and 0.95
    resolution_banner = None
    if 0.80 <= asset_context.get("confidence", 1.0) < 0.95 and asset_context.get("asset_id"):
        asset_name = asset_context.get("asset_name") or "Asset"
        res_source = asset_context.get("resolution_source", "unknown").replace("_", " ")
        if "trend" in message.lower() or primary_intent == "TREND_QUERY":
            resolution_banner = f"Showing {asset_name} trends (auto-resolved from {res_source})"
        elif "alarm" in message.lower() or primary_intent == "ALARM_QUERY":
            resolution_banner = f"Showing {asset_name} alarms (auto-resolved from {res_source})"
        else:
            resolution_banner = f"Showing {asset_name} details (auto-resolved from {res_source})"
    
    # Step 8.5: Phase 3.5 Clarification Manager
    if not clarification_id:
        from assistant_api.pipeline.clarification_manager import check_clarification_needs
        clarification_payload = check_clarification_needs(
            message=message,
            intent_result=intent_result,
            asset_context=asset_context,
            entities=entities,
            session_context=session_context,
            conversation_id=conversation_id,
        )
        
        if clarification_payload:
            await emit("clarification_manager", "Clarification Manager", "completed", ["Clarification required"])
            return {
                "status": "needs_clarification",
                "response_type": clarification_payload["response_type"],
                "clarification_id": clarification_payload["clarification_id"],
                "clarification_message": clarification_payload["message"],
                "widgets": clarification_payload["widgets"],
                "gap_type": clarification_payload.get("gap_type"),
                "classification": clarification_payload.get("classification"),
                "input_type": input_type,
                "mentions": mentions,
                "parsed_slash": parsed_slash,
                "free_text_entities": free_text_entities,
                "session_context": session_context,
                "conversation_context": conversation_context,
                "asset_context": asset_context,
                "permissions": {"authorized": True, "reason": "Bypassed for clarification prompt."},
                "entities": entities,
                "intent_result": intent_result,
                "command": {"command_name": None, "arguments": {}},
                "task_plan": {"plan_status": "needs_clarification"}
            }

    # Step 9: Permission Check (Run once, fully informed of intent and target asset context)
    await emit("permission_resolver", "Permission Guard", "running", ["Verifying user authorization constraints"])
    permissions = check_permissions(session_context, asset_context, primary_intent)
    if not permissions.get("authorized", False):
        await emit("permission_resolver", "Permission Guard", "failed", [
            f"Access evaluation: DENIED",
            f"Reason: {permissions.get('reason')}"
        ])
        return {
            "status": "blocked_by_permissions",
            "input_type": input_type,
            "mentions": mentions,
            "parsed_slash": parsed_slash,
            "free_text_entities": free_text_entities,
            "session_context": session_context,
            "conversation_context": conversation_context,
            "asset_context": asset_context,
            "permissions": permissions,
            "entities": entities,
            "intent_result": intent_result,
            "command": {"command_name": None, "arguments": {}},
            "task_plan": {
                "intent": primary_intent,
                "asset_id": asset_context.get("asset_id"),
                "site_id": session_context.get("site_id"),
                "time_range": {},
                "required_agents": [],
                "user_role": session_context.get("role"),
                "conversation_id": conversation_id,
                "plan_steps": [],
                "plan_status": "blocked_by_permissions",
                "reason": permissions.get("reason")
            }
        }
    await emit("permission_resolver", "Permission Guard", "completed", [
        "Access evaluation: GRANTED",
        f"Reason: {permissions.get('reason')}"
    ])
    
    # Step 10: Command Resolution
    await emit("command_resolver", "Command Resolver", "running", ["Resolving command signature and parameters"])
    command = resolve_command(
        input_type=input_type.value,
        slash_command=parsed_slash,
        intent=primary_intent,
        asset=asset_context,
        time=time_context,
        free_text_entities=free_text_entities,
        resolved_entities=resolved_entities,
    )
    await emit("command_resolver", "Command Resolver", "completed", [
        f"Resolved Command: {command.get('command_name') or 'None'}"
    ])
    
    # Step 11: Task Planning (Generates Unified Handoff Contract)
    await emit("task_planner", "Task Planner", "running", ["Compiling handoff execution itinerary"])
    task_plan = generate_task_plan(
        intent_result=intent_result,
        command=command,
        permissions=permissions,
        session_context=session_context,
        asset_context=asset_context,
        conversation_id=conversation_id,
        time_context=time_context,
        resolved_entities=resolved_entities,
    )
    await emit("task_planner", "Task Planner", "completed", [
        f"Execution Plan: {len(task_plan.get('execution_plan', []))} task(s) compiled"
    ])
    
    # Step 11b: Write active asset back to conversation store for multi-turn carryover
    resolved_asset_id = asset_context.get("asset_id")
    if resolved_asset_id:
        from assistant_api.pipeline.session_resolver import update_conversation
        await update_conversation(
            conversation_id=conversation_id,
            token=token,
            active_asset_id=resolved_asset_id,
            last_intent=primary_intent,
        )
    
    return {
        "status": "ok",
        "input_type": input_type,
        "mentions": mentions,
        "parsed_slash": parsed_slash,
        "free_text_entities": free_text_entities,
        "session_context": session_context,
        "conversation_context": conversation_context,
        "asset_context": asset_context,
        "entities": entities,
        "intent_result": intent_result,
        "permissions": permissions,
        "command": command,
        "task_plan": task_plan,
        "resolution_banner": resolution_banner,
    }
