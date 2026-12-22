import json
import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import hmis_jrxml_studio_5 as studio
from hmis_jrxml_studio.rag.index import build_catalog_index


XML = """<jasperReport>
  <field name="PATIENT_ID" class="java.lang.Long"/>
  <field name="AMOUNT" class="java.math.BigDecimal"/>
  <field name="VISIT_DATE" class="java.sql.Timestamp"/>
  <field name="ACTIVE" class="java.lang.Boolean"/>
  <field name="PATIENT_NAME_L" class="java.lang.String"/>
  <field name="PATIENT_NAME_A" class="java.lang.String"/>
</jasperReport>"""


class Phase2PreviewDbTests(unittest.TestCase):
    def test_sample_data_respects_declared_java_classes(self):
        with tempfile.TemporaryDirectory() as td:
            result = studio.generate_sample_data(XML, rows=3, report_name="typed report", work_dir=td)
            self.assertTrue(result["ok"])
            self.assertEqual(result["rowCount"], 3)
            row = result["rows"][0]
            self.assertIsInstance(row["PATIENT_ID"], int)
            self.assertIsInstance(row["AMOUNT"], float)
            self.assertRegex(row["VISIT_DATE"], r"^2026-01-\d\dT")
            self.assertIsInstance(row["ACTIVE"], bool)
            self.assertIn("PATIENT_NAME_A", row)
            saved = Path(result["path"]).resolve()
            self.assertTrue(saved.is_file())
            self.assertEqual(saved.parent, Path(td).resolve() / "samples")
            self.assertEqual(json.loads(saved.read_text(encoding="utf-8")), result["rows"])

    def test_sample_data_report_name_is_sandboxed(self):
        with tempfile.TemporaryDirectory() as td:
            result = studio.generate_sample_data(XML, report_name="../../outside/unsafe", work_dir=td)
            saved = Path(result["path"]).resolve()
            self.assertEqual(saved.parent, Path(td).resolve() / "samples")
            self.assertNotIn("..", saved.name)

    def test_preview_size_limit(self):
        oversized = "x" * (studio.PREVIEW_MAX_BYTES + 1)
        result = studio.preview_report(XML, oversized, lang="L")
        # Runtime gating may happen before data handling in an empty sandbox;
        # the API-level limit is separately enforced by the request handler.
        self.assertIn("error", result)
        with patch.object(studio, "detect_jasper_runtime", return_value={"available": True, "javac": "javac", "java": "java", "jars": []}):
            result = studio.preview_report(XML, oversized, lang="L")
            self.assertIn("2 MB", result["error"])

    @patch("hmis_jrxml_studio_5.shutil.which", return_value=None)
    def test_preview_runtime_unavailable_is_clean(self, _which):
        result = studio.preview_report(XML, [], lang="both")
        self.assertFalse(result["ok"])
        self.assertTrue(result["error"].startswith("runtime unavailable"))

    @patch("hmis_jrxml_studio_5.shutil.which", return_value=None)
    def test_db_runtime_unavailable_does_not_echo_credentials(self, _which):
        secret = "super-secret-password"
        result = studio.query_database("introspect", "jdbc:oracle:thin:@db", "admin", secret, "select 1")
        serialized = json.dumps(result, ensure_ascii=False)
        self.assertFalse(result["ok"])
        self.assertTrue(result["error"].startswith("runtime unavailable"))
        self.assertNotIn(secret, serialized)

    def test_db_failure_response_does_not_echo_subprocess_stderr(self):
        runtime = {"available": True, "javac": "javac", "java": "java", "jars": ["/tmp/ojdbc.jar"]}
        secret = "credential-not-in-response"
        with patch.object(studio, "detect_jasper_runtime", return_value=runtime), patch.object(studio, "_compile_java_helper", return_value={"ok": True}), patch.object(studio.subprocess, "run", return_value=type("R", (), {"returncode": 1, "stdout": "", "stderr": secret})()):
            result = studio.query_database("introspect", "jdbc:oracle:thin:@db", "admin", secret, "select 1", driver_jar="ojdbc.jar")
        self.assertFalse(result["ok"])
        self.assertNotIn(secret, json.dumps(result))

    def test_preview_helper_source_contains_date_csv_font_and_unknown_glyph_support(self):
        self.assertIn("setDatePattern", studio.PREVIEW_HELPER_JAVA)
        self.assertIn("setUseFirstRowAsHeader", studio.PREVIEW_HELPER_JAVA)
        self.assertIn("setProperty", studio.PREVIEW_HELPER_JAVA)
        self.assertIn('"missingGlyphs":null', studio.PREVIEW_HELPER_JAVA)

    def test_query_protocol_uses_base64_sql_ordered_binds_and_no_password_argv(self):
        runtime = {"available": True, "javac": "javac", "java": "java", "jars": ["/tmp/jasperreports.jar", "/tmp/ojdbc.jar"]}
        calls = []
        fake = type("R", (), {"returncode": 0, "stdout": '{"columns":[]}', "stderr": ""})()
        def fake_run(argv, **kwargs):
            calls.append((argv, kwargs)); return fake
        binds = {"p_id": {"class": "java.lang.Long", "value": "7"}, "from_date": {"class": "java.util.Date", "value": "2026-01-01"}}
        with patch.object(studio, "detect_jasper_runtime", return_value=runtime), patch.object(studio, "_compile_java_helper", return_value={"ok": True}), patch.object(studio.subprocess, "run", side_effect=fake_run):
            result = studio.query_database("sample-rows", "jdbc:oracle:thin:@db", "admin", "password-do-not-leak", "SELECT *\nFROM T WHERE ID=$P{p_id} AND D=$P{from_date}", 10, driver_jar="ojdbc.jar", test_bind=binds)
        self.assertTrue(result["ok"])
        argv, kwargs = calls[-1]
        self.assertNotIn("password-do-not-leak", argv)
        lines = kwargs["input"].splitlines()
        self.assertEqual(lines[0], "sample-rows")
        self.assertEqual(base64.b64decode(lines[4]).decode("utf-8"), "SELECT *\nFROM T WHERE ID=? AND D=?")
        ordered = [
            (base64.b64decode(pair.split(":", 1)[0]).decode("utf-8"),
             base64.b64decode(pair.split(":", 1)[1]).decode("utf-8"))
            for pair in lines[7].split(",")
        ]
        self.assertEqual(ordered, [("java.lang.Long", "7"), ("java.util.Date", "2026-01-01")])

    def test_local_external_driver_jar_with_spaces_is_added_to_java_classpath(self):
        with tempfile.TemporaryDirectory() as td:
            jar = Path(td) / "ojdbc7 (1).jar"
            jar.write_bytes(b"test placeholder")
            runtime = {"available": True, "javac": "javac", "java": "java", "jars": []}
            calls = []
            fake = type("R", (), {"returncode": 0, "stdout": '{"columns":[]}', "stderr": ""})()
            def fake_run(argv, **kwargs):
                calls.append((argv, kwargs))
                return fake
            with patch.object(studio, "detect_jasper_runtime", return_value=runtime), \
                 patch.object(studio, "_allowed_jdbc_jars", return_value=[]), \
                 patch.object(studio, "_compile_java_helper", return_value={"ok": True}), \
                 patch.object(studio.subprocess, "run", side_effect=fake_run):
                result = studio.query_database(
                    "introspect", "jdbc:oracle:thin:@db", "HMIS", "not-in-argv",
                    "SELECT 1 FROM DUAL", driver_jar=str(jar),
                    driver_class="oracle.jdbc.driver.OracleDriver",
                    allow_external_driver_jar=True,
                )
            self.assertTrue(result["ok"])
            argv = calls[-1][0]
            classpath = argv[argv.index("-cp") + 1]
            self.assertIn(str(jar.resolve()), classpath)
            self.assertIn("ojdbc7 (1).jar", classpath)

    def test_external_driver_jar_requires_local_authorization(self):
        with tempfile.TemporaryDirectory() as td:
            jar = Path(td) / "ojdbc7 (1).jar"
            jar.write_bytes(b"test placeholder")
            runtime = {"available": True, "javac": "javac", "java": "java", "jars": []}
            with patch.object(studio, "detect_jasper_runtime", return_value=runtime), \
                 patch.object(studio, "_allowed_jdbc_jars", return_value=[]):
                result = studio.query_database(
                    "introspect", "jdbc:oracle:thin:@db", "HMIS", "secret",
                    "SELECT 1 FROM DUAL", driver_jar=str(jar),
                )
            self.assertFalse(result["ok"])
            self.assertIn("allowlisted JDBC driver JAR not found", result["error"])

    def test_query_validation_rejects_direct_substitution_writes_and_non_oracle_urls(self):
        for sql in ("UPDATE T SET A=1", "DELETE FROM T", "SELECT $P!{raw} FROM T"):
            result = studio.query_database("introspect", "jdbc:oracle:thin:@db", "u", "p", sql)
            self.assertEqual(result.get("status"), 400)
        result = studio.query_database("introspect", "jdbc:postgresql://db", "u", "p", "SELECT 1")
        self.assertEqual(result.get("status"), 400)

    def test_query_validation_rejects_multiple_statements_but_ignores_literal_semicolon(self):
        _, _, err = studio._prepare_jdbc_query("SELECT 1 FROM DUAL; DELETE FROM T", {})
        self.assertEqual(err.get("status"), 400)
        prepared, binds, err = studio._prepare_jdbc_query("SELECT 'A;B' AS VALUE FROM DUAL;", {})
        self.assertIsNone(err)
        self.assertEqual(prepared, "SELECT 'A;B' AS VALUE FROM DUAL")
        self.assertEqual(binds, [])

    def test_query_validation_rejects_write_cte_and_row_locks(self):
        for sql in (
            "WITH X AS (SELECT 1 FROM DUAL) DELETE FROM T",
            "SELECT ID FROM T FOR UPDATE",
        ):
            with self.subTest(sql=sql):
                _, _, err = studio._prepare_jdbc_query(sql, {})
                self.assertEqual(err.get("status"), 400)

    def test_database_mode_and_oracle_read_only_transaction_are_restricted(self):
        result = studio.query_database("update", "jdbc:oracle:thin:@db", "u", "p", "SELECT 1 FROM DUAL")
        self.assertEqual(result.get("status"), 400)
        self.assertIn('transaction.execute("SET TRANSACTION READ ONLY")', studio.QUERY_HELPER_JAVA)
        self.assertIn("decode64", studio.QUERY_HELPER_JAVA)
        self.assertNotIn("Base64.getDecoder", studio.QUERY_HELPER_JAVA)
        self.assertNotIn("TIMESTAMP_WITH_TIMEZONE", studio.QUERY_HELPER_JAVA)

    def test_oracle_database_panel_exposes_actions_without_persisting_credentials(self):
        html = studio.WEB_UI_HTML
        for control in ('id="dbJdbcUrl"', 'id="dbUsername"', 'id="dbPassword"', 'id="dbDriverJar"', 'id="dbSql"'):
            self.assertIn(control, html)
        self.assertIn('id="dbDriverJar" list="dbDriverJarOptions" value="C:\\ojdbc7.jar"', html)
        self.assertIn('id="dbDriverJarOptions"', html)
        self.assertIn("testOracleConnection()", html)
        self.assertIn("browseOracleSchema()", html)
        self.assertIn('id="browseOracleSchemaBtn"', html)
        self.assertIn('id="dbCatalogProgress"', html)
        self.assertIn('postOracleDb("catalog", payload)', html)
        self.assertIn("schemaRows = metadataRows", html)
        self.assertIn("maximum 60,000 columns", html)
        self.assertIn("Sample/query rows and credentials are never sent to a model.", html)
        self.assertIn("runOracleSelect()", html)
        self.assertIn('id="previewOracleRowsBtn"', html)
        self.assertIn("previewOracleRowsInPdf()", html)
        self.assertIn("SET TRANSACTION READ ONLY", studio.QUERY_HELPER_JAVA)

    def test_oracle_metadata_row_shape_is_consumable_by_rag_index(self):
        rows = [{"TABLE_NAME": "DOCTOR_VISITS", "COLUMN_NAME": "NET_AMT", "DATA_TYPE": "NUMBER"}]
        records = build_catalog_index(rows)
        record = next(item for item in records if item["table"] == "DOCTOR_VISITS")
        self.assertEqual(record["column"], "NET_AMT")
        self.assertEqual(record["type"], "NUMBER")
        self.assertEqual(record["source"], "catalog")


if __name__ == "__main__":
    unittest.main()
