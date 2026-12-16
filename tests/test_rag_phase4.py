import io
import json
import tempfile
import unittest

from hmis_jrxml_studio.rag.eval_history import analytics, compare_runs, load_history, save_run


class RagPhase5HistoryTests(unittest.TestCase):
    def test_history_persists_only_aggregate_summary_and_compares_runs(self):
        evaluation = {"offline": {"cases": 2, "passed": 1, "failed": 1, "errors": 0, "precision": 0.5, "recall": 0.75, "tableAccuracy": 0.5, "languageBreakdown": {"en": {"cases": 1, "passed": 0, "precision": 0.0, "recall": 0.0}}, "results": [{"request": "private text"}]}}
        with tempfile.TemporaryDirectory() as work_dir:
            left = save_run(work_dir, "Baseline", evaluation)
            improved = save_run(work_dir, "Improved", {"offline": {"cases": 2, "passed": 2, "failed": 0, "errors": 0, "precision": 1.0, "recall": 1.0, "tableAccuracy": 1.0, "languageBreakdown": {"en": {"cases": 1, "passed": 1, "precision": 1.0, "recall": 1.0}}}})
            runs = load_history(work_dir)
            self.assertEqual(len(runs), 2)
            self.assertNotIn("results", runs[0]["summary"])
            comparison = compare_runs(work_dir, left["id"], improved["id"])
            self.assertEqual(comparison["delta"]["precision"], 0.5)
            self.assertEqual(comparison["delta"]["passed"], 1.0)
            self.assertEqual(comparison["languageDelta"]["en"]["passed"], 1)

    def test_history_analytics_returns_latest_best_and_bounded_trend(self):
        with tempfile.TemporaryDirectory() as work_dir:
            save_run(work_dir, "First", {"offline": {"cases": 1, "passed": 0, "precision": 0.2, "recall": 0.3}})
            save_run(work_dir, "Best", {"offline": {"cases": 1, "passed": 1, "precision": 1.0, "recall": 1.0}})
            report = analytics(work_dir)
            self.assertEqual(report["runs"], 2)
            self.assertEqual(report["latest"]["name"], "Best")
            self.assertEqual(report["best"]["name"], "Best")
            self.assertEqual(len(report["trend"]), 2)

    def test_history_is_bounded_to_twenty_runs(self):
        with tempfile.TemporaryDirectory() as work_dir:
            for index in range(25):
                save_run(work_dir, f"Run {index}", {"offline": {"cases": 1, "passed": 1}})
            runs = load_history(work_dir)
            self.assertEqual(len(runs), 20)
            self.assertEqual(runs[0]["name"], "Run 5")

    def test_embedded_ui_exposes_trend_and_language_comparison_analytics(self):
        import hmis_jrxml_studio_5 as app

        self.assertIn("loadRagEvalAnalytics", app.WEB_UI_HTML)
        self.assertIn("Language deltas", app.WEB_UI_HTML)
        self.assertIn('id="ragEvalAnalytics"', app.WEB_UI_HTML)

    def test_authenticated_history_routes_save_and_list_aggregate_data(self):
        import hmis_jrxml_studio_5 as app

        class Server:
            server_address = ("127.0.0.1", 8765)
            server_port = 8765
            access_token = "secret-token"
            read_only = False
            rate_limiter = None

        class Harness(app.StudioRequestHandler):
            def __init__(self, work_dir, method, payload=None):
                self.server = Server()
                self.server.work_dir = work_dir
                self.path = "/api/rag-eval/history"
                self.command = method
                self.status = None
                self.headers_out = {}
                self.wfile = io.BytesIO()
                self.headers = {"Host": "127.0.0.1:8765", "Authorization": "Bearer secret-token"}
                if method == "POST":
                    body = json.dumps(payload or {}).encode("utf-8")
                    self.rfile = io.BytesIO(body)
                    self.headers.update({"Content-Type": "application/json", "Content-Length": str(len(body))})

            def send_response(self, status):
                self.status = status

            def send_header(self, key, value):
                self.headers_out[key] = value

            def end_headers(self):
                pass

        with tempfile.TemporaryDirectory() as work_dir:
            payload = {"name": "API run", "evaluation": {"offline": {"cases": 1, "passed": 1, "results": [{"request": "hidden"}]}}}
            saved = Harness(work_dir, "POST", payload)
            saved.do_POST()
            self.assertEqual(saved.status, 200)
            listed = Harness(work_dir, "GET")
            listed.do_GET()
            self.assertEqual(listed.status, 200)
            response = json.loads(listed.wfile.getvalue().decode("utf-8"))
            self.assertEqual(response["runs"][0]["name"], "API run")
            self.assertNotIn("results", response["runs"][0]["summary"])


if __name__ == "__main__":
    unittest.main()
