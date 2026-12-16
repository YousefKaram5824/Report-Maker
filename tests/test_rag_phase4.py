import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

from hmis_jrxml_studio.rag.eval_history import analytics, compare_runs, load_history, save_run
from hmis_jrxml_studio.rag.eval_quality import aggregate_summary, compare_quality_artifacts, evaluate_quality_gates, parse_threshold_specs, provenance, verify_quality_artifact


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

    def test_phase7_analytics_selects_allowlisted_metric_and_returns_series(self):
        with tempfile.TemporaryDirectory() as work_dir:
            save_run(work_dir, "First", {"offline": {"cases": 3, "passed": 2, "precision": 0.5, "recall": 0.7}})
            report = analytics(work_dir, "passed")
            self.assertEqual(report["selectedMetric"], "passed")
            self.assertEqual(report["series"][0]["value"], 2)
            with self.assertRaises(ValueError):
                analytics(work_dir, "request")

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
        self.assertIn('id="ragEvalMetric"', app.WEB_UI_HTML)
        self.assertIn("<polyline", app.WEB_UI_HTML)

    def test_phase8_quality_gates_are_bounded_aggregate_only_and_detect_regression(self):
        with tempfile.TemporaryDirectory() as work_dir:
            baseline = save_run(work_dir, "Baseline", {"offline": {"cases": 2, "passed": 2, "precision": 0.9, "recall": 0.9}})
            current = save_run(work_dir, "Current", {"offline": {"cases": 2, "passed": 1, "precision": 0.75, "recall": 0.8, "results": [{"request": "private"}]}})
            result = evaluate_quality_gates(work_dir, current["id"], thresholds={"precision": 0.7, "recall": 0.8}, baseline_id=baseline["id"])
            self.assertFalse(result["passed"])
            self.assertTrue(result["gates"][0]["regression"])
            self.assertNotIn("results", result)
            with self.assertRaises(ValueError):
                evaluate_quality_gates(work_dir, current["id"], thresholds={"precision": 2})
            with self.assertRaises(ValueError):
                evaluate_quality_gates(work_dir, current["id"], thresholds={"request": 1})

    def test_phase8_ui_exposes_quality_gate_controls_and_export(self):
        import hmis_jrxml_studio_5 as app

        self.assertIn("/api/rag-eval/quality-gates", app.WEB_UI_HTML)
        self.assertIn('id="ragEvalBaseline"', app.WEB_UI_HTML)
        self.assertIn("exportRagQualityGates", app.WEB_UI_HTML)

    def test_phase9_threshold_parser_and_aggregate_projection_are_deterministic(self):
        self.assertEqual(parse_threshold_specs(["recall=0.8", "precision=0.9"]), {"precision": 0.9, "recall": 0.8})
        with self.assertRaises(ValueError):
            parse_threshold_specs(["precision=2"])
        projected = aggregate_summary({"precision": 1, "results": [{"request": "private"}], "languageBreakdown": {"en": {"cases": 1}}})
        self.assertNotIn("results", projected)
        self.assertEqual(projected["precision"], 1)

    def test_phase9_cli_emits_quality_json_and_gate_exit_status(self):
        with tempfile.TemporaryDirectory() as work_dir:
            corpus = os.path.join(work_dir, "cases.json")
            output = os.path.join(work_dir, "quality.json")
            with open(corpus, "w", encoding="utf-8") as handle:
                json.dump([], handle)
            command = [sys.executable, os.path.join(os.path.dirname(__file__), "..", "hmis_jrxml_studio_5.py"), "--rag-eval", corpus, "--rag-quality-threshold", "precision=0", "--rag-quality-json-out", output]
            completed = subprocess.run(command, cwd=os.path.join(os.path.dirname(__file__), ".."), text=True, capture_output=True)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            artifact = json.loads(completed.stdout)
            self.assertIn("quality", artifact)
            self.assertNotIn("results", json.dumps(artifact))
            with open(output, encoding="utf-8") as artifact_file:
                self.assertEqual(json.load(artifact_file), artifact)
            failing = subprocess.run(command[:4] + ["--rag-quality-threshold", "precision=1"], cwd=os.path.join(os.path.dirname(__file__), ".."), text=True, capture_output=True)
            self.assertEqual(failing.returncode, 3)

    def test_phase10_provenance_is_stable_basename_only_and_digest_sensitive(self):
        with tempfile.TemporaryDirectory() as work_dir:
            corpus = os.path.join(work_dir, "nested", "cases.json")
            os.makedirs(os.path.dirname(corpus))
            with open(corpus, "w", encoding="utf-8") as handle:
                handle.write('[{"request":"private"}]')
            first = provenance(corpus, 1, {"recall": 0.8, "precision": 0.9})
            second = provenance(corpus, 1, {"precision": 0.9, "recall": 0.8})
            self.assertEqual(first, second)
            self.assertEqual(first["corpusFile"], "cases.json")
            self.assertNotIn(work_dir, json.dumps(first))
            with open(corpus, "a", encoding="utf-8") as handle:
                handle.write(" ")
            self.assertNotEqual(first["corpusSha256"], provenance(corpus, 1, {"precision": 0.9, "recall": 0.8})["corpusSha256"])

    def test_phase11_verifier_accepts_matching_artifact_and_detects_drift(self):
        with tempfile.TemporaryDirectory() as work_dir:
            corpus = os.path.join(work_dir, "cases.json")
            artifact_path = os.path.join(work_dir, "quality.json")
            with open(corpus, "w", encoding="utf-8") as handle:
                json.dump([{"request": "private"}], handle)
            policy = {"precision": 0.8}
            artifact = {"provenance": provenance(corpus, 1, policy), "quality": {"passed": True}}
            with open(artifact_path, "w", encoding="utf-8") as handle:
                json.dump(artifact, handle)
            verified = verify_quality_artifact(artifact_path, corpus, policy)
            self.assertTrue(verified["valid"])
            with open(corpus, "a", encoding="utf-8") as handle:
                handle.write(" ")
            drifted = verify_quality_artifact(artifact_path, corpus, policy)
            self.assertFalse(drifted["valid"])
            self.assertFalse(next(check for check in drifted["checks"] if check["name"] == "corpusSha256")["passed"])

    def test_phase12_comparison_reports_deltas_and_policy_compatibility(self):
        with tempfile.TemporaryDirectory() as work_dir:
            left_path = os.path.join(work_dir, "left.json")
            right_path = os.path.join(work_dir, "right.json")
            base = {"contractVersion": 1, "corpusFile": "cases.json", "corpusSha256": "same", "thresholds": {"precision": 0.8}}
            left = {"provenance": dict(base), "evaluation": {"offline": {"precision": 0.8, "recall": 0.9, "tableAccuracy": 0.8, "passed": 8, "failed": 2, "errors": 0, "results": [{"request": "private"}]}}}
            right = {"provenance": dict(base), "evaluation": {"offline": {"precision": 0.9, "recall": 0.95, "tableAccuracy": 0.8, "passed": 9, "failed": 1, "errors": 0}}}
            for path, value in ((left_path, left), (right_path, right)):
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(value, handle)
            comparison = compare_quality_artifacts(left_path, right_path)
            self.assertTrue(comparison["compatible"])
            self.assertFalse(comparison["regressed"])
            self.assertEqual(comparison["deltas"]["precision"], 0.1)
            self.assertNotIn("private", json.dumps(comparison))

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
