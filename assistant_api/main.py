"""
ADVAIT Assistant API — Main Application Entry Point

FastAPI gateway running on port 8000.
Coordinates requests through the 11-step Pre-Orchestration Pipeline.

Run with:
    uvicorn assistant_api.main:app --reload --port 8000
"""

import uuid
import logging
import json
import asyncio
from datetime import datetime, timezone
from typing import Dict, Any

import os
from fastapi import FastAPI, Request, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, HTMLResponse, StreamingResponse

from assistant_api.config import CORS_ORIGINS, SERVICE_NAME
from assistant_api.models import ChatRequest, ChatResponse, SourceReference
from assistant_api.pipeline import run_pipeline
from assistant_api.pipeline.session_resolver import resolve_session
from assistant_api.services import MentionService, CommandService
from assistant_api.orchestrator import orchestrate_query

# Instantiate singleton services
mention_service = MentionService()
command_service = CommandService()


# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(SERVICE_NAME)

# ---------------------------------------------------------------------------
# FastAPI App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="ADVAIT Assistant API",
    description=(
        "Gateway service for the ADVAIT AI Assistant. "
        "Accepts natural language queries, resolves context, classifies intent, "
        "and orchestrates agent calls against the ADVAIT data platform."
    ),
    version="0.2.0-pipeline",
    docs_url="/docs",
    redoc_url="/redoc",
)

# ---------------------------------------------------------------------------
# CORS Middleware
# ---------------------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _get_bearer_token(request: Request, request_id: str) -> str:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        logger.warning("Missing or invalid Authorization header | request_id=%s", request_id)
        raise HTTPException(
            status_code=401,
            detail={
                "error_code": "UNAUTHORIZED",
                "message": "Authorization header missing or not Bearer format.",
                "request_id": request_id,
            },
        )
    return auth_header.split("Bearer ", 1)[1].strip()


# ---------------------------------------------------------------------------
# Autocomplete Endpoints
# ---------------------------------------------------------------------------
@app.get("/assistant/mentions", tags=["Autocomplete"])
@app.get("/mentions", tags=["Autocomplete"])
async def get_mentions(request: Request, q: str = ""):
    """
    Returns permission-filtered active asset mentions matching query 'q'.
    Example: GET /assistant/mentions?q=comp
    """
    request_id = str(uuid.uuid4())
    token = _get_bearer_token(request, request_id)
    
    session = await resolve_session(token)
    if "error" in session:
        if session["error"] == "mock_server_unreachable":
            raise HTTPException(
                status_code=503,
                detail={"error_code": "MOCK_SERVER_UNREACHABLE", "message": "Mock API server is not running."}
            )
        raise HTTPException(
            status_code=401,
            detail={"error_code": "SESSION_RESOLVE_FAILED", "message": "Invalid session token."}
        )
        
    user_id = session.get("user_id", "UNKNOWN")
    role = session.get("role", "UNKNOWN")
    
    return await mention_service.search_assets(token, q, user_id, role)


@app.get("/assistant/commands", tags=["Autocomplete"])
@app.get("/commands", tags=["Autocomplete"])
async def get_commands(request: Request):
    """
    Returns permission-filtered list of available slash commands for the user session.
    """
    request_id = str(uuid.uuid4())
    token = _get_bearer_token(request, request_id)
    
    session = await resolve_session(token)
    if "error" in session:
        if session["error"] == "mock_server_unreachable":
            raise HTTPException(
                status_code=503,
                detail={"error_code": "MOCK_SERVER_UNREACHABLE", "message": "Mock API server is not running."}
            )
        raise HTTPException(
            status_code=401,
            detail={"error_code": "SESSION_RESOLVE_FAILED", "message": "Invalid session token."}
        )
        
    user_id = session.get("user_id", "UNKNOWN")
    role = session.get("role", "UNKNOWN")
    permissions = session.get("permissions", {})
    
    return command_service.get_available_commands(permissions, user_id, role)



# ---------------------------------------------------------------------------
# Health Check & Playground UI — GET / & GET /health
# ---------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse, tags=["Playground"])
async def serve_playground():
    """
    Serves the interactive HTML Chat Playground.
    """
    html_path = os.path.join(os.path.dirname(__file__), "playground.html")
    if os.path.exists(html_path):
        with open(html_path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h1>Playground HTML file not found</h1>", status_code=404)


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return Response(status_code=204)

@app.get("/health", tags=["Health"])
async def health_check():
    """
    Confirms the assistant API is online.
    Use this in Postman to verify the server is running before testing /assistant/chat.
    """
    return {
        "status": "ok",
        "service": SERVICE_NAME,
        "version": "0.2.0-pipeline",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# ---------------------------------------------------------------------------
# Main Chat Endpoint — POST /assistant/chat
# ---------------------------------------------------------------------------
@app.post("/assistant/chat", response_model=ChatResponse, tags=["Assistant"])
async def assistant_chat(request: Request, body: ChatRequest):
    """
    Primary entry point for all assistant queries.
    Passes queries through the 11-step pre-orchestration pipeline.
    """
    request_id = str(uuid.uuid4())
    conversation_id = body.conversation_id or str(uuid.uuid4())

    msg = body.message
    if not msg and body.clarification_id:
        from assistant_api.services.clarification_store import clarification_store
        clar = clarification_store.get_clarification(body.clarification_id)
        if clar:
            msg = clar.original_query

    logger.info(
        "Incoming request | request_id=%s | session=%s | conversation=%s | message=%s",
        request_id, body.session_id, conversation_id, (msg or "")[:80],
    )

    # Extract Bearer token from Authorization header
    token = _get_bearer_token(request, request_id)

    # Run the 11-step pipeline
    logger.info("Executing 11-step pipeline for request_id=%s", request_id)
    try:
        pipeline_result = await run_pipeline(
            message=msg,
            session_id=body.session_id,
            conversation_id=conversation_id,
            token=token,
            selected_asset_id=body.selected_asset_id,
            clarification_id=body.clarification_id,
            answers=body.answers,
            current_page=body.current_page,
        )
    except Exception as e:
        logger.error(f"Pipeline crashed for request_id={request_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error_code": "PIPELINE_CRASH",
                "message": f"Internal pipeline error: {str(e)}",
                "request_id": request_id,
            }
        )

    # Handle pipeline connection or session resolution errors
    if "error" in pipeline_result:
        error_code = pipeline_result["error"]
        session_ctx = pipeline_result.get("session_context", {})
        
        if error_code == "mock_server_unreachable":
            logger.error("Pipeline failed: Mock server unreachable | request_id=%s", request_id)
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "MOCK_SERVER_UNREACHABLE",
                    "message": f"Mock API server (port 8001) is not running. Please start it. {session_ctx.get('detail', '')}",
                    "request_id": request_id,
                },
            )
            
        logger.warning("Pipeline failed: Session resolve failed | request_id=%s | error=%s", request_id, error_code)
        raise HTTPException(
            status_code=401,
            detail={
                "error_code": "SESSION_RESOLVE_FAILED",
                "message": f"Could not resolve session. Check your token. Error: {error_code}",
                "request_id": request_id,
            },
        )

    # Check for clarification needs first
    if pipeline_result.get("status") == "needs_clarification":
        return ChatResponse(
            response_text=pipeline_result.get("clarification_message", "I need a few more details to complete this request:"),
            sources=[],
            suggested_actions=[],
            primary_intent="UNKNOWN",
            secondary_intents=[],
            visualization_intent="NONE",
            resolved_asset_id=None,
            candidates=pipeline_result.get("asset_context", {}).get("candidates"),
            session_id=body.session_id,
            conversation_id=conversation_id,
            request_id=request_id,
            status="clarification_needed",
            response_type=pipeline_result.get("response_type", "clarification"),
            widgets=pipeline_result.get("widgets", []),
            clarification_id=pipeline_result.get("clarification_id"),
            gap_type=pipeline_result.get("gap_type"),
            classification=pipeline_result.get("classification"),
            pipeline_trace=pipeline_result,
            activity_trace=_build_activity_trace(pipeline_result),
        )

    asset_ctx = pipeline_result["asset_context"]
    intent_res = pipeline_result["intent_result"]
    permissions_res = pipeline_result["permissions"]

    # Trigger Phase 4 LangGraph Orchestrator simulation if authorized
    orchestrator_trace = None
    if permissions_res.get("authorized", False) and pipeline_result.get("status") == "ok":
        task_plan = pipeline_result["task_plan"]
        primary_intent = intent_res.get("primary_intent")
        resolved_entities_tp = task_plan.get("resolved_entities", {})
        
        logger.info("Executing orchestrator simulator for request_id=%s", request_id)
        try:
            orchestrator_trace = await orchestrate_query(
                intent=primary_intent,
                asset_id=asset_ctx.get("asset_id"),
                time_range=task_plan.get("time_range"),
                query_text=body.message,
                user_role=pipeline_result["session_context"].get("role"),
                token=token,
                conversation_id=conversation_id,
                execution_plan=task_plan.get("execution_plan"),
                reasoning_mode=task_plan.get("reasoning_mode"),
                scope=resolved_entities_tp.get("scope"),
                asset_type=resolved_entities_tp.get("asset_type"),
                compliance_status=resolved_entities_tp.get("compliance_status"),
                compliance_reference=resolved_entities_tp.get("compliance_reference"),
                filters=resolved_entities_tp.get("filters", []),
                asset_ids=asset_ctx.get("asset_ids"),
                visualization_intent=intent_res.get("visualization_intent"),
            )
            pipeline_result["orchestrator_trace"] = orchestrator_trace
        except Exception as e:
            logger.error(f"Orchestrator simulator crashed for request_id={request_id}: {e}", exc_info=True)
            pipeline_result["orchestrator_trace"] = {"status": "FAILED", "error": str(e)}

    # Build sources and suggested actions
    sources = _build_sources(pipeline_result)
    suggested_actions = _build_suggested_actions(pipeline_result)

    # Issue 10 fix: Extract the synthesized answer from the orchestrator response package.
    # Do NOT use the pipeline trace report as the primary user-facing response.
    orch_trace = pipeline_result.get("orchestrator_trace") or {}
    delivery_payload = orch_trace.get("delivery_payload") or {}
    payload = delivery_payload.get("payload") or {} if delivery_payload else {}

    # Primary source: delivery_payload answer
    final_answer = payload.get("answer") if payload else None

    # Secondary source: response_package from synthesis node
    if not final_answer:
        response_pkg = orch_trace.get("response_package") or {}
        final_answer = response_pkg.get("answer") if response_pkg else None

    # Tertiary source: reasoning_package summary (analytical queries)
    if not final_answer:
        reasoning_pkg = orch_trace.get("reasoning_package") or {}
        ans_obj = reasoning_pkg.get("answer") or {}
        final_answer = ans_obj.get("summary") if ans_obj else None

    # Last-resort fallback to indicate orchestrator did not produce an answer
    if not final_answer:
        final_answer = "The assistant pipeline completed but did not produce a synthesized answer. Please check the debug_trace for details."

    # Build the developer trace separately — never overwrite user-facing answer
    pipeline_report = _build_pipeline_report(pipeline_result, request_id, body.message)

    status = "ok"
    if not permissions_res.get("authorized", False):
        status = "error"

    return ChatResponse(
        response_text=final_answer,
        sources=sources,
        suggested_actions=suggested_actions,
        primary_intent=intent_res.get("primary_intent"),
        secondary_intents=intent_res.get("secondary_intents", []),
        visualization_intent=intent_res.get("visualization_intent"),
        resolved_asset_id=asset_ctx.get("asset_id"),
        asset_scope=asset_ctx.get("asset_scope"),
        session_id=body.session_id,
        conversation_id=conversation_id,
        request_id=request_id,
        status=status,
        resolution_banner=pipeline_result.get("resolution_banner"),
        pipeline_trace=pipeline_result,
        activity_trace=_build_activity_trace(pipeline_result),
        debug_trace=pipeline_report,
    )


@app.post("/assistant/chat/stream", tags=["Assistant"])
async def assistant_chat_stream(request: Request, body: ChatRequest):
    """
    Stream progress updates and final response for assistant queries.
    """
    request_id = str(uuid.uuid4())
    conversation_id = body.conversation_id or str(uuid.uuid4())
    token = _get_bearer_token(request, request_id)
    
    msg = body.message
    if not msg and body.clarification_id:
        from assistant_api.services.clarification_store import clarification_store
        clar = clarification_store.get_clarification(body.clarification_id)
        if clar:
            msg = clar.original_query
            
    queue = asyncio.Queue()
    
    async def put_progress(event_type: str, step_id: str, label: str, status: str, details: list = None):
        await queue.put({
            "event": "progress",
            "step": step_id,
            "label": label,
            "status": status,
            "details": details or []
        })

    async def execute_task():
        try:
            # 1. Run Pipeline with progress reporting
            pipeline_result = await run_pipeline(
                message=msg,
                session_id=body.session_id,
                conversation_id=conversation_id,
                token=token,
                selected_asset_id=body.selected_asset_id,
                clarification_id=body.clarification_id,
                answers=body.answers,
                current_page=body.current_page,
                on_progress=put_progress
            )
            
            if "error" in pipeline_result:
                error_code = pipeline_result["error"]
                await queue.put({
                    "event": "error",
                    "error_code": "SESSION_RESOLVE_FAILED" if error_code != "mock_server_unreachable" else "MOCK_SERVER_UNREACHABLE",
                    "message": f"Pipeline failed: {error_code}"
                })
                await queue.put(None)
                return

            # Check for clarification needs first
            if pipeline_result.get("status") == "needs_clarification":
                res = ChatResponse(
                    response_text=pipeline_result.get("clarification_message", "I need a few more details to complete this request:"),
                    sources=[],
                    suggested_actions=[],
                    primary_intent="UNKNOWN",
                    secondary_intents=[],
                    visualization_intent="NONE",
                    resolved_asset_id=None,
                    candidates=pipeline_result.get("asset_context", {}).get("candidates"),
                    session_id=body.session_id,
                    conversation_id=conversation_id,
                    request_id=request_id,
                    status="clarification_needed",
                    response_type=pipeline_result.get("response_type", "clarification"),
                    widgets=pipeline_result.get("widgets", []),
                    clarification_id=pipeline_result.get("clarification_id"),
                    gap_type=pipeline_result.get("gap_type"),
                    classification=pipeline_result.get("classification"),
                    pipeline_trace=pipeline_result,
                    activity_trace=_build_activity_trace(pipeline_result),
                )
                await queue.put({"event": "result", "payload": res.model_dump()})
                await queue.put(None)
                return

            asset_ctx = pipeline_result["asset_context"]
            intent_res = pipeline_result["intent_result"]
            permissions_res = pipeline_result["permissions"]

            # Trigger Phase 4 LangGraph Orchestrator simulation if authorized
            orchestrator_trace = None
            if permissions_res.get("authorized", False) and pipeline_result.get("status") == "ok":
                task_plan = pipeline_result["task_plan"]
                primary_intent = intent_res.get("primary_intent")
                resolved_entities_tp = task_plan.get("resolved_entities", {})
                
                try:
                    orchestrator_trace = await orchestrate_query(
                        intent=primary_intent,
                        asset_id=asset_ctx.get("asset_id"),
                        time_range=task_plan.get("time_range"),
                        query_text=msg,
                        user_role=pipeline_result["session_context"].get("role"),
                        token=token,
                        conversation_id=conversation_id,
                        execution_plan=task_plan.get("execution_plan"),
                        reasoning_mode=task_plan.get("reasoning_mode"),
                        scope=resolved_entities_tp.get("scope"),
                        asset_type=resolved_entities_tp.get("asset_type"),
                        compliance_status=resolved_entities_tp.get("compliance_status"),
                        compliance_reference=resolved_entities_tp.get("compliance_reference"),
                        filters=resolved_entities_tp.get("filters", []),
                        asset_ids=asset_ctx.get("asset_ids"),
                        visualization_intent=intent_res.get("visualization_intent"),
                        on_progress=put_progress
                    )
                    pipeline_result["orchestrator_trace"] = orchestrator_trace
                except Exception as e:
                    logger.error(f"Orchestrator simulator crashed: {e}", exc_info=True)
                    pipeline_result["orchestrator_trace"] = {"status": "FAILED", "error": str(e)}

            # Build final response
            sources = _build_sources(pipeline_result)
            suggested_actions = _build_suggested_actions(pipeline_result)

            orch_trace = pipeline_result.get("orchestrator_trace") or {}
            delivery_payload = orch_trace.get("delivery_payload") or {}
            payload = delivery_payload.get("payload") or {} if delivery_payload else {}
            final_answer = payload.get("answer") if payload else None

            if not final_answer:
                response_pkg = orch_trace.get("response_package") or {}
                final_answer = response_pkg.get("answer") if response_pkg else None

            if not final_answer:
                reasoning_pkg = orch_trace.get("reasoning_package") or {}
                ans_obj = reasoning_pkg.get("answer") or {}
                final_answer = ans_obj.get("summary") if ans_obj else None

            if not final_answer:
                final_answer = "The assistant pipeline completed but did not produce a synthesized answer. Please check the debug_trace for details."

            pipeline_report = _build_pipeline_report(pipeline_result, request_id, msg)
            status = "ok" if permissions_res.get("authorized", False) else "error"

            res = ChatResponse(
                response_text=final_answer,
                sources=sources,
                suggested_actions=suggested_actions,
                primary_intent=intent_res.get("primary_intent"),
                secondary_intents=intent_res.get("secondary_intents", []),
                visualization_intent=intent_res.get("visualization_intent"),
                resolved_asset_id=asset_ctx.get("asset_id"),
                asset_scope=asset_ctx.get("asset_scope"),
                session_id=body.session_id,
                conversation_id=conversation_id,
                request_id=request_id,
                status=status,
                resolution_banner=pipeline_result.get("resolution_banner"),
                pipeline_trace=pipeline_result,
                activity_trace=_build_activity_trace(pipeline_result),
                debug_trace=pipeline_report,
            )
            await queue.put({"event": "result", "payload": res.model_dump()})
        except Exception as e:
            logger.error(f"Error in stream execution task: {e}", exc_info=True)
            await queue.put({"event": "error", "error_code": "INTERNAL_ERROR", "message": str(e)})
        finally:
            await queue.put(None)

    # Start the task in background
    asyncio.create_task(execute_task())

    async def sse_generator():
        while True:
            item = await queue.get()
            if item is None:
                break
            yield f"data: {json.dumps(item)}\n\n"

    return StreamingResponse(sse_generator(), media_type="text/event-stream")



# ---------------------------------------------------------------------------
# Helper Formatters
# ---------------------------------------------------------------------------
def _build_sources(pipeline_res: dict) -> list[SourceReference]:
    """Generates trace references for all resolved pipeline layers."""
    sources = []
    
    # Session Resolver trace
    session = pipeline_res.get("session_context")
    if session and "error" not in session:
        sources.append(
            SourceReference(
                source_type="session",
                label=f"Session Profile ({session.get('role', 'User')})",
                reference_id=session.get("session_id"),
                detail=f"Resolved user '{session.get('user_name')}' for site '{session.get('site_id')}'",
            )
        )

    # Asset trace
    asset = pipeline_res.get("asset_context")
    if asset and asset.get("asset_id"):
        sources.append(
            SourceReference(
                source_type="asset",
                label=f"Asset Context ({asset.get('asset_id')})",
                reference_id=asset.get("asset_id"),
                detail=f"Resolved via {asset.get('resolve_method')} (Unit: {asset.get('unit_id')})",
            )
        )

    # Entity/Time trace
    entities = pipeline_res.get("entities")
    if entities and "time" in entities:
        time_window = entities["time"]
        if time_window and time_window.get("expression_found"):
            sources.append(
                SourceReference(
                    source_type="time",
                    label="Time Range Resolver",
                    detail=f"Parsed '{time_window['expression_found']}' to bounds {time_window['from_ts']} - {time_window['to_ts']}",
                )
            )

    # Orchestrator normalized trace context extraction
    orch_trace = pipeline_res.get("orchestrator_trace") or {}
    normalized = orch_trace.get("normalized_context") or {}
    
    # Append alarms as sources
    for idx, al in enumerate(normalized.get("alarms", [])):
        alarm_id = al.get("source_id") or al.get("alarm_id") or f"ALM-{idx+1:03d}"
        desc = al.get("description") or "Alarm Triggered"
        severity = al.get("severity") or "unknown"
        sources.append(
            SourceReference(
                source_type="alarm",
                label=f"Alarm: {desc} ({severity})",
                reference_id=alarm_id,
                detail=f"Asset: {al.get('asset_id') or 'Site'} | Triggered: {al.get('timestamp')}",
            )
        )

    # Append documents as sources
    for idx, doc in enumerate(normalized.get("documents", [])):
        doc_id = doc.get("source_id") or doc.get("document_id") or f"DOC-{idx+1:03d}"
        source = doc.get("source") or "Document Reference"
        sources.append(
            SourceReference(
                source_type="document",
                label=f"Document: {source}",
                reference_id=doc_id,
                detail=f"Page {doc.get('page') or 'N/A'} | Asset: {doc.get('asset_id') or 'Site'}",
            )
        )

    # Append work orders as sources
    for idx, wo in enumerate(normalized.get("work_orders", [])):
        wo_id = wo.get("wo_id") or f"WO-{idx+1:03d}"
        desc = wo.get("description") or "Work Order"
        status = wo.get("status") or "unknown"
        sources.append(
            SourceReference(
                source_type="work_order",
                label=f"Work Order: {desc} ({status})",
                reference_id=wo_id,
                detail=f"Priority: {wo.get('priority')} | Assigned: {wo.get('assigned_to')}",
            )
        )

    return sources


def _build_suggested_actions(pipeline_res: dict) -> list[str]:
    """Suggests next steps based on intent, plan status, and permissions."""
    task_plan = pipeline_res["task_plan"]
    permissions = pipeline_res["permissions"]

    if not permissions.get("authorized", False):
        return ["Request access from site administrator", "Try querying another asset or unit"]

    # Prioritize response package follow up questions
    orch_trace = pipeline_res.get("orchestrator_trace") or {}
    response_pkg = orch_trace.get("response_package") or {}
    follow_ups = response_pkg.get("follow_up_questions") or []
    
    if follow_ups:
        actions = []
        for fu in follow_ups:
            if isinstance(fu, dict):
                actions.append(fu.get("question"))
            else:
                actions.append(getattr(fu, "question"))
        return actions

    # Intent-based dynamic suggested actions fallback
    primary_intent = pipeline_res.get("intent_result", {}).get("primary_intent") or "UNKNOWN"
    if primary_intent == "ALARM_QUERY":
        return ["Show alarm sequence", "Review recent maintenance records"]
    elif primary_intent == "TREND_QUERY":
        return ["Show vibration trend", "Verify sensor calibration status"]
    elif primary_intent == "DIAGNOSTIC_RCA":
        return ["Run RCA analysis", "Check safety limit thresholds"]
    elif primary_intent == "DOCUMENT_QUERY":
        return ["Open document reference", "Check for updated compliance checklist"]
    elif primary_intent == "ASSET_DETAILS":
        return ["Show asset profile", "Verify active telemetry status"]
    elif primary_intent == "ASSET_DISCOVERY":
        return ["Browse plant hierarchy", "List active alarms in Unit-1"]
    elif primary_intent == "ASSET_COMPLIANCE_QUERY":
        return ["Check compliance dashboard", "Review safety override logs"]

    actions = []
    for step in task_plan.get("plan_steps", []):
        actions.append(f"Trigger {step['agent']} with params: asset={step['params'].get('asset_id') or 'None'}")
    
    if not actions:
        actions.append("Refine search query to specify asset or action")
        
    return actions


def _build_pipeline_report(res: dict, request_id: str, raw_message: str) -> str:
    """Builds a premium markdown report highlighting each step of the pipeline."""
    input_type = res["input_type"]
    parsed_slash = res["parsed_slash"]
    free_text = res["free_text_entities"]
    session = res["session_context"]
    asset = res["asset_context"]
    entities = res["entities"]
    intent = res["intent_result"]
    permissions = res["permissions"]
    command = res["command"]
    task_plan = res["task_plan"]

    lines = [
        "### [Pipeline] ADVAIT Pre-Orchestration Pipeline execution",
        f"**Request ID:** `{request_id}`",
        "---",
        "#### 1. Input Routing",
        f"- **Routed Type:** `{input_type.value}`",
        f"- **Raw Message:** \"{raw_message}\"",
        "",
        "#### 2 & 3 & 4. Parsers & Extractors",
        f"- **Mentions parsed:** `{res['mentions']}`",
        f"- **Slash Command parsed:** `{parsed_slash}`",
        f"- **Free Text asset candidates:** `{free_text['asset_candidates']}`",
        f"- **Free Text KPI keywords:** `{free_text['kpis']}`",
        "",
        "#### 5. Session Context Resolution",
        f"- **User name:** `{session.get('user_name')}` (`{session.get('role')}`)",
        f"- **Authorized Units:** `{session.get('authorized_units')}`",
        f"- **Authorized Asset Types:** `{session.get('authorized_asset_types')}`",
        "",
        "#### 6. Entity & Time Resolution",
        f"- **Relative Expression:** `{entities['time'].get('expression_found') or 'None'}`",
        f"- **Time Boundary:** `{entities['time'].get('from_ts')} → {entities['time'].get('to_ts')}`",
        "- **Normalized Resolved Entities:**",
        "  ```json",
        f"  {json.dumps(entities.get('resolved_entities', {}), indent=2)}",
        "  ```",
        "",
        "#### 7. Intent Detection",
        f"- **Primary Intent:** `{intent.get('primary_intent')}`",
        f"- **Secondary Intents:** `{intent.get('secondary_intents', [])}`",
        f"- **Visualization Intent:** `{intent.get('visualization_intent')}`",
        f"- **Confidence:** `{intent.get('confidence', 0.0)}`",
        f"- **Reasoning Mode:** `{intent.get('reasoning_mode', 'N/A')}`",
        f"- **Reason:** *{intent.get('reason', 'N/A')}*",
        f"- **Query Scope:** `{intent.get('query_scope', 'N/A')}`",
        "",
        "#### 8. Asset Context Resolution",
        f"- **Resolved ID:** `{asset.get('asset_id')}`",
        f"- **Resolved Name:** `{asset.get('asset_name')}`",
        f"- **Unit ID:** `{asset.get('unit_id')}`",
        f"- **Asset Scope:** `{asset.get('asset_scope')}`",
        f"- **Resolution Strategy:** `{asset.get('resolution_strategy')}`",
        f"- **Method:** `{asset.get('resolve_method')}`",
        "",
        "#### 9. Permission Resolution (Security Guard)",
        f"- **Authorized Unit & Type Access:** `{'✅ YES' if permissions.get('authorized') else '❌ NO'}`",
        f"- **Access Reason:** {permissions.get('reason')}",
        "",
        "#### 10. Command Resolution",
        f"- **Command Name:** `{command.get('command_name')}`",
        f"- **Arguments:** `{command.get('arguments')}`",
        "",
        "#### 11. Task Planning",
        f"- **Plan Status:** `{task_plan.get('plan_status')}`",
        f"- **Planning Observability Confidence:** `{task_plan.get('planning_confidence', 0.0)}`",
        "- **Downstream Execution Strategy Package:**",
        "  ```json",
        f"  {json.dumps({k: task_plan[k] for k in ['primary_intent', 'secondary_intents', 'visualization_intent', 'asset_context', 'resolved_entities', 'execution_plan', 'planning_confidence'] if k in task_plan}, indent=2)}",
        "  ```",
    ]
    
    if task_plan.get("plan_steps"):
        lines.append("##### Legacy Execution Itinerary steps:")
        for idx, step in enumerate(task_plan["plan_steps"], 1):
            lines.append(f"  {idx}. **{step['agent']}** -> action: `{step['action']}`, params: `{step['params']}`")
            
    # 12. LangGraph Orchestrator Execution Trace & Phase 6 Grounding (Steps 12-16)
    orch_trace = res.get("orchestrator_trace")
    if orch_trace:
        lines.append("")
        lines.append("---")
        lines.append("#### 12-15. LangGraph Orchestrator Execution Trace")
        for node in orch_trace.get("node_execution_trace", []):
            node_name = node["node"]
            status_symbol = "✅ SUCCESS" if node["status"] == "SUCCESS" else "❌ FAILED"
            lines.append(f"- **Node {node_name}:** `{status_symbol}`")
            
        grounded_ctx = orch_trace.get("grounded_context")
        if grounded_ctx:
            lines.append("")
            lines.append("#### 16. Phase 6 Grounded Evidence Context Package")
            lines.append(f"- **Ready for Reasoning:** `{'✅ YES' if grounded_ctx.get('ready_for_reasoning') else '❌ NO (Data Gap Detected)'}`")
            lines.append(f"- **Grounding Confidence Score:** `{int((grounded_ctx.get('confidence', 0.0)) * 100)}%`")
            lines.append(f"- **Retrieval Completeness:** `{int((grounded_ctx.get('retrieval_completeness', 0.0)) * 100)}%`")
            
            conflicts = grounded_ctx.get("conflicts_detected", [])
            lines.append(f"- **Conflicts Detected:** `{len(conflicts)}`")
            for c in conflicts:
                lines.append(f"  - `[Conflict]` {c.get('target_entity')}: {c.get('reason')} (Resolved: {c.get('resolved')})")
                
            gaps = grounded_ctx.get("data_gaps", [])
            lines.append(f"- **Data Gaps Found:** `{len(gaps)}`")
            for gap in gaps:
                lines.append(f"  - `[Gap]` {gap}")
                
            errors = grounded_ctx.get("retrieval_errors", [])
            lines.append(f"- **Retrieval Errors:** `{len(errors)}`")
            for err in errors:
                lines.append(f"  - `[Error]` {err.get('agent')}: {err.get('error')}")
            
        reasoning_pkg = orch_trace.get("reasoning_package")
        if reasoning_pkg:
            ans = reasoning_pkg.get("answer", {})
            lines.append("")
            lines.append("---")
            lines.append("#### 17. Phase 7 AI Reasoning & Response Package")
            lines.append(f"- **Reasoning Mode:** `{ans.get('reasoning_mode', 'N/A')}`")
            lines.append(f"- **Reasoning Confidence Score:** `{int((ans.get('reasoning_confidence', 0.0)) * 100)}%`")
            lines.append(f"- **Summary:** *{ans.get('summary', 'N/A')}*")
            
            findings = ans.get("findings", [])
            lines.append(f"- **Findings Detected:** `{len(findings)}`")
            for f in findings:
                ev_str = ", ".join(f.get("evidence_ids", []))
                lines.append(f"  - **{f.get('finding_id')}** `[{f.get('finding_type')}]`: {f.get('statement')} *(Evidence: {ev_str})*")
                
            recs = ans.get("recommendations", [])
            lines.append(f"- **Recommendations Proposed:** `{len(recs)}`")
            for r in recs:
                basis_str = ", ".join(r.get("basis_finding_ids", []))
                lines.append(f"  - **{r.get('recommendation_id')}**: {r.get('statement')} *(Basis: {basis_str})*")
                
            limitations = ans.get("limitations", [])
            lines.append(f"- **Limitations and Warnings:** `{len(limitations)}`")
            for lim in limitations:
                lines.append(f"  - {lim}")
                
        # 18. Phase 8 — Answer Synthesis & Response Package
        response_pkg = orch_trace.get("response_package")
        if response_pkg:
            lines.append("")
            lines.append("---")
            lines.append("#### 18. Phase 8 — Answer Synthesis & Response Package")
            lines.append(f"- **Final Answer:** {response_pkg.get('answer', 'N/A')}")
            lines.append(f"- **Confidence Score:** `{int((response_pkg.get('confidence', 0.0)) * 100)}%`")
            lines.append(f"- **Citations:** `{len(response_pkg.get('citations', []))}` citations")
            lines.append(f"- **Follow-ups:** `{len(response_pkg.get('follow_up_questions', []))}` follow-up questions suggested")
            
            panels = response_pkg.get("visualizations", {}).get("panels", [])
            lines.append(f"- **Visualizations:** `{len(panels)}` chart panels generated")
            for p in panels:
                spec = p.get("chart_spec", {})
                lines.append(f"  - `[{spec.get('chart_type')}]` {spec.get('title')} (Agent: {spec.get('data_source_agent')})")
            
    return "\n".join(lines)


def _build_activity_trace(pipeline_res: dict) -> list[dict]:
    """Compiles a list of activity event dictionaries for the frontend UI feed."""
    trace_events = []
    
    # 1. Routing Input Activity
    input_type = pipeline_res.get("input_type", "FREE_TEXT")
    input_type_str = getattr(input_type, "value", str(input_type))
    trace_events.append({
        "type": "explore_fs",
        "summary": "Explored input query type",
        "details": f"Routed input query to type: {input_type_str}"
    })
    
    # 2. Mention and command Parsing Activity
    mentions = pipeline_res.get("mentions", [])
    parsed_slash = pipeline_res.get("parsed_slash")
    free_text_entities = pipeline_res.get("free_text_entities", {})
    asset_candidates = free_text_entities.get("asset_candidates", [])
    
    parsed_summary = f"Parsed {len(mentions)} mentions"
    if parsed_slash:
        parsed_summary += f", command '{parsed_slash.get('command')}'"
    if asset_candidates:
        parsed_summary += f", {len(asset_candidates)} candidates"
        
    trace_events.append({
        "type": "view_file",
        "summary": parsed_summary,
        "details": f"Mentions: {mentions} | Command: {parsed_slash.get('command') if parsed_slash else 'None'} | Candidates: {asset_candidates}"
    })
    
    # 3. Session Context Activity
    session = pipeline_res.get("session_context", {})
    if session and "error" not in session:
        trace_events.append({
            "type": "explore_fs",
            "summary": f"Resolved session context for {session.get('user_name')}",
            "details": f"Role: {session.get('role')} | Authorized Units: {session.get('authorized_units')}"
        })
        
    # 4. Entity and Chronological bounds (Step 6)
    entities = pipeline_res.get("entities", {})
    time_window = entities.get("time", {}) if entities else {}
    if time_window and time_window.get("expression_found"):
        trace_events.append({
            "type": "explore_fs",
            "summary": "Resolved entity and chronological bounds",
            "details": f"Chronological bounds: {time_window.get('expression_found')} ({time_window.get('from_ts')} -> {time_window.get('to_ts')})"
        })
        
    # 5. Intent detection (Step 7)
    intent = pipeline_res.get("intent_result", {})
    if intent:
        trace_events.append({
            "type": "run_command",
            "summary": f"Detected query intent: {intent.get('primary_intent')}",
            "details": f"Intent confidence score: {intent.get('confidence')} | Mode: {intent.get('reasoning_mode')} | Scope: {intent.get('query_scope', 'N/A')}"
        })

    # 6. Asset Context Resolution (Step 8)
    asset = pipeline_res.get("asset_context", {})
    if asset:
        resolve_method = asset.get("resolve_method", "N/A")
        asset_id = asset.get("asset_id")
        resolved_name = asset.get("asset_name")
        
        # Simulating API search / lookup calls
        if resolve_method == "free_text_candidate" or resolve_method == "mention_parser":
            trace_events.append({
                "type": "search_db",
                "summary": f"Ran GET /api/v1/assets/lookup for target: '{resolved_name or asset_id or 'None'}'",
                "details": f"Searched in-memory assets for tag matching '{resolved_name or asset_id or 'None'}'"
            })
            
        trace_events.append({
            "type": "run_command",
            "summary": f"Resolved asset context using strategy: {asset.get('resolution_strategy', 'N/A')}",
            "details": f"Resolved Asset ID: {asset_id or 'None'} | Resolved Name: {resolved_name or 'None'}"
        })
        
    # 7. Permission Resolution (Step 9)
    permissions = pipeline_res.get("permissions", {})
    if permissions:
        authorized = permissions.get("authorized", False)
        trace_events.append({
            "type": "status",
            "summary": "Verified security clearance",
            "details": f"Access evaluation: {'GRANTED' if authorized else 'DENIED'} | Reason: {permissions.get('reason')}",
            "metadata": {"status": "success" if authorized else "failed"}
        })
        
    # 8. Command & Task planning
    task_plan = pipeline_res.get("task_plan", {})
    if task_plan:
        exec_plan = task_plan.get("execution_plan", [])
        trace_events.append({
            "type": "edit_file",
            "summary": "Compiled task execution itinerary plan",
            "details": f"Generated plan status: '{task_plan.get('plan_status')}' containing {len(exec_plan)} agent tasks"
        })
        
    # 9. Conversation Context writeback
    if asset.get("asset_id") and pipeline_res.get("status") == "ok":
        trace_events.append({
            "type": "edit_file",
            "summary": f"Updated conversation active asset to: {asset.get('asset_id')}",
            "details": f"PATCH /api/v1/session/conversation/conv-playground-001 (active_asset_id: {asset.get('asset_id')})"
        })

    # 10. Orchestrator nodes
    orch_trace = pipeline_res.get("orchestrator_trace", {})
    if orch_trace and orch_trace.get("node_execution_trace"):
        node_trace = orch_trace.get("node_execution_trace", [])
        for node in node_trace:
            success = node.get("status") == "SUCCESS"
            node_name = node.get("node")
            
            # Map node names to friendly text
            friendly_name = node_name.replace("_", " ").title()
            
            output_data = node.get("output") or {}
            out_keys = list(output_data.keys()) if isinstance(output_data, dict) else []
            err_msg = node.get("error") or "Unknown error"
            
            trace_events.append({
                "type": "run_command",
                "summary": f"Executed Orchestrator Node: {friendly_name}",
                "details": f"Status: {node.get('status')} | Output fields: {out_keys}" if success else f"Status: FAILED | Error: {err_msg}",
                "metadata": {"status": "success" if success else "failed"}
            })
            
            if node_name.startswith("execute_agent") and success:
                # Add subtasks detail
                raw_results = output_data.get("raw_results", {})
                for task_name, task_val in raw_results.items():
                    task_success = task_val.get("status") == "SUCCESS"
                    details_str = task_val.get("message", "")
                    if not details_str:
                        details_str = "Success" if task_success else task_val.get("error", {}).get("message", "Unknown error")
                    trace_events.append({
                        "type": "search_db",
                        "summary": f"Dispatched parallel subtask: {task_name.upper()}",
                        "details": f"Status: {task_val.get('status')} | Details: {details_str}",
                        "metadata": {"status": "success" if task_success else "failed"}
                    })
                    
        # Final Grounded Context Packaging
        trace_events.append({
            "type": "edit_file",
            "summary": "LangGraph packaged final grounded context",
            "details": "Merged parallel outputs & structured markdown formatting"
        })
        
        # Final Reasoning & Response Synthesis
        if orch_trace.get("reasoning_package"):
            trace_events.append({
                "type": "edit_file",
                "summary": "LangGraph synthesized final AI reasoning package",
                "details": "Verified evidence attributions and validated recommendations"
            })
            
        # Final Phase 8 Synthesis & Response Package
        if orch_trace.get("response_package"):
            trace_events.append({
                "type": "edit_file",
                "summary": "LangGraph finalized Phase 8 response package",
                "details": "Synthesized premium answers with traceable citations, confidence gauge, and dashboard charts"
            })
        
    return trace_events

