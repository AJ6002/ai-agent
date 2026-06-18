import logging
from typing import List, Dict, Any, Tuple

logger = logging.getLogger("advait_grounding_conflict_resolver")

def resolve_conflicts(evidence_items: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Scans mapped evidence items, applies deterministic conflict resolution rules,
    modifies items in-place (if resolved), and returns a list of detected conflicts.
    
    Returns:
        A tuple of (resolved_evidence_items, conflicts_detected)
    """
    conflicts_detected = []
    
    # 1. Telemetry Duplicate conflict (Rule A)
    # Group trend items by tag (evidence_id)
    trend_groups = {}
    other_items = []
    for item in evidence_items:
        if item.get("evidence_type") == "trend":
            eid = item.get("evidence_id")
            trend_groups.setdefault(eid, []).append(item)
        else:
            other_items.append(item)
            
    resolved_trends = []
    conflict_counter = 1
    
    for tag_id, items in trend_groups.items():
        if len(items) > 1:
            values = [x.get("value") for x in items if x.get("value") is not None]
            if len(values) > 1:
                avg_val = sum(values) / len(values)
                # Keep the first trend item, update its value
                merged_item = items[0]
                merged_item["value"] = round(avg_val, 4)
                merged_item["description"] += f" (Merged from {len(items)} conflicting telemetry logs)"
                resolved_trends.append(merged_item)
                
                conflicts_detected.append({
                    "conflict_id": f"CNF-TRD-{conflict_counter}",
                    "target_entity": f"historian.tag.{tag_id.replace('TRD-', '')}",
                    "values": values,
                    "resolved": True,
                    "resolution_applied": "Average",
                    "reason": f"Duplicate telemetry readings for {tag_id} were averaged."
                })
                conflict_counter += 1
            else:
                resolved_trends.append(items[0])
        else:
            resolved_trends.extend(items)
            
    evidence_items = resolved_trends + other_items

    # 2. Alarm State Conflict (Rule B)
    # Find duplicate alarms with the same source_id but conflicting states/descriptions
    alarm_groups = {}
    for item in evidence_items:
        if item.get("evidence_type") == "alarm":
            source_id = item.get("provenance", {}).get("source_id", "UNKNOWN")
            alarm_groups.setdefault(source_id, []).append(item)
            
    for source_id, items in alarm_groups.items():
        if len(items) > 1:
            descriptions = [x.get("description") for x in items]
            # Flag as unresolved conflict, force one description
            conflicts_detected.append({
                "conflict_id": f"CNF-ALM-{conflict_counter}",
                "target_entity": f"alarm.source.{source_id}",
                "values": descriptions,
                "resolved": False,
                "resolution_applied": None,
                "reason": "Duplicate alarm records found with conflicting statuses or timestamps."
            })
            conflict_counter += 1

    # 3. Asset Status vs Active Alarm (Rule C)
    # If asset status is normal but there is a high-severity active alarm for the same asset
    asset_statuses = {x.get("asset_id"): x for x in evidence_items if x.get("evidence_type") == "asset"}
    active_critical_alarms = [x for x in evidence_items if x.get("evidence_type") == "alarm" and str(x.get("value")).lower() in ["critical", "high"]]
    
    for alarm in active_critical_alarms:
        aid = alarm.get("asset_id")
        if aid in asset_statuses:
            asset_item = asset_statuses[aid]
            if asset_item.get("value") == "normal":
                # Override asset status to Alarm_Active for safety
                asset_item["value"] = "Alarm_Active"
                asset_item["description"] += f" (Overridden: Active Critical Alarm {alarm.get('evidence_id')} detected)"
                
                conflicts_detected.append({
                    "conflict_id": f"CNF-AST-{conflict_counter}",
                    "target_entity": f"asset.status.{aid}",
                    "values": ["normal", "Alarm_Active"],
                    "resolved": False,
                    "resolution_applied": "Pessimistic Override to Alarm_Active",
                    "reason": f"Asset register reports 'normal' status but critical active alarm {alarm.get('evidence_id')} is present."
                })
                conflict_counter += 1

    return evidence_items, conflicts_detected
