import io
import json
import unittest

from hmis_jrxml_studio.rag.eval import evaluate_cases, score_plan


class RagPhase3EvaluationTests(unittest.TestCase):
    def test_score_plan_reports_table_and_column_metrics(self):
        plan = {
            "columns": [{"table": "VISITS", "column": "NET_AMT"}],
            "groups": [{"table": "DEPARTMENTS", "column": "DPNM"}],
        }
        result = score_plan(plan, ["VISITS", "DEPARTMENTS"], ["VISITS.NET_AMT", "DEPARTMENTS.DPNM"])
        self.assertEqual(result["precision"], 1.0)
        self.assertEqual(result["recall"], 1.0)
        self.assertEqual(result["tableAccuracy"], 1.0)

    def test_evaluate_cases_skips_blank_requests_and_returns_empty_summary(self):
        result = evaluate_cases([{"request": ""}, {"expected_tables": ["VISITS"]}], lambda request: {})
        self.assertEqual(result["offline"]["cases"], 0)
        self.assertEqual(result["offline"]["results"], [])

    def test_evaluate_cases_keeps_offline_and_model_summaries_separate(self):
        cases = [{"request": "income", "expected_tables": [], "expected_columns": []}]
        result = evaluate_cases(cases, lambda request: {}, lambda request: {"tables": []})
        self.assertEqual(set(result), {"offline", "model"})
        self.assertEqual(result["offline"]["cases"], 1)
        self.assertEqual(result["model"]["cases"], 1)

    def test_evaluate_cases_adds_pass_fail_and_language_breakdown(self):
        cases = [
            {"request": "income", "expected_tables": [], "expected_columns": []},
            {"request": "دخل", "expected_tables": [], "expected_columns": []},
        ]
        result = evaluate_cases(cases, lambda request: {})["offline"]
        self.assertEqual(result["passed"], 2)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(result["errors"], 0)
        self.assertEqual(result["languageBreakdown"]["en"]["cases"], 1)
        self.assertEqual(result["languageBreakdown"]["ar"]["passed"], 1)
        self.assertTrue(all(item["passed"] for item in result["results"]))

    def test_embedded_ui_exposes_offline_evaluation_review(self):
        import hmis_jrxml_studio_5 as app

        html = app.WEB_UI_HTML
        self.assertIn('id="ragEvalCases"', html)
        self.assertIn('id="ragEvalResult"', html)
        self.assertIn('"/api/rag-eval"', html)
        self.assertIn("Cases needing review", html)
        self.assertIn("loadRagEvalCorpus", html)
        self.assertIn("exportRagEval", html)
        self.assertIn("Language pass counts", html)

    def test_authenticated_corpus_route_returns_committed_bilingual_cases(self):
        import hmis_jrxml_studio_5 as app

        class Server:
            server_address = ("127.0.0.1", 8765)
            server_port = 8765
            access_token = "secret-token"
            rate_limiter = None

        class Harness(app.StudioRequestHandler):
            def __init__(self):
                self.server = Server()
                self.path = "/api/rag-eval/corpus"
                self.command = "GET"
                self.status = None
                self.headers_out = {}
                self.wfile = io.BytesIO()
                self.headers = {"Host": "127.0.0.1:8765", "Authorization": "Bearer secret-token"}

            def send_response(self, status):
                self.status = status

            def send_header(self, key, value):
                self.headers_out[key] = value

            def end_headers(self):
                pass

        handler = Harness()
        handler.do_GET()
        self.assertEqual(handler.status, 200)
        response = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertEqual(response["source"], "examples/rag_eval_15.json")
        self.assertEqual(len(response["cases"]), 15)
        self.assertTrue(any(any(ord(ch) > 127 for ch in case["request"]) for case in response["cases"]))


if __name__ == "__main__":
    unittest.main()
