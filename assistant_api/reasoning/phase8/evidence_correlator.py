import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Set
from assistant_api.reasoning.phase8.schemas import (
    CorrelatedEvidenceGraph,
    EvidenceNode,
    CorrelationEdge,
    EvidenceCluster
)

logger = logging.getLogger("advait_reasoning_evidence_correlator")

def parse_iso_timestamp(ts_str: Optional[str]) -> Optional[datetime]:
    """Helper to safely parse ISO timestamp strings."""
    if not ts_str:
        return None
    try:
        # Strip trailing Z and replace with UTC offset for python datetime compatibility
        cleaned = ts_str.replace("Z", "+00:00")
        return datetime.fromisoformat(cleaned)
    except Exception as e:
        logger.warning(f"Failed to parse timestamp '{ts_str}': {e}")
        return None

def correlate_evidence(
    grounded_context: dict,
    reasoning_package: dict
) -> CorrelatedEvidenceGraph:
    """
    Evidence Correlator — deterministic Python graph correlator.
    Constructs a unified graph of evidence items and Phase 7 findings,
    linking them via temporal, asset-based, and causal relations.
    """
    nodes: List[EvidenceNode] = []
    edges: List[CorrelationEdge] = []
    
    # 1. Build nodes from grounded context evidence
    evidence_items = grounded_context.get("evidence", [])
    for ev in evidence_items:
        ev_id = ev.get("evidence_id")
        if not ev_id:
            continue
        
        # Determine source agent
        source_agent = ev.get("provenance", {}).get("agent") or f"{ev.get('evidence_type')}_agent"
        
        node = EvidenceNode(
            evidence_id=ev_id,
            source_agent=source_agent,
            timestamp=ev.get("timestamp"),
            asset_id=ev.get("asset_id"),
            content=ev
        )
        nodes.append(node)
        
    # 2. Build nodes from Phase 7 findings
    findings = reasoning_package.get("answer", {}).get("findings", [])
    for f in findings:
        f_id = f.get("finding_id")
        if not f_id:
            continue
            
        node = EvidenceNode(
            evidence_id=f_id,
            source_agent="reasoning_agent",
            timestamp=None,
            asset_id=None,
            content=f
        )
        nodes.append(node)
        
    # Create maps for fast lookup
    node_map = {n.evidence_id: n for n in nodes}
    
    # 3. Detect Correlations (Edges)
    # 3.1 Causal correlations (Findings -> Cited Evidence)
    for f in findings:
        f_id = f.get("finding_id")
        cited_evs = f.get("evidence_ids", [])
        for cev in cited_evs:
            if cev in node_map:
                edges.append(CorrelationEdge(
                    source_id=f_id,
                    target_id=cev,
                    correlation_type="causal",
                    weight=1.0
                ))
                
    # 3.2 Asset & Temporal correlations among evidence items
    ev_nodes = [n for n in nodes if n.source_agent != "reasoning_agent"]
    for i in range(len(ev_nodes)):
        for j in range(i + 1, len(ev_nodes)):
            n1 = ev_nodes[i]
            n2 = ev_nodes[j]
            
            # Asset overlap
            if n1.asset_id and n2.asset_id and n1.asset_id == n2.asset_id:
                edges.append(CorrelationEdge(
                    source_id=n1.evidence_id,
                    target_id=n2.evidence_id,
                    correlation_type="asset",
                    weight=0.5
                ))
                
            # Temporal overlap (within 10 minutes / 600s)
            t1 = parse_iso_timestamp(n1.timestamp)
            t2 = parse_iso_timestamp(n2.timestamp)
            if t1 and t2:
                diff_seconds = abs((t1 - t2).total_seconds())
                if diff_seconds <= 600:
                    # Scale weight based on closeness (0.0 to 1.0)
                    weight = 1.0 - (diff_seconds / 600.0)
                    edges.append(CorrelationEdge(
                        source_id=n1.evidence_id,
                        target_id=n2.evidence_id,
                        correlation_type="temporal",
                        weight=round(weight, 2)
                    ))

    # 4. Find Connected Components (Clusters)
    # Simple BFS components finder
    adjacency: Dict[str, List[str]] = {n.evidence_id: [] for n in nodes}
    for e in edges:
        adjacency[e.source_id].append(e.target_id)
        adjacency[e.target_id].append(e.source_id)
        
    visited: Set[str] = set()
    clusters: List[EvidenceCluster] = []
    cluster_idx = 1
    
    for n in nodes:
        nid = n.evidence_id
        if nid not in visited:
            # New cluster
            component: List[str] = []
            queue = [nid]
            visited.add(nid)
            
            while queue:
                current = queue.pop(0)
                component.append(current)
                for neighbor in adjacency[current]:
                    if neighbor not in visited:
                        visited.add(neighbor)
                        queue.append(neighbor)
            
            # Formulate cluster reason
            assets_in_cluster = {node_map[cid].asset_id for cid in component if node_map[cid].asset_id}
            agents_in_cluster = {node_map[cid].source_agent for cid in component}
            
            assets_str = f"Asset {', '.join(assets_in_cluster)}" if assets_in_cluster else "System Wide"
            agents_str = f"Agents: {', '.join(agents_in_cluster)}"
            reason = f"Correlated component linking {assets_str} across {agents_str}"
            
            clusters.append(EvidenceCluster(
                cluster_id=f"CLS-{cluster_idx:03d}",
                evidence_ids=component,
                reason=reason
            ))
            cluster_idx += 1
            
    # 5. Compute Composite Correlation Score
    # Simple formula: density of the graph weighted by correlation types
    if not nodes:
        correlation_score = 0.0
    else:
        total_weight = sum(e.weight for e in edges)
        # Max theoretical edges is N*(N-1)/2, but let's normalize using a pragmatic denominator
        normalization_factor = max(1.0, len(nodes) * 1.5)
        correlation_score = min(1.0, total_weight / normalization_factor)
        
    return CorrelatedEvidenceGraph(
        nodes=nodes,
        edges=edges,
        clusters=clusters,
        correlation_score=round(correlation_score, 2)
    )
