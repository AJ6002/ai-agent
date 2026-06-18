"""
ADVAIT Assistant API — Shared Pydantic Models
Request/Response schemas for the POST /assistant/chat endpoint.
"""

from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from enum import Enum


class ScopeType(str, Enum):
    PLANT = "PLANT"
    SITE = "SITE"
    UNIT = "UNIT"
    ASSET = "ASSET"
    FLEET = "FLEET"


# ---------------------------------------------------------------------------
# REQUEST MODEL
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    """
    Payload sent by the frontend (or Postman) to the assistant.

    Fields:
        message          - Raw natural language query from the user.
        session_id       - Active ADVAIT platform session ID.
        conversation_id  - Ongoing conversation ID (for context carryover).
        selected_asset_id - (Optional) Asset ID explicitly selected in the UI.
        current_page      - (Optional) ADVAIT page the user is viewing.
        timestamp         - (Optional) Client-side ISO 8601 timestamp.
    """
    message: Optional[str] = Field(None, description="User's natural language query")
    session_id: str = Field(..., description="Active session ID from ADVAIT platform")
    conversation_id: Optional[str] = Field(None, description="Ongoing conversation ID")
    selected_asset_id: Optional[str] = Field(None, description="Asset explicitly selected in UI")
    current_page: Optional[str] = Field(None, description="ADVAIT page user is on")
    timestamp: Optional[str] = Field(None, description="Client-side ISO 8601 timestamp")
    clarification_id: Optional[str] = Field(None, description="ID of pending clarification to resume")
    answers: Optional[Dict[str, Any]] = Field(None, description="Submitted answers to clarification widgets")


# ---------------------------------------------------------------------------
# PENDING CLARIFICATION MODEL (SESSION STORE)
# ---------------------------------------------------------------------------
class PendingClarification(BaseModel):
    """
    Object tracking the state of an active/pending clarification request.
    Stored in the Clarification Session Store with a 15-minute TTL.
    """
    clarification_id: str = Field(..., description="Unique clarification identifier")
    conversation_id: str = Field(..., description="Active conversation identifier")
    intent: str = Field(..., description="The detected query intent")
    missing_parameters: list[str] = Field(..., description="List of required parameters that are missing/ambiguous")
    resolved_parameters: Dict[str, Any] = Field(default={}, description="Key-value pairs of parameters that have been resolved")
    pending_context: Dict[str, Any] = Field(..., description="Complete pre-clarification pipeline context dictionary")
    status: str = Field("pending", description="One of: pending, resolved")
    created_at: str = Field(..., description="ISO timestamp of when the clarification was created")
    expires_at: str = Field(..., description="ISO timestamp after which the clarification session is expired")
    original_query: str = Field(..., description="The original user query text that triggered clarification")


# ---------------------------------------------------------------------------
# SOURCE REFERENCE MODEL
# ---------------------------------------------------------------------------
class SourceReference(BaseModel):
    """
    A traceable data source attached to the response.
    Tells the user exactly where the answer data came from.
    """
    source_type: str          # e.g. "alarm", "historian", "document", "report"
    label: str                # Human-readable label, e.g. "Alarm ALM-EVT-90421"
    reference_id: Optional[str] = None    # Alarm ID, chunk ID, report ID, etc.
    detail: Optional[str] = None          # Short description of what was used


# ---------------------------------------------------------------------------
# RESPONSE MODEL
# ---------------------------------------------------------------------------
class ChatResponse(BaseModel):
    """
    Response returned by the assistant to the frontend (or Postman).

    Fields:
        response_text     - Final natural language answer to the user.
        sources           - List of data sources that backed the answer.
        suggested_actions - Follow-up questions or actions suggested.
        intent            - Detected intent (e.g. DIAGNOSTIC_RCA).
        resolved_asset_id - Asset ID resolved from the query.
        session_id        - Echo of the incoming session_id.
        conversation_id   - Conversation ID (auto-generated if not provided).
        request_id        - Unique ID for this specific request (for tracing).
        status            - "ok" | "error" | "clarification_needed"
    """
    response_text: str
    sources: list[SourceReference] = []
    suggested_actions: list[str] = []
    primary_intent: Optional[str] = None
    secondary_intents: list[str] = []
    visualization_intent: Optional[str] = None
    resolved_asset_id: Optional[str] = None
    asset_scope: Optional[str] = None
    candidates: Optional[list[dict]] = None
    session_id: str
    conversation_id: Optional[str] = None
    request_id: str
    status: str = "ok"
    
    # Phase 3.5 Clarification & Render routing
    response_type: str = "answer" # "answer", "clarification", "visualization", "error", "permission_denied", "no_data"
    widgets: list[dict] = []
    clarification_id: Optional[str] = None
    resolution_banner: Optional[str] = None
    gap_type: Optional[str] = None
    classification: Optional[str] = None
    
    pipeline_trace: Optional[Dict[str, Any]] = None
    activity_trace: Optional[list[dict]] = None

    # Developer-facing full pipeline markdown trace (Issue 10 fix)
    debug_trace: Optional[str] = None



# ---------------------------------------------------------------------------
# INTENT CLASSIFICATION SCHEMA (GEMINI STRUCTURED OUTPUT CONTRACT)
# ---------------------------------------------------------------------------
class IntentClassification(BaseModel):
    """
    Structured output contract for the Gemini LLM intent classifier.
    The LLM is the primary (and only) classifier for free-text queries.
    """
    primary_intent: str = Field(
        description=(
            "Must be one of: DIAGNOSTIC_RCA, ALARM_QUERY, TREND_QUERY, DOCUMENT_QUERY, "
            "ASSET_DETAILS, ASSET_DISCOVERY, ASSET_SEARCH, ASSET_HIERARCHY, REPORT_QUERY, "
            "AGGREGATION_QUERY, ASSET_COMPLIANCE_QUERY, ASSET_COMPARISON, MAINTENANCE_QUERY, UNKNOWN"
        )
    )
    secondary_intents: list[str] = Field(
        default=[],
        description="Additional intents if the user is asking for more than one type of data."
    )
    visualization_intent: str = Field(
        default="NONE",
        description="E.g. TREND_CHART, ALARM_TABLE, COMPLIANCE_TABLE, NONE"
    )
    query_scope: str = Field(
        default="single_asset",
        description="One of: single_asset (maps to ASSET), unit (maps to UNIT), plant (maps to PLANT), site (maps to SITE), fleet (maps to FLEET)"
    )
    confidence: float = Field(
        ge=0.0, le=1.0,
        description="Classification confidence from 0.0 to 1.0"
    )
    reasoning_mode: str = Field(
        default="RETRIEVAL_ONLY",
        description="One of: RCA, RETRIEVAL_ONLY, RULE_BASED, FILTER_AND_COUNT, COMPLIANCE_CHECK"
    )
    reason: str = Field(
        description="Brief explanation of why this intent was selected."
    )
    needs_clarification: bool = Field(
        default=False,
        description="True if the query is genuinely ambiguous even with the available context."
    )
