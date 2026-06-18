import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List

logger = logging.getLogger("advait_audit_logger")

class AuditLogger:
    """
    Structured logger that outputs correlation IDs, performance summaries,
    and agent routing results to audit logs.
    """
    def log_request(self, state: Dict[str, Any], correlation_context: Dict[str, Any]) -> dict:
        request_id = correlation_context.get("request_id", "req-unknown")
        correlation_id = correlation_context.get("correlation_id", "conv-unknown")
        user_id = correlation_context.get("user_id", "user-unknown")
        
        execution_summary = state.get("execution_summary") or {}
        successful = execution_summary.get("successful_agents") or []
        failed = execution_summary.get("failed_agents") or []
        warnings = execution_summary.get("warnings") or []
        
        audit_record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": request_id,
            "correlation_id": correlation_id,
            "user_id": user_id,
            "intent": state.get("primary_intent") or "UNKNOWN",
            "successful_agents": successful,
            "failed_agents": failed,
            "warnings_count": len(warnings),
            "node_trace_length": len(state.get("node_execution_trace") or [])
        }
        
        logger.info(f"[AUDIT] {json.dumps(audit_record)}")
        return audit_record
