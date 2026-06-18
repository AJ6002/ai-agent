"""
ADVAIT CLI Agent Client
Runs the 11-step pre-orchestration pipeline interactively,
providing real-time inline autocomplete completions via prompt_toolkit.
"""

import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

# Load local .env file if it exists at the workspace root
env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(env_path):
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, val = line.split("=", 1)
                os.environ[key.strip()] = val.strip()

import asyncio
import json
import httpx
import re
from typing import Optional, Dict, Any

# Ensure assistant_api is importable
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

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
from assistant_api.orchestrator import orchestrate_query

# prompt_toolkit components
try:
    from prompt_toolkit import prompt, HTML, PromptSession
    from prompt_toolkit.completion import Completer, Completion
except ImportError:
    print("\033[91mError: prompt-toolkit is not installed.\033[0m")
    print("Please install it by running: \033[93mpip install prompt-toolkit==3.0.45\033[0m")
    sys.exit(1)

# ANSI styling helper functions
def bold(text: str) -> str: return f"\033[1m{text}\033[0m"
def cyan(text: str) -> str: return f"\033[96m{text}\033[0m"
def green(text: str) -> str: return f"\033[92m{text}\033[0m"
def yellow(text: str) -> str: return f"\033[93m{text}\033[0m"
def red(text: str) -> str: return f"\033[91m{text}\033[0m"
def magenta(text: str) -> str: return f"\033[95m{text}\033[0m"

MOCK_TOKENS = {
    "1": ("mock-token-engineer", "Rajesh Kumar (Engineer)"),
    "2": ("mock-token-operator", "Priya Sharma (Operator)"),
    "3": ("mock-token-manager", "Anil Mehta (Manager)"),
    "4": ("mock-token-external", "External Auditor (Customer)"),
}

class ADVAITCompleter(Completer):
    """
    Custom prompt_toolkit Completer querying the Assistant API in real-time.
    Provides inline dropdown menus for:
      - Slash commands (e.g. /alarm) filtered by user role capabilities
      - Asset mentions (e.g. @Compressor-1) filtered by unit permission access
    """
    def __init__(self, token: str):
        self.token = token
        self._commands_cache = None
        self._mentions_cache = None

    def get_completions(self, document, complete_event):
        # We rely entirely on get_completions_async, so sync method is a no-op
        while False:
            yield

    async def get_completions_async(self, document, complete_event):
        text = document.text_before_cursor

        # 1. Slash Command Auto-complete suggestions
        if text.startswith("/") and " " not in text:
            try:
                # Cache available commands for the session on first request
                if self._commands_cache is None:
                    async with httpx.AsyncClient() as client:
                        resp = await client.get(
                            "http://localhost:8000/assistant/commands",
                            headers={"Authorization": f"Bearer {self.token}"},
                            timeout=2.0
                        )
                        if resp.status_code == 200:
                            self._commands_cache = resp.json()
                        else:
                            self._commands_cache = []

                word_to_complete = text
                for cmd in self._commands_cache:
                    if cmd["command"].startswith(word_to_complete):
                        yield Completion(
                            cmd["command"],
                            start_position=-len(word_to_complete),
                            display_meta=cmd["description"]
                        )
            except Exception:
                pass

        # 2. Asset Mention '@' Auto-complete suggestions
        match = re.search(r"@([a-zA-Z0-9\-_]*)$", text)
        if match:
            search_term = match.group(1).lower()
            try:
                # Pre-fetch and cache all accessible asset mentions on first typing of '@'
                if self._mentions_cache is None:
                    async with httpx.AsyncClient() as client:
                        resp = await client.get(
                            "http://localhost:8000/assistant/mentions",
                            params={"q": ""},  # Request all assets user has permission to see
                            headers={"Authorization": f"Bearer {self.token}"},
                            timeout=2.0
                        )
                        if resp.status_code == 200:
                            self._mentions_cache = resp.json()
                        else:
                            self._mentions_cache = []

                # Filter in-memory locally (instant, zero lag)
                for sugg in self._mentions_cache:
                    if search_term in sugg["asset_name"].lower() or search_term in sugg["label"].lower():
                        yield Completion(
                            sugg["label"],
                            start_position=-len(match.group(0)),
                            display_meta=f"{sugg['asset_type']} (Unit: {sugg['unit_id']})"
                        )
            except Exception:
                pass

async def step_pause(step_num: int, name: str, step_mode: bool) -> bool:
    """
    Handles step-by-step pausing to allow the user to step through the pipeline transparently.
    Returns True if step mode should continue, False if we should run to completion.
    """
    if not step_mode:
        print(bold(cyan(f"\n[STEP] Step {step_num}: {name}")))
        return False
        
    print(bold(magenta(f"\n-> Next Step: Step {step_num} - {name}")))
    inp = input(bold(yellow("Press Enter to execute step, or type 'f' to finish all steps: "))).strip().lower()
    if inp == 'f':
        return False
    return True

async def execute_interactive_pipeline(query: str, token: str, conversation_id: str, selected_asset_id: Optional[str] = None, step_mode: bool = True):
    print(bold(cyan("\n=======================================================")))
    print(bold(cyan("      [RUNNING] ADVAIT PRE-ORCHESTRATION PIPELINE     ")))
    print(bold(cyan("=======================================================")))
    
    current_step_mode = step_mode

    # -------------------------------------------------------------
    # Step 1: Input Routing
    # -------------------------------------------------------------
    current_step_mode = await step_pause(1, "Input Routing", current_step_mode)
    routing = route_input(query)
    input_type = routing.input_type
    print(f"  Routed input type: {green(input_type.value)}")

    # -------------------------------------------------------------
    # Step 2: Mention Parsing
    # -------------------------------------------------------------
    current_step_mode = await step_pause(2, "Mention Parsing", current_step_mode)
    mentions = parse_mentions(query)
    print(f"  Mentions found: {green(str(mentions))}")

    # -------------------------------------------------------------
    # Step 3: Slash Command Parsing
    # -------------------------------------------------------------
    current_step_mode = await step_pause(3, "Slash Command Parsing", current_step_mode)
    parsed_slash = None
    if input_type == InputType.SLASH:
        parsed_slash = parse_slash_command(query)
        print(f"  Command details: {green(str(parsed_slash))}")
    else:
        print("  Skipped (Not a SLASH input type)")

    # -------------------------------------------------------------
    # Step 4: Free Text Parsing
    # -------------------------------------------------------------
    current_step_mode = await step_pause(4, "Free Text Parsing", current_step_mode)
    free_text_entities = parse_free_text(query)
    print(f"  Asset Candidates: {green(str(free_text_entities['asset_candidates']))}")
    print(f"  KPI Candidates:   {green(str(free_text_entities['kpis']))}")

    # -------------------------------------------------------------
    # Step 5: Session & Conversation Resolution
    # -------------------------------------------------------------
    current_step_mode = await step_pause(5, "Session & Conversation Context Resolution", current_step_mode)
    print("  Querying mock server for user profile details...")
    session_context = await resolve_session(token)
    
    if "error" in session_context:
        print(red(f"  [ERROR] Error resolving session: {session_context.get('error')}"))
        print(red("  Make sure the mock server is running on port 8001!"))
        return

    print(f"  User:   {green(session_context.get('user_name'))} ({session_context.get('role')})")
    print(f"  Site:   {green(session_context.get('site_id'))}")
    print(f"  Units:  {green(str(session_context.get('authorized_units')))}")
    print(f"  Types:  {green(str(session_context.get('authorized_asset_types')))}")

    conversation_context = await resolve_conversation(conversation_id, token)
    conversation_asset_id = conversation_context.get("active_asset_id") if "error" not in conversation_context else None
    print(f"  Conversation history active asset: {green(str(conversation_asset_id))}")

    # -------------------------------------------------------------
    # Step 6: Entity & Time Resolution
    # -------------------------------------------------------------
    current_step_mode = await step_pause(6, "Entity & Time Resolution", current_step_mode)
    entities = resolve_entities(query)
    time_context = entities["time"]
    resolved_entities = entities.get("resolved_entities", {})
    print(f"  Expression Found: {green(str(time_context.get('expression_found')))}")
    print(f"  Time Window Bounds: {green(str(time_context.get('from_ts')))} -> {green(str(time_context.get('to_ts')))}")
    print(f"  Resolved Entities: {green(str(entities.get('resolved_entities')))}")
    # -------------------------------------------------------------
    # Step 7: Intent Detection
    # -------------------------------------------------------------
    current_step_mode = await step_pause(7, "Intent Detection", current_step_mode)
    intent_result = await detect_intent(
        query,
        parsed_slash=parsed_slash,
        session_context=session_context,
        conversation_context=conversation_context,
        selected_asset_id=selected_asset_id,
    )
    primary_intent = intent_result["primary_intent"]
    query_scope = intent_result.get("query_scope", "single_asset")

    # Reconcile scope mismatch (Intent Scope wins) using standard ScopeType enum
    from assistant_api.models import ScopeType
    if query_scope:
        norm_scope = query_scope.upper()
        if norm_scope == "SINGLE_ASSET":
            norm_scope = "ASSET"
        try:
            scope_enum = ScopeType(norm_scope)
            resolved_entities["scope"] = scope_enum.value
        except ValueError:
            resolved_entities["scope"] = ScopeType.ASSET.value

    print(f"  Primary Intent:      {green(primary_intent)} (confidence: {intent_result.get('confidence')})")
    print(f"  Secondary Intents:   {green(str(intent_result.get('secondary_intents', [])))}")
    print(f"  Visualization Type:  {green(intent_result.get('visualization_intent'))}")
    print(f"  Reasoning Mode:      {green(intent_result.get('reasoning_mode'))}")
    print(f"  Method:              {green(intent_result.get('method'))}")
    print(f"  Reason:              {green(intent_result.get('reason'))}")
    print(f"  Query Scope:         {green(query_scope)}")

    # -------------------------------------------------------------
    # Step 8: Asset Context Resolution
    # -------------------------------------------------------------
    current_step_mode = await step_pause(8, "Asset Context Resolution", current_step_mode)
    slash_command_param = parsed_slash.get("arguments") if parsed_slash else None
    asset_context = await resolve_asset(
        token=token,
        selected_asset_id=selected_asset_id,
        mentions=mentions,
        slash_command_param=slash_command_param,
        candidates=free_text_entities["asset_candidates"],
        conversation_asset_id=conversation_asset_id,
        message=query,
        parsed_slash=parsed_slash,
        intent=primary_intent,
        query_scope=query_scope,
        resolved_entities=resolved_entities,
    )
    print(f"  Resolved Asset ID:   {green(str(asset_context.get('asset_id')))}")
    print(f"  Resolved Asset Name: {green(str(asset_context.get('asset_name')))}")
    print(f"  Asset Unit ID:       {green(str(asset_context.get('unit_id')))}")
    print(f"  Resolution Strategy: {green(str(asset_context.get('resolution_strategy')))}")
    print(f"  Resolution Method:   {green(str(asset_context.get('resolve_method')))}")

    # Check clarification needs
    if asset_context.get("status") == "needs_clarification":
        print(bold(yellow("\n[WARN] Multiple matching assets found. Clarification required:")))
        candidates = asset_context.get("candidates", [])
        for idx, cand in enumerate(candidates, 1):
            print(f"  {idx}) {cand['asset_name']} ({cand['asset_id']})")
        
        choice = input(bold(yellow(f"\nSelect Candidate Asset [1-{len(candidates)}] (default 1): "))).strip()
        selected_cand = None
        try:
            val = int(choice)
            if 1 <= val <= len(candidates):
                selected_cand = candidates[val - 1]
        except Exception:
            pass
            
        if not selected_cand:
            selected_cand = candidates[0]
            
        print(f"Selected: {bold(green(selected_cand['asset_name']))} ({selected_cand['asset_id']})")
        # Run asset resolver again with selection parameter
        asset_context = await resolve_asset(
            token=token,
            selected_asset_id=selected_cand["asset_id"],
            intent=primary_intent,
            query_scope=query_scope,
            resolved_entities=resolved_entities,
        )

    # -------------------------------------------------------------
    # Step 9: Permission Resolution (Fully Informed Security Guard)
    # -------------------------------------------------------------
    current_step_mode = await step_pause(9, "Permission Resolution", current_step_mode)
    permissions = check_permissions(session_context, asset_context, primary_intent)
    if permissions.get("authorized"):
        print(f"  Access Decision: {green('[PASS] YES (Access Granted)')}")
    else:
        print(f"  Access Decision: {red('[FAIL] NO (Access Denied)')}")
        print(f"  Details: {red(permissions.get('reason'))}")
        print(yellow("\n  Pipeline execution terminated early to prevent wasteful LLM token usage."))
        print(bold(cyan("\n=======================================================")))
        print(bold(cyan("                   pipeline executed                   ")))
        print(bold(cyan("=======================================================")))
        return

    # -------------------------------------------------------------
    # Step 10: Command Resolution
    # -------------------------------------------------------------
    current_step_mode = await step_pause(10, "Command Resolution", current_step_mode)
    command = resolve_command(
        input_type=input_type.value,
        slash_command=parsed_slash,
        intent=primary_intent,
        asset=asset_context,
        time=time_context,
        free_text_entities=free_text_entities,
        resolved_entities=resolved_entities,
    )
    print(f"  Command Name: {green(command.get('command_name'))}")
    print(f"  Arguments:    {green(str(command.get('arguments')))}")

    # -------------------------------------------------------------
    # Step 11: Task Planning (Execution Plan Package)
    # -------------------------------------------------------------
    current_step_mode = await step_pause(11, "Task Planning", current_step_mode)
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
    print(f"  Plan Status:      {green(task_plan.get('plan_status'))}")
    print(f"  Observability planning_confidence: {green(str(task_plan.get('planning_confidence')))}")
    print(f"  Execution Plan Strategy: {green(str(task_plan.get('execution_plan')))}")
    
    if task_plan.get("plan_steps"):
        print(bold("\n[PLAN] Downstream Legacy Itinerary Plan:"))
        for idx, step in enumerate(task_plan["plan_steps"], 1):
            print(f"  {idx}. [{step['agent']}] action={step['action']} params={step['params']}")

    # -------------------------------------------------------------
    # Step 12+: Phase 4 LangGraph Orchestrator simulation
    # -------------------------------------------------------------
    print(bold(cyan("\n=======================================================")))
    print(bold(cyan("      [ORCHESTRATOR] EXECUTING LANGGRAPH STATEGRAPH ORCHESTRATOR    ")))
    print(bold(cyan("=======================================================")))
    
    current_step_mode = await step_pause(12, "LangGraph StateGraph Nodes Execution", current_step_mode)
    
    langgraph_payload = {
        "primary_intent": primary_intent,
        "resolved_entities": {
            "asset_id": asset_context.get("asset_id"),
            "time_range": task_plan.get("time_range"),
            "query_text": query,
            "asset_type": resolved_entities.get("asset_type"),
            "scope": resolved_entities.get("scope"),
            "compliance_status": resolved_entities.get("compliance_status"),
            "compliance_reference": resolved_entities.get("compliance_reference"),
            "filters": resolved_entities.get("filters", [])
        },
        "execution_plan": task_plan.get("execution_plan") or [],
        "agent_results": {},
        "execution_status": {},
        "errors": [],
        "node_execution_trace": [],
        "token": token,
        "conversation_id": conversation_id,
        "intent": primary_intent,
        "asset_id": asset_context.get("asset_id"),
        "time_range": task_plan.get("time_range"),
        "query_text": query,
        "reasoning_mode": task_plan.get("reasoning_mode"),
        "scope": resolved_entities.get("scope"),
        "asset_type": resolved_entities.get("asset_type"),
        "compliance_status": resolved_entities.get("compliance_status"),
        "compliance_reference": resolved_entities.get("compliance_reference"),
        "filters": resolved_entities.get("filters", [])
    }
    
    print(bold("\n[PAYLOAD] LangGraph Studio Input Payload (Copy & Paste this):"))
    print(yellow(json.dumps(langgraph_payload, indent=2)))
    print()
    
    orchestrator_trace = await orchestrate_query(
        intent=primary_intent,
        asset_id=asset_context.get("asset_id"),
        time_range=task_plan.get("time_range"),
        query_text=query,
        user_role=session_context.get("role"),
        token=token,
        conversation_id=conversation_id,
        execution_plan=task_plan.get("execution_plan"),
        reasoning_mode=task_plan.get("reasoning_mode"),
        scope=resolved_entities.get("scope"),
        asset_type=resolved_entities.get("asset_type"),
        compliance_status=resolved_entities.get("compliance_status"),
        compliance_reference=resolved_entities.get("compliance_reference"),
        filters=resolved_entities.get("filters", []),
    )
    
    print(bold("\n[TRACE] Node Execution Trace Results:"))
    for node in orchestrator_trace.get("node_execution_trace", []):
        status_color = green if node["status"] == "SUCCESS" else red
        print(f"  Node {bold(node['node'])}: {status_color(node['status'])}")
        
    if "grounded_context" in orchestrator_trace:
        print(bold("\n[GROUNDING] Phase 6 Grounded Context Package:"))
        print(json.dumps(orchestrator_trace.get("grounded_context", {}), indent=2))
        
    if "reasoning_package" in orchestrator_trace:
        r_pkg = orchestrator_trace["reasoning_package"]
        ans = r_pkg.get("answer", {})
        trace_list = r_pkg.get("reasoning_trace", [])
        debug_info = r_pkg.get("debug", {})
        
        print(bold(cyan("\n=======================================================")))
        print(bold(cyan("      [REASONING] PHASE 7 AI REASONING PIPELINE       ")))
        print(bold(cyan("=======================================================")))
        
        # 1. Show the 9 layers execution trace table
        print(bold("\n--- reasoning_trace ---"))
        print(f"  {'Step (Layer)':<36} | {'Status':<8} | {'Duration':<10}")
        print("  " + "-" * 60)
        for t_item in trace_list:
            step_name = t_item.get("step", "Unknown Step")
            step_status = t_item.get("status", "pending")
            duration_val = t_item.get("duration_ms", 0)
            
            # Map statuses beautifully
            status_str = green(step_status.upper()) if step_status == "success" else red(step_status.upper())
            print(f"  {step_name:<36} | {status_str:<17} | {duration_val:>6} ms")
        
        # 2. Show the Answer fields
        print(bold("\n--- answer ---"))
        print(f"  Reasoning Mode: {green(ans.get('reasoning_mode', 'N/A'))}")
        c_conf = int(ans.get('context_confidence', 0.0) * 100)
        r_conf = int(ans.get('reasoning_confidence', 0.0) * 100)
        print(f"  Context Confidence Score: {green(f'{c_conf}%')}")
        print(f"  Reasoning Confidence Score: {green(f'{r_conf}%')}")
        print(f"\n  {bold('Summary Description:')} *{ans.get('summary', 'N/A')}*")
        
        findings = ans.get("findings", [])
        print(f"\n  {bold('Verified Findings')} ({len(findings)}):")
        for f in findings:
            ev_str = ", ".join(f.get("evidence_ids", []))
            print(f"    - [{f.get('finding_type', 'observation')}] {bold(f.get('finding_id'))}: {f.get('statement')} (Evidence: {ev_str})")
            
        recs = ans.get("recommendations", [])
        print(f"\n  {bold('Validated Recommendations')} ({len(recs)}):")
        for r in recs:
            basis_str = ", ".join(r.get("basis_finding_ids", []))
            print(f"    - {bold(r.get('recommendation_id'))}: {r.get('statement')} (Basis: {basis_str})")
            
        limitations = ans.get("limitations", [])
        if limitations:
            print(f"\n  {bold(yellow('Limitations & Warnings'))} ({len(limitations)}):")
            for lim in limitations:
                print(f"    - {yellow(lim)}")
                
        # 3. Show debug section
        print(bold("\n--- debug ---"))
        print(f"  Prompt built character length: {green(str(len(debug_info.get('prompt', ''))))}")
        
        raw_llm = debug_info.get('raw_llm_output', {})
        if isinstance(raw_llm, dict):
            raw_llm_keys = list(raw_llm.keys())
        else:
            raw_llm_keys = 'String response'
        print(f"  Raw LLM Output fields generated: {green(str(raw_llm_keys))}")
        print(f"  Claims verified count: {green(str(len(debug_info.get('verified_claims', []))))}")
        
    if "response_package" in orchestrator_trace:
        response_pkg = orchestrator_trace["response_package"]
        print(bold(cyan("\n=======================================================")))
        print(bold(cyan("      [SYNTHESIS] PHASE 8 RESPONSE PACKAGE            ")))
        print(bold(cyan("=======================================================")))
        print(f"\n  {bold('Final Answer:')}")
        print(f"  {response_pkg.get('answer', 'N/A')}")
        confidence_val = int(response_pkg.get("confidence", 0.0) * 100)
        print(f"\n  Composite Confidence Score: {green(f'{confidence_val}%')}")
        
        citations = response_pkg.get("citations", [])
        if citations:
            print(f"  Citations ({len(citations)}):")
            for cit in citations:
                print(f"    - {cit.get('citation_id')}: {cit.get('statement')}")
                
        recs = response_pkg.get("recommendations", [])
        if recs:
            print(f"  Recommendations ({len(recs)}):")
            for rec in recs:
                print(f"    - {rec}")

    if "delivery_payload" in orchestrator_trace:
        del_payload = orchestrator_trace["delivery_payload"]
        print(bold(cyan("\n=======================================================")))
        print(bold(cyan("      [DELIVERY] PHASE 9 PACKAGED DELIVERY PAYLOAD    ")))
        print(bold(cyan("=======================================================")))
        
        status_val = del_payload.get("status", "success").upper()
        status_color = green if status_val in ("SUCCESS", "PARTIAL_SUCCESS") else red
        print(f"\n  Response Version: {green(del_payload.get('response_version', '1.0'))}")
        print(f"  Validation Status: {status_color(status_val)}")
        
        warnings_val = del_payload.get("warnings", [])
        if warnings_val:
            print(f"  Warnings ({len(warnings_val)}):")
            for w in warnings_val:
                print(f"    - {yellow(w)}")
                
        payload_data = del_payload.get("payload", {})
        visuals = payload_data.get("visualizations", {})
        panels = visuals.get("panels", [])
        print(f"\n  {bold('UI Layout & Visualizations')} ({len(panels)} panels, layout: {green(visuals.get('layout_type', 'single'))}):")
        for idx, p in enumerate(panels, 1):
            config = p.get("config", {})
            print(f"    {idx}. Panel {bold(p.get('id', '—'))}:")
            print(f"       - Widget Type: {green(p.get('widget_type', '—'))}")
            print(f"       - Title:       {bold(p.get('title', '—'))}")
            print(f"       - Data Key:    {config.get('data_key', '—')} (Agent: {config.get('data_source_agent', '—')})")
            
        if "audit_log" in orchestrator_trace:
            audit = orchestrator_trace["audit_log"]
            print(f"\n  {bold('Audit Transaction Log Correlation Details:')}")
            print(f"    - Correlation ID: {green(audit.get('correlation_id', '—'))}")
            print(f"    - Request ID:     {green(audit.get('request_id', '—'))}")
            print(f"    - Access Role:    {green(audit.get('role', '—'))}")

    print(bold("\n[CONTEXT] Normalized Evidence Context Package (Legacy):"))
    print(json.dumps(orchestrator_trace.get("normalized_context", {}), indent=2))

    print(bold(cyan("\n=======================================================")))
    print(bold(cyan("                   pipeline executed                   ")))
    print(bold(cyan("=======================================================")))

async def main():
    # Set mock current time so relative date expressions ("yesterday", "last week")
    # resolve correctly against the mock incident database (trips on 2026-06-07).
    os.environ.setdefault("ADVAIT_MOCK_NOW", "2026-06-08T00:00:00Z")

    # Clear screen where possible
    os.system('cls' if os.name == 'nt' else 'clear')
    
    print(bold(yellow("=======================================================")))
    print(bold(yellow("            ADVAIT AI Assistant CLI Client             ")))
    print(bold(yellow("=======================================================")))
    print("This interactive console tool runs queries step-by-step")
    print("through the 11-step Pre-Orchestration Pipeline.")
    print("-------------------------------------------------------\n")
    
    # 1. Profile selection
    print(bold("Select a Mock Session Profile to authenticate:"))
    for k, (_, name) in MOCK_TOKENS.items():
        print(f"  {bold(k)}) {name}")
    
    choice = input(bold(yellow("\nSelect Profile [1-4] (default 1): "))).strip()
    if choice not in MOCK_TOKENS:
        choice = "1"
        
    token, profile_name = MOCK_TOKENS[choice]
    print(f"\nUsing profile: {bold(green(profile_name))}")
    
    # 2. Conversation details
    conversation_id = input(bold(yellow("Enter Conversation ID (default conv-456): "))).strip()
    if not conversation_id:
        conversation_id = "conv-456"
        
    # 3. UI Selected Asset
    selected_asset_id = input(bold(yellow("Enter UI Selected Asset ID (optional, default None): "))).strip()
    if not selected_asset_id:
        selected_asset_id = None

    # 4. Mode
    mode_choice = input(bold(yellow("Enable Step-by-Step execution transparency? [Y/n]: "))).strip().lower()
    step_mode = mode_choice != 'n'

    print(f"\nClient initialized. Type your query below.")
    print("[INFO] " + bold(cyan("REAL-TIME AUTOCOMPLETE:") + " Type " + bold("'/'") + " for commands, or " + bold("'@'") + " for assets dropdown."))
    print("Type " + bold(red("'exit'")) + " or " + bold(red("'quit'")) + " to close the client.\n")

    # 5. Interactive Chat Loop using prompt_toolkit completer
    completer = ADVAITCompleter(token)
    session = PromptSession(completer=completer, complete_while_typing=True)
    while True:
        try:
            # Inline colorized input prompt with real-time autocompleter
            query_result = await session.prompt_async(
                HTML("<cyan><b>advait-assistant&gt; </b></cyan>")
            )
            query = query_result.strip()
            
            if not query:
                continue
            if query.lower() in ('exit', 'quit'):
                print(bold(yellow("\nGoodbye!")))
                break
                
            await execute_interactive_pipeline(
                query=query,
                token=token,
                conversation_id=conversation_id,
                selected_asset_id=selected_asset_id,
                step_mode=step_mode
            )
            print()
            
        except KeyboardInterrupt:
            print(bold(yellow("\nGoodbye!")))
            break
        except Exception as e:
            print(bold(red(f"\nAn error occurred: {e}")))

if __name__ == "__main__":
    asyncio.run(main())
