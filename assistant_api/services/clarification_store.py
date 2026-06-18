import uuid
from typing import Dict, Any, Optional
from datetime import datetime, timezone, timedelta

from assistant_api.models import PendingClarification

class ClarificationStore:
    """
    In-memory store for Phase 3.5 Clarifications.
    Enforces a 15-minute TTL to prevent stale session corruption.
    """
    def __init__(self):
        self._store: Dict[str, PendingClarification] = {}

    def create_clarification(
        self,
        conversation_id: str,
        intent: str,
        missing_fields: list[str],
        pending_context: Dict[str, Any],
        original_query: str,
        ttl_minutes: int = 15
    ) -> str:
        """
        Stores a pending clarification request and returns its unique ID.
        """
        clarification_id = f"CLAR-{uuid.uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(minutes=ttl_minutes)
        
        clar = PendingClarification(
            clarification_id=clarification_id,
            conversation_id=conversation_id,
            intent=intent,
            missing_parameters=missing_fields,
            resolved_parameters={},
            pending_context=pending_context,
            status="pending",
            created_at=now.isoformat(),
            expires_at=expires_at.isoformat(),
            original_query=original_query
        )
        self._store[clarification_id] = clar
        return clarification_id

    def get_clarification(self, clarification_id: str) -> Optional[PendingClarification]:
        """
        Retrieves a pending clarification request, automatically checking expiration.
        """
        clar = self._store.get(clarification_id)
        if not clar:
            return None
            
        # Check TTL expiration
        try:
            expires_at = datetime.fromisoformat(clar.expires_at)
            if datetime.now(timezone.utc) > expires_at:
                # Expired! Remove from store.
                self.delete_clarification(clarification_id)
                return None
        except Exception:
            pass
            
        return clar

    def mark_resolved(self, clarification_id: str, resolved_answers: Optional[Dict[str, Any]] = None) -> None:
        """
        Marks a clarification as resolved to prevent duplicate submissions.
        """
        clar = self._store.get(clarification_id)
        if clar:
            clar.status = "resolved"
            if resolved_answers:
                clar.resolved_parameters = resolved_answers

    def delete_clarification(self, clarification_id: str) -> None:
        """
        Removes a clarification entirely.
        """
        self._store.pop(clarification_id, None)

# Singleton instance for the POC
clarification_store = ClarificationStore()
