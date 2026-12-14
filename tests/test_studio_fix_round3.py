import importlib.util
import io
import json
import unittest
from pathlib import Path
from unittest import mock

APP_PATH = Path(__file__).resolve().parents[1] / "hmis_jrxml_studio_5.py"
SPEC = importlib.util.spec_from_file_location("hmis_jrxml_studio_fix_round3", APP_PATH)
APP = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(APP)


class FixRound3Section1Tests(unittest.TestCase):
    EXPECTED_COLUMN_TYPES = {
        "VISIT_DT": "java.sql.Timestamp",
        "VISIT_DATE": "java.sql.Timestamp",
        "TOTAL_DT": "java.sql.Timestamp",
        "PAID_DATE": "java.sql.Timestamp",
        "CHARGE_DT": "java.sql.Timestamp",
        "NET_DATE": "java.sql.Timestamp",
        "DISC_DATE": "java.sql.Timestamp",
        "APPT_TIME": "java.sql.Timestamp",
        "REG_DT": "java.sql.Timestamp",
        "DOB": "java.sql.Timestamp",
        "ADMIT_DATE": "java.sql.Timestamp",
        "VISIT_NO": "java.lang.String",
        "INV_NO": "java.lang.String",
        "FILE_NO": "java.lang.String",
        "BED_NO": "java.lang.String",
        "ICN": "java.lang.String",
        "MRN": "java.lang.String",
        "DPCD": "java.lang.String",
        "DRCD": "java.lang.String",
        "CLINIC_CODE": "java.lang.String",
        "STORE_NAME": "java.lang.String",
        "TOKEN": "java.lang.String",
        "PROVIDER_NAME_L": "java.lang.String",
        "PAT_ID": "java.lang.Long",
        "DOCTOR_ID": "java.lang.Long",
        "PAT_AGE": "java.lang.Long",
        "TOTAL_VISITS": "java.lang.Long",
        "VISIT_COUNT": "java.lang.Long",
        "NUMBER_OF_BEDS": "java.lang.Long",
        "PAID_AMT": "java.math.BigDecimal",
        "NET_AMT": "java.math.BigDecimal",
        "TOTAL_AMT": "java.math.BigDecimal",
        "GROSS_AMT": "java.math.BigDecimal",
        "PAT_SHARE": "java.math.BigDecimal",
        "SHARE_PCT": "java.math.BigDecimal",
    }

    def test_required_column_type_table(self):
        for column, expected in self.EXPECTED_COLUMN_TYPES.items():
            with self.subTest(column=column):
                self.assertEqual(APP.guess_java_type(column), expected)

    def test_sql_parser_uses_the_same_column_inference(self):
        columns = list(self.EXPECTED_COLUMN_TYPES)
        parsed = APP.parse_oracle_sql("SELECT " + ", ".join(columns) + " FROM REPORTS")
        actual = {field["name"]: field["class"] for field in parsed["fields"]}
        self.assertEqual(actual, self.EXPECTED_COLUMN_TYPES)

    def test_parameter_and_declare_reference_inference_share_categories(self):
        parsed = APP.parse_oracle_sql(
            "SELECT VISIT_DT FROM REPORTS WHERE report_dt = $P{from_date}"
        )
        inferred = {
            parameter["name"]: parameter["class"] for parameter in parsed["parameters"]
        }
        self.assertEqual(inferred["from_date"], "java.util.Date")

        xml = (
            "<jasperReport><queryString><![CDATA[SELECT VISIT_DT FROM REPORTS]]>"
            "</queryString><detail><band><textField><textFieldExpression>"
            "<![CDATA[$F{VISIT_DT} + String.valueOf($P{from_date})]]>"
            "</textFieldExpression></textField></band></detail></jasperReport>"
        )
        result = APP.apply_fixes(xml, fix_ids=["declare_references"], verify=False)
        self.assertIn(
            '<field name="VISIT_DT" class="java.sql.Timestamp"/>', result["xml"]
        )
        self.assertIn(
            '<parameter name="from_date" class="java.util.Date"/>', result["xml"]
        )

    def test_catalog_class_requires_agreement_across_all_tables(self):
        agreeing_catalog = {
            "tables": {
                "A": {
                    "columns": [
                        {"name": "CUSTOM_FLAG", "javaClass": "java.lang.Boolean"}
                    ]
                },
                "B": {
                    "columns": [
                        {"name": "CUSTOM_FLAG", "javaClass": "java.lang.Boolean"}
                    ]
                },
            }
        }
        with mock.patch.object(
            APP, "load_builtin_catalog", return_value=agreeing_catalog
        ):
            self.assertEqual(APP.guess_java_type("CUSTOM_FLAG"), "java.lang.Boolean")

        conflicting_catalog = {
            "tables": {
                "A": {
                    "columns": [
                        {"name": "CUSTOM_FLAG", "javaClass": "java.lang.Boolean"}
                    ]
                },
                "B": {
                    "columns": [
                        {"name": "CUSTOM_FLAG", "javaClass": "java.lang.String"}
                    ]
                },
            }
        }
        with mock.patch.object(
            APP, "load_builtin_catalog", return_value=conflicting_catalog
        ):
            self.assertEqual(APP.guess_java_type("CUSTOM_FLAG"), "java.lang.String")

    def test_explicit_catalog_lookup_argument_remains_supported(self):
        self.assertEqual(
            APP.guess_java_type("CUSTOM_FLAG", {"CUSTOM_FLAG": "java.lang.Boolean"}),
            "java.lang.Boolean",
        )


class FixRound3Section2Tests(unittest.TestCase):
    def test_placeholders_are_replaced_only_in_code_and_trailing_semicolon_is_removed(
        self,
    ):
        query = "select a from t -- filter by $P{old}\nwhere h=$P{hscd} and n like '%? $P{literal}%';"
        prepared, ordered, error = APP._prepare_jdbc_query(
            query, {"old": "old", "hscd": "01"}
        )
        self.assertIsNone(error)
        self.assertEqual(
            prepared,
            "select a from t -- filter by $P{old}\nwhere h=? and n like '%? $P{literal}%'",
        )
        self.assertEqual([bind["value"] for bind in ordered], ["01"])
        self.assertEqual(
            prepared.count("?"), 2
        )  # one code bind, one literal question mark
        self.assertEqual(
            APP._prepare_jdbc_query("SELECT 'x;y' FROM t;", {})[0],
            "SELECT 'x;y' FROM t",
        )

    def test_direct_substitution_is_rejected_only_in_sql_code(self):
        query = "SELECT a FROM t -- $P!{unsafe}\nWHERE id=$P{id}"
        prepared, ordered, error = APP._prepare_jdbc_query(query, {"id": 7})
        self.assertIsNone(error)
        self.assertIn("-- $P!{unsafe}", prepared)
        self.assertEqual(len(ordered), 1)

        _, _, error = APP._prepare_jdbc_query("SELECT $P!{unsafe} FROM t", {})
        self.assertEqual(error["status"], 400)
        self.assertIn("Direct $P! parameter substitution", error["error"])

    def test_with_is_accepted_and_update_is_rejected(self):
        prepared, ordered, error = APP._prepare_jdbc_query(
            "WITH q AS (SELECT 1 AS n FROM dual) SELECT n FROM q", {}
        )
        self.assertIsNone(error)
        self.assertIsNotNone(prepared)
        self.assertEqual(ordered, [])
        _, _, error = APP._prepare_jdbc_query("UPDATE t SET a=1", {})
        self.assertEqual(error["status"], 400)

    def test_bind_count_mismatch_returns_400_before_java_launch(self):
        runtime = {"available": True, "java": "java", "classpath": "cp", "jars": []}
        with mock.patch.object(
            APP, "detect_jasper_runtime", return_value=runtime
        ), mock.patch.object(
            APP, "_allowed_jdbc_jars", return_value=["ojdbc.jar"]
        ), mock.patch.object(
            APP, "_compile_java_helper", return_value={"ok": True, "classpath": "cp"}
        ), mock.patch.object(
            APP.subprocess, "run"
        ) as run:
            result = APP.query_database(
                "sample-rows",
                "jdbc:oracle:thin:@db",
                "user",
                "secret",
                "SELECT ? FROM T",
                test_bind={},
            )
        self.assertEqual(
            result, {"ok": False, "status": 400, "error": "Bind count mismatch"}
        )
        run.assert_not_called()


class _HandlerHarness(APP.StudioRequestHandler):
    def __init__(self, path, server, payload=None):
        self.server = server
        self.path = path
        self.status = None
        self.headers_out = {}
        self.wfile = io.BytesIO()
        body = json.dumps(payload or {}).encode("utf-8")
        self.rfile = io.BytesIO(body)
        self.headers = {
            "Content-Type": "application/json",
            "Content-Length": str(len(body)),
            "Host": str(server.server_address[0]),
        }

    def send_response(self, status):
        self.status = status

    def send_header(self, key, value):
        self.headers_out[key] = value

    def end_headers(self):
        pass

    def send_error(self, status, message=None):
        self.status = status

    def response_json(self):
        return json.loads(self.wfile.getvalue().decode("utf-8"))


class _FakeServer:
    def __init__(self, host, allow_db_over_lan=False):
        self.server_address = (host, 8765)
        self.server_port = 8765
        self.allow_db_over_lan = allow_db_over_lan
        self.jasper_home_override = ""


class RagEmptyContextTests(unittest.TestCase):
    def test_doctor_income_by_department_uses_bundled_starter_without_schema(self):
        request = (
            "Make a report that displays all doctors income filtered by department."
        )
        with mock.patch.object(APP, "builtin_catalog_rows", return_value=[]):
            result = APP.rag_generate_report(request, {"isEmpty": True}, [])

        config = result["config"]
        self.assertEqual(config["reportName"], "doctor_income_by_department_j")
        self.assertEqual(
            [group["codeField"] for group in config["groups"]], ["DPCD", "DRCD"]
        )
        self.assertIn("$P{dpcd}", config["queryString"])
        self.assertTrue(
            {"GROSS_AMT", "NET_AMT"}.issubset(
                {column["field"] for column in config["columns"]}
            )
        )
        self.assertNotIn("Yousef Karam", result["jrxml"])
        self.assertIn("starter template", result["generationNote"].lower())

    def test_empty_context_is_a_clean_client_error_not_a_server_traceback(self):
        server = _FakeServer("127.0.0.1")
        payload = {
            "request": "patient visits by clinic",
            "config": {},
            "schemaRows": [],
        }
        with mock.patch.object(
            APP, "builtin_catalog_rows", return_value=[]
        ), mock.patch.object(APP.LOGGER, "exception") as log_exception:
            handler = _HandlerHarness("/api/rag-generate", server, payload)
            handler.do_POST()

        self.assertEqual(handler.status, 400)
        self.assertEqual(
            handler.response_json(),
            {
                "error": "No matching fields were found. Load a JRXML report, SQL query, or schema export first."
            },
        )
        log_exception.assert_not_called()


class FixRound3Section3Tests(unittest.TestCase):
    def test_jdbc_panel_requires_driver_and_db_allowed_and_explains_denial(self):
        html = APP.WEB_UI_HTML
        self.assertIn('hasJdbcDriver && dbAllowed ? "block" : "none"', html)
        self.assertIn('hasJdbcDriver && !dbAllowed ? "block" : "none"', html)
        self.assertIn('id="dbToolsBlockedNote"', html)
        self.assertIn("localhost-bound Studio", html)
        self.assertIn("--allow-db-over-lan", html)

    def test_loopback_detection_covers_localhost_and_ip_loopbacks(self):
        for host in ("localhost", "127.0.0.1", "127.0.0.2", "::1"):
            with self.subTest(host=host):
                self.assertTrue(APP.is_loopback_bind(_FakeServer(host)))
        self.assertFalse(APP.is_loopback_bind(_FakeServer("0.0.0.0")))

    def test_both_db_endpoints_are_denied_on_nonloopback_by_default(self):
        server = _FakeServer("10.0.0.8")
        with mock.patch.object(
            APP, "query_database", return_value={"ok": True}
        ) as query:
            for path in ("/api/db/introspect", "/api/db/sample-rows"):
                handler = _HandlerHarness(path, server, {"password": "never-log"})
                handler.do_POST()
                self.assertEqual(handler.status, 403)
                self.assertEqual(
                    handler.response_json(),
                    {
                        "ok": False,
                        "error": "Database tools require the Studio to be bound to localhost.",
                    },
                )
        query.assert_not_called()

    def test_loopback_and_explicit_lan_override_allow_db_endpoints(self):
        payload = {"ok": True}
        for server in (
            _FakeServer("127.0.0.1"),
            _FakeServer("10.0.0.8", allow_db_over_lan=True),
        ):
            for path in ("/api/db/introspect", "/api/db/sample-rows"):
                with self.subTest(host=server.server_address[0], path=path):
                    with mock.patch.object(
                        APP, "query_database", return_value=payload
                    ) as query:
                        handler = _HandlerHarness(
                            path, server, {"jdbcUrl": "jdbc:oracle:thin:@db"}
                        )
                        handler.do_POST()
                    self.assertEqual(handler.status, 200)
                    self.assertEqual(handler.response_json(), payload)
                    query.assert_called_once()

    def test_runtime_response_reports_db_allowed(self):
        server = _FakeServer("10.0.0.8")
        with mock.patch.object(
            APP, "detect_jasper_runtime", return_value={"available": True}
        ), mock.patch.object(APP, "_allowed_jdbc_jars", return_value=["ojdbc.jar"]):
            handler = _HandlerHarness("/api/runtime", server)
            handler.do_GET()
        self.assertFalse(handler.response_json()["dbAllowed"])
        self.assertEqual(handler.response_json()["jdbcJars"], ["ojdbc.jar"])

        server.allow_db_over_lan = True
        with mock.patch.object(
            APP, "detect_jasper_runtime", return_value={"available": True}
        ), mock.patch.object(APP, "_allowed_jdbc_jars", return_value=["ojdbc.jar"]):
            handler = _HandlerHarness("/api/runtime", server)
            handler.do_GET()
        self.assertTrue(handler.response_json()["dbAllowed"])

    def test_cli_flag_sets_server_override_and_warns_about_cleartext_credentials(self):
        class StubServer:
            server_address = ("0.0.0.0", 8765)

            def serve_forever(self):
                raise KeyboardInterrupt

            def server_close(self):
                pass

        server = StubServer()
        with mock.patch.object(
            APP.sys,
            "argv",
            ["studio", "--host", "0.0.0.0", "--allow-db-over-lan", "--no-browser"],
        ), mock.patch.object(
            APP, "auto_configure_jasper_environment", return_value={"ireport": None}
        ), mock.patch.object(
            APP, "ThreadingHTTPServer", return_value=server
        ), mock.patch.object(
            APP, "allowed_jasper_roots", return_value=[]
        ), mock.patch.object(
            APP, "detect_lan_ip", return_value="192.0.2.4"
        ), mock.patch(
            "builtins.print"
        ) as print_mock:
            APP.main()
        self.assertTrue(server.allow_db_over_lan)
        printed = " ".join(
            str(call.args[0]) for call in print_mock.call_args_list if call.args
        )
        self.assertIn("cleartext HTTP", printed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
