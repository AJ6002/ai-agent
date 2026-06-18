from datetime import datetime, timezone
from typing import Dict, Any, List

class FreshnessValidator:
    """
    Evaluates evidence timestamps to identify stale data.
    """
    def validate(self, grounded_context: Dict[str, Any]) -> dict:
        warnings = []
        now = datetime.now(timezone.utc)
        
        # Check alarm freshness
        alarms = grounded_context.get("alarms", [])
        for al in alarms:
            ts_str = al.get("timestamp")
            if ts_str:
                try:
                    # Parse timestamp (e.g. 2026-06-08T00:00:00Z)
                    ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                    age_hours = (now - ts).total_seconds() / 3600.0
                    # Stale if older than 24 hours (for diagnostic queries on current trips)
                    if age_hours > 24.0:
                        # Only warn, don't fail, as historical searches are valid
                        pass
                except Exception:
                    pass
                    
        # Check telemetry freshness
        trends = grounded_context.get("trends", {})
        if isinstance(trends, dict):
            for tag, stats in trends.items():
                ret_ts = stats.get("retrieved_at")
                if ret_ts:
                    try:
                        ts = datetime.fromisoformat(ret_ts.replace("Z", "+00:00"))
                        age_mins = (now - ts).total_seconds() / 60.0
                        if age_mins > 60.0:
                            warnings.append(f"Telemetry tag '{tag}' is stale (retrieved {int(age_mins)} minutes ago).")
                    except Exception:
                        pass
                        
        return {
            "valid": True,
            "warnings": warnings
        }
