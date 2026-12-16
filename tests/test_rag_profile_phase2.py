import io
import json
import os
import tempfile
import unittest
from unittest import mock

from hmis_jrxml_studio.authoring import draft_sql_for_plan
from hmis_jrxml_studio.rag.profile import resolve_table_profiles, semantic_join_hints
from hmis_jrxml_studio.rag.semantic import enrich_catalog_records


class SemanticProfilePhase2Tests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"TABLE_NAME": "VISITS", "COLUMN_NAME": "DPCD", "TYPE": "VARCHAR2"},
            {"TABLE_NAME": "VISITS", "COLUMN_NAME": "DRCD", "TYPE": "VARCHAR2"},
            {"TABLE_NAME": "VISITS", "COLUMN_NAME": "NET_AMT", "TYPE": "NUMBER"},
            {"TABLE_NAME": "DEPARTMENTS", "COLUMN_NAME": "DPCD", "TYPE": "VARCHAR2"},
            {"TABLE_NAME": "DEPARTMENTS", "COLUMN_NAME": "DPNM", "TYPE": "VARCHAR2"},
            {"TABLE_NAME": "DOCTORS", "COLUMN_NAME": "DRCD", "TYPE": "VARCHAR2"},
            {"TABLE_NAME": "DOCTORS", "COLUMN_NAME": "DRNM", "TYPE": "VARCHAR2"},
        ]
        semantic_rows = [
            {"table": "VISITS", "column": "DPCD", "type": "VARCHAR2", "column_comment_en": "Department code"},
            {"table": "VISITS", "column": "DRCD", "type": "VARCHAR2", "column_comment_en": "Doctor code"},
            {"table": "VISITS", "column": "NET_AMT", "type": "NUMBER", "column_comment_en": "Net amount"},
            {"table": "DEPARTMENTS", "column": "DPCD", "type": "VARCHAR2", "column_comment_en": "Department code"},
            {"table": "DEPARTMENTS", "column": "DPNM", "type": "VARCHAR2", "column_comment_en": "Department name"},
            {"table": "DOCTORS", "column": "DRCD", "type": "VARCHAR2", "column_comment_en": "Doctor code"},
            {"table": "DOCTORS", "column": "DRNM", "type": "VARCHAR2", "column_comment_en": "Doctor name"},
        ]
        self.records = enrich_catalog_records(semantic_rows)

    def test_profiles_group_modules_entities_and_roles(self):
        profiles = resolve_table_profiles(self.records)
        self.assertIn("VISITS", profiles)
        self.assertIn("department_code", profiles["VISITS"]["roles"])
        self.assertIn("doctor_code", profiles["VISITS"]["roles"])
        self.assertEqual(profiles["VISITS"]["modules"], ["outpatient"])
        self.assertEqual(profiles["VISITS"]["entities"], ["department", "doctor"])

    def test_only_matching_allowlisted_identifier_roles_emit_hints(self):
        hints = semantic_join_hints(self.records)
        self.assertIn(("DEPARTMENTS", "DPCD", "VISITS", "DPCD", "semantic profile key: department_code"), hints)
        self.assertIn(("DOCTORS", "DRCD", "VISITS", "DRCD", "semantic profile key: doctor_code"), hints)
        self.assertFalse(any("NET_AMT" in hint for hint in hints))

    def test_plan_sql_uses_semantic_profile_join_when_no_fk_metadata_exists(self):
        plan = {
            "groups": [
                {"table": "DEPARTMENTS", "column": "DPNM", "field": "DPNM"},
            ],
            "measures": [
                {"table": "VISITS", "column": "NET_AMT", "aggregation": "sum", "field": "TOTAL_NET_AMT", "alias": "TOTAL_NET_AMT"},
            ],
            "filters": [], "sort": [], "limit": None,
        }
        result = draft_sql_for_plan(plan, self.rows, semantic_records=self.records)
        self.assertIn("JOIN DEPARTMENTS", result["sql"])
        self.assertIn("T1.DPCD = T2.DPCD", result["sql"])
        self.assertTrue(any("semantic profile key" in note for note in result["joinNotes"]))

    def test_no_semantic_hint_falls_back_to_unjoinable_warning(self):
        plan = {
            "groups": [{"table": "DEPARTMENTS", "column": "DPNM", "field": "DPNM"}],
            "measures": [{"table": "VISITS", "column": "NET_AMT", "aggregation": "sum", "field": "TOTAL_NET_AMT", "alias": "TOTAL_NET_AMT"}],
            "filters": [], "sort": [], "limit": None,
        }
        result = draft_sql_for_plan(plan, self.rows, semantic_records=[])
        self.assertIn("JOIN DEPARTMENTS", result["sql"])
        self.assertIn("shared identifier", " ".join(result["joinNotes"]))
        self.assertNotIn("semantic profile key", " ".join(result["joinNotes"]))

    def test_rag_plan_api_exposes_profile_confidence_and_join_evidence(self):
        import hmis_jrxml_studio_5 as app

        result = app.rag_plan_report("total income by department", {}, self.rows, [])
        self.assertIn("profiles", result)
        self.assertGreater(result["profiles"]["DEPARTMENTS"]["profileConfidence"], 0)
        self.assertTrue(any(item["reason"].startswith("semantic profile key") for item in result["semanticJoinHints"]))
        self.assertTrue(any("semantic profile key" in note for note in result["joinEvidence"]))

    def test_authenticated_rag_plan_handler_returns_profile_evidence(self):
        import hmis_jrxml_studio_5 as app

        class Harness(app.StudioRequestHandler):
            def __init__(self, server, payload):
                self.server = server
                self.path = "/api/rag-plan"
                self.command = "POST"
                self.status = None
                self.headers_out = {}
                self.wfile = io.BytesIO()
                body = json.dumps(payload).encode("utf-8")
                self.rfile = io.BytesIO(body)
                self.headers = {
                    "Content-Type": "application/json",
                    "Content-Length": str(len(body)),
                    "Host": "127.0.0.1:8765",
                    "Authorization": "Bearer secret-token",
                }

            def send_response(self, status):
                self.status = status

            def send_header(self, key, value):
                self.headers_out[key] = value

            def end_headers(self):
                pass

        class Glossary:
            def get(self):
                return {"terms": []}

        class Server:
            server_address = ("127.0.0.1", 8765)
            server_port = 8765
            access_token = "secret-token"
            read_only = False
            rate_limiter = None
            glossary_store = Glossary()
            llm_settings = {}

        handler = Harness(Server(), {"request": "total income by department", "config": {}, "schemaRows": self.rows})
        handler.do_POST()
        self.assertEqual(handler.status, 200)
        response = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertIn("profiles", response)
        self.assertIn("joinEvidence", response)
        self.assertTrue(any("semantic profile key" in note for note in response["joinEvidence"]))

    def test_profile_conflicts_are_advisory_and_explicit(self):
        records = enrich_catalog_records([
            {"table": "MIXED", "column": "VISIT_DT", "type": "DATE", "column_comment_en": "Visit date"},
            {"table": "MIXED", "column": "DRUG_ID", "type": "VARCHAR2", "column_comment_en": "Drug identifier"},
        ])
        profiles = resolve_table_profiles(records)
        self.assertTrue(profiles["MIXED"]["hasConflict"])
        self.assertTrue(any("multiple semantic modules" in item for item in profiles["MIXED"]["conflicts"]))
        self.assertLess(profiles["MIXED"]["profileConfidence"], 1.0)

    def test_authenticated_rag_generate_returns_profile_evidence(self):
        import hmis_jrxml_studio_5 as app

        class Harness(app.StudioRequestHandler):
            def __init__(self, server, payload):
                self.server = server
                self.path = "/api/rag-generate"
                self.command = "POST"
                self.status = None
                self.headers_out = {}
                self.wfile = io.BytesIO()
                body = json.dumps(payload).encode("utf-8")
                self.rfile = io.BytesIO(body)
                self.headers = {"Content-Type": "application/json", "Content-Length": str(len(body)), "Host": "127.0.0.1:8765", "Authorization": "Bearer secret-token"}

            def send_response(self, status):
                self.status = status

            def send_header(self, key, value):
                self.headers_out[key] = value

            def end_headers(self):
                pass

        class Glossary:
            def get(self):
                return {"terms": []}

        class Server:
            server_address = ("127.0.0.1", 8765)
            server_port = 8765
            access_token = "secret-token"
            read_only = False
            rate_limiter = None
            glossary_store = Glossary()
            llm_settings = {}

        handler = Harness(Server(), {"request": "total income by department", "config": {}, "schemaRows": self.rows})
        handler.do_POST()
        self.assertEqual(handler.status, 200)
        response = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertTrue(response.get("jrxml"))
        self.assertIn("profiles", response)
        self.assertIn("profileConflicts", response)

    def test_authenticated_catalog_route_and_unauthenticated_rejection(self):
        import hmis_jrxml_studio_5 as app

        class Harness(app.StudioRequestHandler):
            def __init__(self, authorized):
                self.server = type("Server", (), {"server_address": ("127.0.0.1", 8765), "server_port": 8765, "access_token": "secret-token"})()
                self.path = "/api/catalog"
                self.command = "GET"
                self.status = None
                self.headers_out = {}
                self.wfile = io.BytesIO()
                self.headers = {"Host": "127.0.0.1:8765"}
                if authorized:
                    self.headers["Authorization"] = "Bearer secret-token"

            def send_response(self, status):
                self.status = status

            def send_header(self, key, value):
                self.headers_out[key] = value

            def end_headers(self):
                pass

        unauthorized = Harness(False)
        unauthorized.do_GET()
        self.assertEqual(unauthorized.status, 401)
        authorized = Harness(True)
        with mock.patch.object(app, "load_builtin_catalog", return_value={"tableCount": 1}), mock.patch.object(app, "builtin_catalog_rows", return_value=[]):
            authorized.do_GET()
        self.assertEqual(authorized.status, 200)

    def test_authenticated_sql_draft_post_returns_catalog_grounded_sql(self):
        import hmis_jrxml_studio_5 as app

        class Glossary:
            def get(self):
                return {"terms": []}

        class Server:
            server_address = ("127.0.0.1", 8765)
            server_port = 8765
            access_token = "secret-token"
            read_only = False
            rate_limiter = None
            glossary_store = Glossary()

        rows = self.rows

        class Harness(app.StudioRequestHandler):
            def __init__(self):
                self.server = Server()
                self.path = "/api/sql-draft"
                self.command = "POST"
                self.status = None
                self.headers_out = {}
                self.wfile = io.BytesIO()
                body = json.dumps({"request": "VISITS NET_AMT", "schemaRows": rows}).encode("utf-8")
                self.rfile = io.BytesIO(body)
                self.headers = {"Content-Type": "application/json", "Content-Length": str(len(body)), "Host": "127.0.0.1:8765", "Authorization": "Bearer secret-token"}

            def send_response(self, status):
                self.status = status

            def send_header(self, key, value):
                self.headers_out[key] = value

            def end_headers(self):
                pass

        handler = Harness()
        handler.do_POST()
        self.assertEqual(handler.status, 200)
        response = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertTrue(response.get("sql"))
        self.assertIn("VISITS", response["sql"])

    def test_authenticated_runtime_get_returns_runtime_security_metadata(self):
        import hmis_jrxml_studio_5 as app

        class Queue:
            def counts(self):
                return {"queued": 0, "running": 0, "completed": 0, "failed": 0}

        class Projects:
            def recover_autosave(self):
                return None

        class Server:
            server_address = ("127.0.0.1", 8765)
            server_port = 8765
            access_token = "secret-token"
            read_only = False
            rate_limiter = None
            report_queue = Queue()
            project_store = Projects()
            history_limit = 100
            jasper_home_override = ""
            https_enabled = False
            allow_db_over_lan = False

        class Harness(app.StudioRequestHandler):
            def __init__(self):
                self.server = Server()
                self.path = "/api/runtime"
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
        with mock.patch.object(app, "detect_jasper_runtime", return_value={"available": False, "warning": "not installed"}):
            handler.do_GET()
        self.assertEqual(handler.status, 200)
        response = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertFalse(response["available"])
        self.assertTrue(response["authRequired"])
        self.assertTrue(response["dbAllowed"])

    def test_authenticated_rag_memory_get_returns_value_free_mappings(self):
        import hmis_jrxml_studio_5 as app

        class Server:
            server_address = ("127.0.0.1", 8765)
            server_port = 8765
            access_token = "secret-token"
            read_only = False
            rate_limiter = None

        class Harness(app.StudioRequestHandler):
            def __init__(self, work_dir):
                self.server = Server()
                self.server.work_dir = work_dir
                self.path = "/api/rag-memory"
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

        with tempfile.TemporaryDirectory() as work_dir:
            handler = Harness(work_dir)
            handler.do_GET()
        self.assertEqual(handler.status, 200)
        response = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertEqual(response, {"mappings": []})

    def test_authenticated_rag_memory_delete_and_read_only_rejection(self):
        import hmis_jrxml_studio_5 as app

        class Server:
            server_address = ("127.0.0.1", 8765)
            server_port = 8765
            access_token = "secret-token"
            rate_limiter = None

        class Harness(app.StudioRequestHandler):
            def __init__(self, work_dir, read_only):
                self.server = Server()
                self.server.work_dir = work_dir
                self.server.read_only = read_only
                self.path = "/api/rag-memory/delete"
                self.command = "POST"
                self.status = None
                self.headers_out = {}
                self.wfile = io.BytesIO()
                body = json.dumps({"indexes": [0]}).encode("utf-8")
                self.rfile = io.BytesIO(body)
                self.headers = {"Content-Type": "application/json", "Content-Length": str(len(body)), "Host": "127.0.0.1:8765", "Authorization": "Bearer secret-token"}

            def send_response(self, status):
                self.status = status

            def send_header(self, key, value):
                self.headers_out[key] = value

            def end_headers(self):
                pass

        with tempfile.TemporaryDirectory() as work_dir:
            memory_path = os.path.join(work_dir, "rag_memory.json")
            with open(memory_path, "w", encoding="utf-8") as stream:
                json.dump({"schemaVersion": 1, "mappings": [{"terms": ["income"], "table": "VISITS", "column": "NET_AMT", "count": 1}]}, stream)
            authorized = Harness(work_dir, False)
            authorized.do_POST()
            self.assertEqual(authorized.status, 200)
            self.assertEqual(json.loads(authorized.wfile.getvalue().decode("utf-8"))["removed"], 1)
            self.assertEqual(app.load_memory(work_dir), [])

            with open(memory_path, "w", encoding="utf-8") as stream:
                json.dump({"schemaVersion": 1, "mappings": [{"terms": ["income"], "table": "VISITS", "column": "NET_AMT", "count": 1}]}, stream)
            read_only = Harness(work_dir, True)
            read_only.do_POST()
            self.assertEqual(read_only.status, 403)
            self.assertEqual(len(app.load_memory(work_dir)), 1)

    def test_authenticated_rag_eval_returns_offline_summary_and_bounds_cases(self):
        import hmis_jrxml_studio_5 as app

        class Glossary:
            def get(self):
                return {"terms": []}

        class Server:
            server_address = ("127.0.0.1", 8765)
            server_port = 8765
            access_token = "secret-token"
            read_only = False
            rate_limiter = None
            glossary_store = Glossary()

        class Harness(app.StudioRequestHandler):
            def __init__(self, payload):
                self.server = Server()
                self.path = "/api/rag-eval"
                self.command = "POST"
                self.status = None
                self.headers_out = {}
                self.wfile = io.BytesIO()
                body = json.dumps(payload).encode("utf-8")
                self.rfile = io.BytesIO(body)
                self.headers = {"Content-Type": "application/json", "Content-Length": str(len(body)), "Host": "127.0.0.1:8765", "Authorization": "Bearer secret-token"}

            def send_response(self, status):
                self.status = status

            def send_header(self, key, value):
                self.headers_out[key] = value

            def end_headers(self):
                pass

        payload = {"cases": [{"request": "total income by department", "expected_tables": ["VISITS"], "expected_columns": ["VISITS.NET_AMT"]}], "schemaRows": self.rows}
        handler = Harness(payload)
        handler.do_POST()
        self.assertEqual(handler.status, 200)
        response = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertEqual(response["mode"], "offline")
        self.assertEqual(response["evaluation"]["offline"]["cases"], 1)
        self.assertIn("precision", response["evaluation"]["offline"])

        too_many = Harness({"cases": [{}] * 101, "schemaRows": self.rows})
        too_many.do_POST()
        self.assertEqual(too_many.status, 400)

    def test_rag_ui_presents_profile_conflicts_and_join_evidence(self):
        import hmis_jrxml_studio_5 as app

        html = app.WEB_UI_HTML
        self.assertIn('id="ragProfileDiagnostics"', html)
        self.assertIn("profileConflicts", html)
        self.assertIn("Profile confidence", html)
        self.assertIn("Join evidence", html)


if __name__ == "__main__":
    unittest.main()
