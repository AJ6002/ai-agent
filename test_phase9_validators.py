import unittest
from assistant_api.validators.citation_validator import CitationValidator
from assistant_api.validators.hallucination_validator import HallucinationValidator
from assistant_api.validators.freshness_validator import FreshnessValidator
from assistant_api.validators.security_validator import SecurityValidator
from assistant_api.validators.visualization_validator import VisualizationValidator
from assistant_api.validators.confidence_validator import ConfidenceValidator
from assistant_api.validators.size_validator import SizeValidator
from assistant_api.delivery.response_validator import DeliveryOrchestrator

class TestPhase9Validators(unittest.TestCase):
    
    def setUp(self):
        self.citation_val = CitationValidator()
        self.hallucination_val = HallucinationValidator()
        self.freshness_val = FreshnessValidator()
        self.security_val = SecurityValidator()
        self.visualization_val = VisualizationValidator()
        self.confidence_val = ConfidenceValidator()
        self.size_val = SizeValidator()
        self.orchestrator = DeliveryOrchestrator()

    def test_citation_validator_cleanup_and_coverage(self):
        answer = "Compressor-1 tripped due to bearing failure."
        citations = [
            {"source": "doc1.pdf", "page": 1, "text": "Compressor-1 details"},
            {"source": "doc1.pdf", "page": 1, "text": "Compressor-1 details"} # Duplicate
        ]
        res = self.citation_val.validate(answer, citations)
        self.assertTrue(res["valid"])
        self.assertEqual(len(res["citations"]), 1)
        self.assertEqual(len(res["warnings"]), 0)
        
        # Test missing citation warnings
        res_no_cit = self.citation_val.validate(answer, [])
        self.assertTrue(len(res_no_cit["warnings"]) > 0)

    def test_hallucination_validator(self):
        # Good case: value is in grounded context
        grounded_context = {"trends": {"tag_1": {"avg": 18.2}}, "alarms": []}
        res = self.hallucination_val.validate("The average vibration reading is 18.2 mm/s.", grounded_context)
        self.assertTrue(res["valid"])
        
        # Hallucination case: unknown alarm code
        res_fail = self.hallucination_val.validate("Incident triggered code ALM-999 on the asset.", grounded_context)
        self.assertFalse(res_fail["valid"])
        self.assertIn("Hallucination detected", res_fail["error"])

    def test_security_validator_role_masking(self):
        response_package = {
            "answer": "The repair costs total $5000 USD or 5000 usd.",
            "recommendations": [
                {"recommendation_id": "REC-001", "statement": "Review maintenance budget and cost allocations."},
                {"recommendation_id": "REC-002", "statement": "Check bearing lubrication levels."}
            ],
            "visualizations": {
                "layout_type": "single",
                "panels": [
                    {"id": "panel_1", "widget_type": "trend_chart"},
                    {"id": "panel_2", "widget_type": "setpoint_slider"}
                ]
            }
        }
        
        # Operator role: masks cost and filters cost recommendations, blocks control widget
        res = self.security_val.validate(response_package, role="Operator")
        pkg = res["response_package"]
        self.assertNotIn("$5000", pkg["answer"])
        self.assertNotIn("5000 usd", pkg["answer"])
        self.assertIn("[REDACTED COST]", pkg["answer"])
        self.assertEqual(len(pkg["recommendations"]), 1)
        self.assertEqual(pkg["recommendations"][0]["recommendation_id"], "REC-002")
        self.assertEqual(len(pkg["visualizations"]["panels"]), 1)
        self.assertEqual(pkg["visualizations"]["panels"][0]["id"], "panel_1")
        
        # Manager role: allows everything
        res_mgr = self.security_val.validate(response_package, role="Manager")
        pkg_mgr = res_mgr["response_package"]
        self.assertEqual(len(pkg_mgr["visualizations"]["panels"]), 2)

    def test_visualization_validator(self):
        visuals = {
            "layout_type": "invalid_layout_type",
            "panels": [
                {"id": "panel_1", "widget_type": "trend_chart"},
                {"id": "panel_2", "widget_type": "invalid_widget_type"}
            ]
        }
        res = self.visualization_val.validate(visuals)
        self.assertTrue(res["valid"])
        self.assertEqual(res["visualizations"]["layout_type"], "single")
        self.assertEqual(len(res["visualizations"]["panels"]), 1)
        self.assertEqual(res["visualizations"]["panels"][0]["id"], "panel_1")

    def test_confidence_validator(self):
        response_package = {
            "answer": "Perform normal maintenance.",
            "recommendations": [{"recommendation_id": "REC-1", "statement": "Replace bearing immediately."}],
            "follow_up_questions": []
        }
        
        # Low confidence -> strips recommendations
        res = self.confidence_val.validate(response_package, confidence=0.45)
        pkg = res["response_package"]
        self.assertEqual(len(pkg["recommendations"]), 0)
        self.assertTrue(len(pkg["follow_up_questions"]) > 0)

    def test_size_validator(self):
        long_answer = "This is sentence one. " * 300
        res = self.size_val.validate(long_answer, max_chars=100)
        self.assertTrue(res["valid"])
        self.assertTrue(len(res["answer"]) <= 150)
        self.assertTrue(res["answer"].endswith(" [Truncated due to size constraints]"))

    def test_delivery_orchestrator_hallucination_fallback(self):
        # Validate that when a validator fails (e.g. hallucination),
        # the orchestrator catches it and returns a clean fallback status instead of throwing
        state = {
            "response_package": {
                "answer": "Alarm code ALM-999 triggered.",
                "citations": [],
                "confidence": 1.0,
                "recommendations": [],
                "visualizations": {"layout_type": "single", "panels": []}
            },
            "grounded_context": {
                "alarms": []
            }
        }
        correlation_context = {"role": "Operator"}
        res = self.orchestrator.validate_and_enrich(state, correlation_context)
        self.assertEqual(res["status"], "partial_success")
        self.assertEqual(res["response_package"]["confidence"], 0.0)
        self.assertTrue(any("Hallucination detected" in w for w in res["warnings"]))

    def test_security_validator_string_recommendations(self):
        # Verify that string recommendations are fortified and do not crash the security validator
        response_package = {
            "answer": "Normal status.",
            "recommendations": [
                "Verify device connection",
                "Check data availability in historian"
            ],
            "visualizations": {"layout_type": "single", "panels": []}
        }
        res = self.security_val.validate(response_package, role="Operator")
        pkg = res["response_package"]
        self.assertEqual(len(pkg["recommendations"]), 2)
        self.assertEqual(pkg["recommendations"][0]["recommendation_id"], "REC-UNK")
        self.assertEqual(pkg["recommendations"][0]["statement"], "Verify device connection")

    def test_degraded_fallback_recommendations(self):
        # Verify get_degraded_fallback recommendations format
        from assistant_api.reasoning.phase8.readiness import get_degraded_fallback
        fallback = get_degraded_fallback("Testing error", "What is the status?")
        self.assertEqual(len(fallback.recommendations), 2)
        self.assertIsInstance(fallback.recommendations[0], dict)
        self.assertEqual(fallback.recommendations[0]["recommendation_id"], "REC-FB-001")


if __name__ == "__main__":
    unittest.main()
