import unittest
import asyncio
import os
import sys
from unittest.mock import patch, AsyncMock, MagicMock

# Ensure assistant_api is importable
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from assistant_api.pipeline import run_pipeline
from assistant_api.pipeline.asset_resolver import resolve_asset
from assistant_api.pipeline.clarification_manager import check_clarification_needs
from assistant_api.pipeline.ambiguity_resolver import resolve_ambiguity

TEST_TOKEN = "mock-token-engineer"

class TestResolutionFramework(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        # Set mock current time
        os.environ["ADVAIT_MOCK_NOW"] = "2026-06-08T00:00:00Z"
        
        # Patch detect_intent to avoid hit rate limits / transient API keys 503 failures
        self.detect_intent_patcher = patch("assistant_api.pipeline.detect_intent", new_callable=AsyncMock)
        self.mock_detect_intent = self.detect_intent_patcher.start()
        
        async def mock_detect_intent_side_effect(message, *args, **kwargs):
            msg = message.lower()
            if "violated safety limits" in msg:
                return {
                    "primary_intent": "SAFETY_COMPLIANCE_ANALYSIS",
                    "secondary_intents": [],
                    "visualization_intent": "NONE",
                    "query_scope": "plant",
                    "confidence": 0.95,
                    "reasoning_mode": "RETRIEVAL_ONLY",
                    "reason": "Mocked plant scope compliance query",
                    "needs_clarification": False
                }
            elif "trend" in msg:
                return {
                    "primary_intent": "TREND_QUERY",
                    "secondary_intents": [],
                    "visualization_intent": "TREND_CHART",
                    "query_scope": "single_asset",
                    "confidence": 0.95,
                    "reasoning_mode": "RETRIEVAL_ONLY",
                    "reason": "Mocked trend query",
                    "needs_clarification": False
                }
            return {
                "primary_intent": "UNKNOWN",
                "secondary_intents": [],
                "visualization_intent": "NONE",
                "query_scope": "single_asset",
                "confidence": 0.95,
                "reasoning_mode": "RETRIEVAL_ONLY",
                "reason": "Mocked unknown query",
                "needs_clarification": False
            }
        self.mock_detect_intent.side_effect = mock_detect_intent_side_effect

    def tearDown(self):
        self.detect_intent_patcher.stop()

    async def test_layer1_plant_scope_bypass(self):
        # Category 2 query: fleet/plant level, no single asset clarification should trigger
        query = "Check if any assets violated safety limits during the last shift."
        res = await run_pipeline(
            message=query,
            session_id="session-123",
            conversation_id="test-conv",
            token=TEST_TOKEN,
        )
        self.assertEqual(res.get("status"), "ok")
        asset_ctx = res.get("asset_context", {})
        self.assertEqual(asset_ctx.get("resolution_source"), "bypass_rule")
        self.assertEqual(asset_ctx.get("confidence"), 1.0)
        self.assertIsNone(asset_ctx.get("asset_id"))

    async def test_layer1_active_dashboard(self):
        # Query with current_page pointing to Compressor-1
        query = "Show trends"
        res = await run_pipeline(
            message=query,
            session_id="session-123",
            conversation_id="test-conv",
            token=TEST_TOKEN,
            current_page="/assets/COMP-001"
        )
        self.assertEqual(res.get("status"), "ok")
        asset_ctx = res.get("asset_context", {})
        self.assertEqual(asset_ctx.get("asset_id"), "COMP-001")
        self.assertEqual(asset_ctx.get("resolution_source"), "active_dashboard")
        self.assertEqual(asset_ctx.get("confidence"), 0.92)
        self.assertIn("Showing Compressor-1 trends (auto-resolved from active dashboard)", res.get("resolution_banner", ""))

    async def test_layer2_llm_disambiguation(self):
        # Query with candidates, resolved by Layer 2 LLM (mocked API post to avoid 503/429 limits)
        query = "show trend of the compressor"
        history = [
            {"role": "user", "content": "How is Compressor-1 doing?"},
            {"role": "assistant", "content": "Compressor-1 is running normal at 75% load."}
        ]
        candidates = [
            {"asset_id": "COMP-001", "asset_name": "Compressor-1"},
            {"asset_id": "COMP-002", "asset_name": "Compressor-2"}
        ]
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": '{"resolved_asset_id": "COMP-001", "confidence": 0.92, "reason": "Mocked LLM resolution"}'
                            }
                        ]
                    }
                }
            ]
        }
        
        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = mock_response
            res = await resolve_ambiguity(
                query=query,
                candidates=candidates,
                conversation_history=history,
                current_page=None
            )
            self.assertEqual(res.get("resolved_asset_id"), "COMP-001")
            self.assertEqual(res.get("confidence"), 0.92)

    async def test_layer2_candidate_gating(self):
        # Query matching more than 10 candidates -> LLM is bypassed (confidence = 0.0)
        candidates = [{"asset_id": f"COMP-{i:03d}", "asset_name": f"Compressor-{i}"} for i in range(12)]
        res = await resolve_ambiguity(
            query="show trend",
            candidates=candidates,
            conversation_history=[],
            current_page=None
        )
        self.assertEqual(res["confidence"], 0.0)
        self.assertIsNone(res["resolved_asset_id"])

    async def test_layer3_compound_gaps(self):
        # Mandated parameters missing -> compound clarification payload with gap_type
        # Diagnostic RCA query requires asset AND time_range. Let's make sure it prompts for both.
        
        intent_res = {"primary_intent": "DIAGNOSTIC_RCA", "confidence": 0.9}
        asset_ctx = {"status": "needs_clarification", "candidates": [], "confidence": 0.0}
        entities = {"time": {}, "resolved_entities": {}}
        
        res = check_clarification_needs(
            message="Investigate trip",
            intent_result=intent_res,
            asset_context=asset_ctx,
            entities=entities,
            session_context={"role": "Engineer", "site_id": "SITE-PLANTA"},
            conversation_id="test-conv"
        )
        self.assertIsNotNone(res)
        self.assertEqual(res["status"], "clarification_needed")
        self.assertEqual(res["gap_type"], "INCOMPLETE") # multiple parameter gaps
        self.assertEqual(len(res["widgets"]), 2) # asset selector + time range selector

        # Incompatible assets in ASSET_COMPARISON query -> CONFLICTING
        asset_ctx_comp = {
            "status": "resolved",
            "asset_ids": ["COMP-001", "PMP-001"],
            "assets": [
                {"asset_id": "COMP-001", "asset_name": "Compressor-1", "asset_type": "COMPRESSOR"},
                {"asset_id": "PMP-001", "asset_name": "Pump-1", "asset_type": "PUMP"}
            ]
        }
        res_comp = check_clarification_needs(
            message="Compare Compressor-1 and Pump-1",
            intent_result={"primary_intent": "ASSET_COMPARISON", "confidence": 0.9},
            asset_context=asset_ctx_comp,
            entities={"resolved_entities": {"asset_ids": ["COMP-001", "PMP-001"]}},
            session_context={"role": "Engineer"},
            conversation_id="test-conv"
        )
        self.assertIsNotNone(res_comp)
        self.assertEqual(res_comp["gap_type"], "CONFLICTING")

if __name__ == "__main__":
    unittest.main()
