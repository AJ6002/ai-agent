import os
import sys
import asyncio
import json

# Ensure assistant_api is importable
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from assistant_api.pipeline import run_pipeline
from assistant_api.orchestrator import orchestrate_query

# Rajesh Kumar (Engineer) profile token
TEST_TOKEN = "mock-token-engineer"
CONVERSATION_ID = "test-complex-queries-conv"

# Define the 10 complex queries with their description and expected agents
COMPLEX_QUERIES = [
    {
        "id": 1,
        "query": "Compressor-1 has shown rising vibration over the last week and tripped twice yesterday. We followed SOP both times. Check if maintenance was overdue, compare pre-trip trends, and see if similar failure modes exist. Also pull any incident reports filed in the last 3 days.",
        "description": "Ramping diagnostic check for Compressor-1 covering alarms, trends, manuals, failure modes, and reports."
    },
    {
        "id": 2,
        "query": "All pumps in Unit-1 are showing intermittent pressure drops. Identify which ones violated limits in the last 24 hours, compare trends, check if they are compliant with operating SOP, and see if any known failure pattern matches.",
        "description": "Multi-asset diagnostic lookup for pressure drops on Unit-1 pumps."
    },
    {
        "id": 3,
        "query": "Why did Boiler-5 efficiency drop after last maintenance? Compare performance trends before and after maintenance, check what procedure was followed, and match against known degradation patterns.",
        "description": "Temporal comparison + degradation matching for Boiler-5."
    },
    {
        "id": 4,
        "query": "List all compressors that are currently running but had trips in the last week. For each, check if startup SOP was followed and identify any recurring failure signatures.",
        "description": "Multi-entity routing and analysis of running-but-tripped compressors."
    },
    {
        "id": 5,
        "query": "Compressor-2 did not trip but shows abnormal temperature spikes. Compare its trends with Compressor-1 (which tripped), check if both share the same failure mode, and verify if maintenance schedules are aligned.",
        "description": "Comparative diagnostics between Compressor-2 and Compressor-1."
    },
    {
        "id": 6,
        "query": "Check if any assets violated safety limits during the last shift. For those assets, pull alarm sequences, compare trends before violation, and verify compliance with safety SOP.",
        "description": "Unit/Plant-level safety threshold violation check."
    },
    {
        "id": 7,
        "query": "Why are we seeing repeated valve failures in Unit-2 despite following SOP? Compare failure logs, analyze trends before each failure, and check if SOP itself might be outdated.",
        "description": "Meta-reasoning about valve failure logs vs. SOP guidelines."
    },
    {
        "id": 8,
        "query": "Find assets that are compliant with SOP but still showing abnormal behavior. Compare their trends, identify anomalies, and check if any hidden failure modes are emerging.",
        "description": "Contradiction detection (SOP compliance check with telemetry anomalies)."
    },
    {
        "id": 9,
        "query": "For Compressor-1, correlate alarm frequency with vibration increase over the last month, check if maintenance intervals were followed, and determine if the issue is progressive degradation.",
        "description": "Long-term degradation and time-series alarm correlation."
    },
    {
        "id": 10,
        "query": "Which assets had incidents last week where SOP was followed but failure still occurred? For each, analyze trends, alarm patterns, and map to failure modes.",
        "description": "Report-first multi-source correlation."
    }
]

async def run_test():
    # Set mock current time for relative date queries (June 8, 2026)
    os.environ["ADVAIT_MOCK_NOW"] = "2026-06-08T00:00:00Z"

    print("=" * 80)
    print("         RUNNING ADVAIT COMPLEX QUERIES VALIDATION SUITE")
    print("=" * 80)
    
    for idx, item in enumerate(COMPLEX_QUERIES):
        q_id = item["id"]
        q_text = item["query"]
        desc = item["description"]
        
        # Rate limit safety sleep
        if idx > 0:
            print("\nWaiting 4.0 seconds to prevent rate limits...")
            await asyncio.sleep(4.0)
            
        print(f"\n[Test Case {q_id}] {desc}")
        print(f"Query: \"{q_text}\"")
        
        try:
            # 1. Run Pre-Orchestration Pipeline
            print("  -> Running pre-orchestration pipeline...")
            pipeline_result = await run_pipeline(
                message=q_text,
                session_id="session-123",
                conversation_id=CONVERSATION_ID,
                token=TEST_TOKEN
            )
            
            if pipeline_result.get("status") == "blocked_by_permissions":
                print("  Blocked by permissions")
                continue
            elif pipeline_result.get("status") == "needs_clarification":
                print("  Clarification required")
                continue
                
            task_plan = pipeline_result.get("task_plan", {})
            intent_result = pipeline_result.get("intent_result", {})
            primary_intent = intent_result.get("primary_intent", "UNKNOWN")
            asset_context = pipeline_result.get("asset_context", {})
            resolved_entities = pipeline_result.get("entities", {}).get("resolved_entities", {})
            
            print(f"     Resolved Intent: {primary_intent}")
            print(f"     Asset ID:        {asset_context.get('asset_id')}")
            print(f"     Planned Agents:  {[t.get('agent') for t in task_plan.get('execution_plan', [])]}")
            
            # 2. Run LangGraph Orchestration Layer
            print("  -> Executing LangGraph Orchestrator...")
            orchestrator_trace = await orchestrate_query(
                intent=primary_intent,
                asset_id=asset_context.get("asset_id"),
                time_range=task_plan.get("time_range"),
                query_text=q_text,
                user_role="engineer",
                token=TEST_TOKEN,
                conversation_id=CONVERSATION_ID,
                execution_plan=task_plan.get("execution_plan"),
                reasoning_mode=task_plan.get("reasoning_mode"),
                scope=resolved_entities.get("scope"),
                asset_type=resolved_entities.get("asset_type"),
                compliance_status=resolved_entities.get("compliance_status"),
                compliance_reference=resolved_entities.get("compliance_reference"),
                filters=resolved_entities.get("filters", []),
            )
            
            # Print trace results
            print("     Node Traces:")
            for node in orchestrator_trace.get("node_execution_trace", []):
                print(f"       - {node['node']}: {node['status']}")
                
            # Verify evidence content
            evidence = orchestrator_trace.get("evidence_package", {})
            alarm_ev = evidence.get("alarm_evidence") or {}
            trend_ev = evidence.get("trend_evidence") or {}
            doc_ev = evidence.get("document_evidence") or {}
            failure_ev = evidence.get("failure_evidence") or {}
            asset_ev = evidence.get("asset_evidence") or {}
            
            # Verify counts
            alarm_count = len(alarm_ev.get("alarms", [])) if alarm_ev else 0
            trend_count = len(trend_ev.get("trends", {})) if trend_ev else 0
            doc_count = len(doc_ev.get("documents", [])) if doc_ev else 0
            failure_count = len(failure_ev.get("failures", [])) if failure_ev else 0
            asset_present = "YES" if asset_ev and asset_ev.get("asset_id") else "NO"
            
            print("     Retrieved Evidence Summary:")
            print(f"       - Alarms:        {alarm_count}")
            print(f"       - Trends (tags): {trend_count}")
            print(f"       - Documents:     {doc_count}")
            print(f"       - Failure Modes: {failure_count}")
            print(f"       - Asset Status:  {asset_present}")
            
            errors = orchestrator_trace.get("errors", [])
            if errors:
                print(f"     Warnings/Errors: {errors}")
            else:
                print("     Status: SUCCESS")
                
        except Exception as e:
            print(f"  Crashed: {str(e)}")

if __name__ == "__main__":
    asyncio.run(run_test())
