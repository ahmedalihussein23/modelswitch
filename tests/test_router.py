import unittest

from modelswitch.router import CatalogError, load_catalog, route


MODELS = [
    {"id": "local", "capabilities": ["chat", "code"], "context_tokens": 10000, "input_usd_per_million": 0, "output_usd_per_million": 0, "latency_ms": 900, "quality_score": 70, "local": True, "status": "available"},
    {"id": "cloud", "capabilities": ["chat", "code"], "context_tokens": 20000, "input_usd_per_million": 1, "output_usd_per_million": 2, "latency_ms": 300, "quality_score": 90, "local": False, "status": "available"},
    {"id": "vision", "capabilities": ["chat", "vision"], "context_tokens": 20000, "input_usd_per_million": 1, "output_usd_per_million": 2, "latency_ms": 300, "quality_score": 90, "local": False, "status": "available"},
]


class ModelSwitchTests(unittest.TestCase):
    def test_hard_constraints_filter_and_fallbacks_are_explained(self):
        result = route(MODELS, {"capabilities": ["chat", "code"], "expected_input_tokens": 1000, "expected_output_tokens": 1000, "max_estimated_cost_usd": 0.001, "weights": {"cost": 1}})
        self.assertEqual(result["status"], "routed")
        self.assertEqual(result["selected"]["id"], "local")
        self.assertEqual(result["rejected"][0]["id"], "cloud")
        self.assertIn("missing_capability", result["rejected"][1]["reasons"])

    def test_local_preference_is_a_penalty_not_a_false_quality_claim(self):
        equal_quality = [dict(MODELS[0], quality_score=90), dict(MODELS[1], quality_score=90)]
        result = route(equal_quality, {"capabilities": ["chat"], "prefer_local": True, "weights": {"quality": 1}})
        self.assertEqual(result["selected"]["id"], "local")
        self.assertIn("caller-supplied", result["score_note"])

    def test_unknown_cost_is_ineligible_under_budget(self):
        unknown = [{"id": "unknown", "capabilities": ["chat"], "context_tokens": 1000}]
        result = route(unknown, {"capabilities": ["chat"], "max_estimated_cost_usd": 1})
        self.assertEqual(result["status"], "no_eligible_model")
        self.assertIn("cost_unknown_or_over_budget", result["rejected"][0]["reasons"])

    def test_invalid_weights_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "positive"):
            route(MODELS, {"weights": {"cost": 0, "latency": 0, "quality": 0}})

    def test_boolean_is_not_accepted_as_a_numeric_token_budget(self):
        with self.assertRaisesRegex(ValueError, "non-negative integer"):
            route(MODELS, {"expected_input_tokens": True})

    def test_invalid_local_preference_penalty_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "remote_preference_penalty"):
            route(MODELS, {"remote_preference_penalty": -1})

    def test_catalog_rejects_duplicate_ids(self):
        import tempfile, json
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"catalog.json"
            path.write_text(json.dumps({"models":[MODELS[0],MODELS[0]]}))
            with self.assertRaisesRegex(CatalogError, "duplicate"):
                load_catalog(path)


if __name__ == "__main__":
    unittest.main()
