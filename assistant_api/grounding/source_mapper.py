import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Tuple
from assistant_api.grounding.schemas import SourceReference, EvidenceItem

logger = logging.getLogger("advait_grounding_source_mapper")

def _make_evidence_id(source_id: str, prefix: str) -> str:
    """Helper to prevent double prefixing of evidence IDs."""
    source_id_str = str(source_id)
    if source_id_str.lower().startswith(prefix.lower()):
        return source_id_str
    return f"{prefix}{source_id_str}"

def map_sources_and_evidence(
    results: Dict[str, Any], 
    status: Dict[str, Any],
    expected_agents: List[str]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Maps validated raw agent outputs to unified SourceReference and EvidenceItem dictionaries.
    
    Returns:
        A tuple of (source_refs_list, evidence_items_list) containing dictionaries matching the schemas.
    """
    source_refs = []
    evidence_items = []
    
    # 1. Map Source References
    # Map all expected agents to source references, identifying missing/partial/complete retrieval
    for agent in expected_agents:
        agent_status = status.get(agent, "failed")
        
        # Determine source reference details based on the agent name
        source_ref_id = f"SRC-{agent.upper().replace('_', '-')}"
        
        if agent == "alarm_agent":
            label = "Alarm History Service"
            source_type = "alarm_service"
        elif agent == "trend_agent":
            label = "SCADA Historian Telemetry Service"
            source_type = "historian_api"
        elif agent == "document_agent":
            label = "Engineering Document Retrieval DB"
            source_type = "doc_retrieval"
        elif agent == "failure_agent":
            label = "FMEA Failure Modes & Incidents DB"
            source_type = "failure_database"
        elif agent == "asset_agent":
            label = "ADVAIT Canonical Asset Register"
            source_type = "asset_catalog"
        elif agent == "maintenance_agent":
            label = "Enterprise Maintenance & Work Orders DB"
            source_type = "maintenance_db"
        else:
            label = f"Agent Service: {agent}"
            source_type = "asset_catalog"
            
        completeness = "complete"
        if agent_status == "failed":
            completeness = "missing"
        elif not results.get(agent):
            completeness = "missing"
            
        source_ref = SourceReference(
            source_ref_id=source_ref_id,
            label=label,
            source_type=source_type,
            completeness=completeness,
            retrieved_at=datetime.now(timezone.utc).isoformat(),
            details=f"Status: {agent_status}"
        )
        source_refs.append(source_ref.model_dump())

    # Create a helper mapping of agent -> source_ref_id
    agent_src_map = {f"{a}": f"SRC-{a.upper().replace('_', '-')}" for a in expected_agents}

    # 2. Map Evidence Items
    # Process each successful agent output
    for agent, stat in status.items():
        if stat != "success":
            continue
            
        data = results.get(agent)
        if not data:
            continue
            
        source_ref_id = agent_src_map.get(agent, f"SRC-{agent.upper().replace('_', '-')}")
        
        # Map Alarm Items
        if agent == "alarm_agent":
            alarms = data.get("alarms", [])
            for item in alarms:
                source_id = item.get("source_id") or "UNKNOWN"
                # Stable derived ID
                evidence_id = _make_evidence_id(source_id, "ALM-")
                
                # Check completeness
                item_completeness = "complete" if (item.get("timestamp") and item.get("description")) else "partial"
                
                ev = EvidenceItem(
                    evidence_id=evidence_id,
                    evidence_type="alarm",
                    category="Observation",
                    asset_id=item.get("asset_id"),
                    description=item.get("description", "No description available"),
                    value=item.get("severity"),
                    unit=None,
                    timestamp=item.get("timestamp"),
                    source_ref_id=source_ref_id,
                    completeness=item_completeness,
                    provenance={
                        "agent": agent,
                        "api_endpoint": "GET /api/v1/alarms/history",
                        "source_id": source_id
                    },
                    raw_payload=item
                )
                evidence_items.append(ev.model_dump())
                
        # Map Historian Trend Items
        elif agent == "trend_agent":
            trends = data.get("trends", {})
            for tag, stats in trends.items():
                evidence_id = _make_evidence_id(tag, "TRD-")
                
                # Check completeness
                item_completeness = "complete" if stats.get("avg") is not None else "partial"
                
                ev = EvidenceItem(
                    evidence_id=evidence_id,
                    evidence_type="trend",
                    category="Observation",
                    asset_id=stats.get("asset_id"),
                    description=f"Historian statistics for tag: {tag}",
                    value=stats.get("avg"), # Main telemetry value represented by average
                    unit=stats.get("unit"),
                    timestamp=stats.get("retrieved_at"),
                    source_ref_id=source_ref_id,
                    completeness=item_completeness,
                    provenance={
                        "agent": agent,
                        "api_endpoint": "GET /api/v1/historian/trends",
                        "source_id": tag
                    },
                    raw_payload=stats
                )
                evidence_items.append(ev.model_dump())
                
        # Map Document Chunks
        elif agent == "document_agent":
            docs = data.get("documents", [])
            for item in docs:
                source_id = item.get("source_id") or "UNKNOWN"
                evidence_id = _make_evidence_id(source_id, "DOC-")
                
                item_completeness = "complete" if item.get("text") else "partial"
                
                ev = EvidenceItem(
                    evidence_id=evidence_id,
                    evidence_type="document",
                    category="Reference",
                    asset_id=item.get("asset_id"),
                    description=item.get("text", ""),
                    value=item.get("page"),
                    unit=item.get("source"),
                    timestamp=item.get("retrieved_at"),
                    source_ref_id=source_ref_id,
                    completeness=item_completeness,
                    provenance={
                        "agent": agent,
                        "api_endpoint": "POST /api/v1/retrieve/documents",
                        "source_id": source_id
                    },
                    raw_payload=item
                )
                evidence_items.append(ev.model_dump())
                
        # Map Failure Catalog & Incidents
        elif agent == "failure_agent":
            failures = data.get("failures", [])
            for item in failures:
                failure_id = item.get("failure_id") or item.get("source_id") or "UNKNOWN"
                # Determine if failure mode or incident
                is_incident = "incident" in failure_id.lower() or item.get("source_type") == "incidents"
                
                evidence_id = _make_evidence_id(failure_id, "INC-") if is_incident else _make_evidence_id(failure_id, "FMEA-")
                evidence_type = "incident" if is_incident else "failure_mode"
                
                item_completeness = "complete" if item.get("description") else "partial"
                
                ev = EvidenceItem(
                    evidence_id=evidence_id,
                    evidence_type=evidence_type,
                    category="Inference",
                    asset_id=item.get("asset_id"),
                    description=item.get("description", ""),
                    value=item.get("component"),
                    unit=item.get("maintenance_status"),
                    timestamp=item.get("timestamp"),
                    source_ref_id=source_ref_id,
                    completeness=item_completeness,
                    provenance={
                        "agent": agent,
                        "api_endpoint": "GET /api/v1/incidents" if is_incident else "GET /api/v1/failure-modes",
                        "source_id": failure_id
                    },
                    raw_payload=item
                )
                evidence_items.append(ev.model_dump())
                
        # Map Asset Catalog Status
        elif agent == "asset_agent":
            assets = data.get("assets", [])
            for item in assets:
                asset_id = item.get("asset_id") or "UNKNOWN"
                evidence_id = _make_evidence_id(asset_id, "AST-")
                
                item_completeness = "complete" if item.get("status") else "partial"
                
                ev = EvidenceItem(
                    evidence_id=evidence_id,
                    evidence_type="asset",
                    category="Observation",
                    asset_id=asset_id,
                    description=f"Asset registration name: {item.get('asset_name')}",
                    value=item.get("status"),
                    unit=item.get("asset_name"),
                    timestamp=item.get("retrieved_at"),
                    source_ref_id=source_ref_id,
                    completeness=item_completeness,
                    provenance={
                        "agent": agent,
                        "api_endpoint": "GET /api/v1/assets/lookup",
                        "source_id": asset_id
                    },
                    raw_payload=item
                )
                evidence_items.append(ev.model_dump())
                
        # Map Maintenance Work Orders
        elif agent == "maintenance_agent":
            wos = data.get("work_orders", [])
            for item in wos:
                wo_id = item.get("wo_id") or item.get("source_id") or "UNKNOWN"
                evidence_id = _make_evidence_id(wo_id, "WO-")
                
                item_completeness = "complete" if (item.get("status") and item.get("description")) else "partial"
                
                # Note: mapped to "report" EvidenceType as it represents work order logs,
                # but with direct provenance to WO.
                ev = EvidenceItem(
                    evidence_id=evidence_id,
                    evidence_type="report",
                    category="Reference",
                    asset_id=item.get("asset_id"),
                    description=item.get("description", ""),
                    value=item.get("status"),
                    unit=item.get("priority"),
                    timestamp=item.get("created_at"),
                    source_ref_id=source_ref_id,
                    completeness=item_completeness,
                    provenance={
                        "agent": agent,
                        "api_endpoint": "GET /api/v1/maintenance/history",
                        "source_id": wo_id
                    },
                    raw_payload=item
                )
                evidence_items.append(ev.model_dump())
                
    return source_refs, evidence_items
