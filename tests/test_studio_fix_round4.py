import base64
import contextlib
import io
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

from hmis_jrxml_studio import constants
import hmis_jrxml_studio_5 as studio


class Round4PreflightTests(unittest.TestCase):
    REQUIRED_CONSTANTS = (
        "AMOUNT_SUFFIX_TOKENS",
        "AMOUNT_TOKENS",
        "CODE_SUFFIX_TOKENS",
        "DATE_SUFFIX_TOKENS",
        "DATE_TYPE_TOKENS",
        "INTEGER_SUFFIX_TOKENS",
        "INTEGER_TOKENS",
    )

    def test_entry_point_constant_exports_are_available(self):
        for name in self.REQUIRED_CONSTANTS:
            with self.subTest(name=name):
                try:
                    getattr(constants, name)
                except AttributeError:
                    self.fail(
                        "hmis_jrxml_studio/constants.py is missing required "
                        "entry-point import: %s" % name
                    )


class Round4Section1BindProtocolTests(unittest.TestCase):
    def _run_query(self, query, test_bind=None):
        calls = []
        runtime = {
            "available": True,
            "java": "java",
            "javac": "javac",
            "classpath": "/tmp/jasperreports.jar",
            "jars": ["/tmp/ojdbc.jar"],
        }

        def fake_run(argv, **kwargs):
            calls.append((argv, kwargs))
            return type("Result", (), {"returncode": 0, "stdout": "{}", "stderr": ""})()

        real_temporary_directory = tempfile.TemporaryDirectory
        log_stream = io.StringIO()
        log_handler = logging.StreamHandler(log_stream)
        studio.LOGGER.addHandler(log_handler)
        temp_context = MagicMock()
        patches = (
            patch.object(studio, "detect_jasper_runtime", return_value=runtime),
            patch.object(studio, "_allowed_jdbc_jars", return_value=["/tmp/ojdbc.jar"]),
            patch.object(studio, "_compile_java_helper", return_value={"ok": True}),
            patch.object(studio.subprocess, "run", side_effect=fake_run),
        )
        try:
            with real_temporary_directory() as temp_path:
                temp_context.__enter__.return_value = temp_path
                temp_context.__exit__.return_value = False
                with patch.object(
                    studio.tempfile, "TemporaryDirectory", return_value=temp_context
                ), patches[0], patches[1], patches[2], patches[3]:
                    result = studio.query_database(
                        "sample-rows",
                        "jdbc:oracle:thin:@db",
                        "db-user",
                        "never-log-this-password",
                        query,
                        10,
                        driver_jar="ojdbc.jar",
                        test_bind=test_bind,
                    )
                temp_contents = "".join(
                    open(
                        os.path.join(root, name), encoding="utf-8", errors="replace"
                    ).read()
                    for root, _dirs, files in os.walk(temp_path)
                    for name in files
                )
        finally:
            studio.LOGGER.removeHandler(log_handler)
            log_handler.close()
        return result, calls, log_stream.getvalue(), temp_contents

    def test_stdin_has_exactly_eight_lines_and_roundtrips_special_utf8_bind(self):
        special = 'quotes "} and \\ slash, comma, colon: newline\nArabic: الطبيب — قيمة'
        result, calls, logs, temp_contents = self._run_query(
            "SELECT $P{p_value} FROM dual",
            {"p_value": {"class": "java.lang.String", "value": special}},
        )
        self.assertTrue(result["ok"])
        argv, kwargs = calls[0]
        self.assertEqual(len(kwargs["input"].splitlines()), 8)
        lines = kwargs["input"].splitlines()
        self.assertEqual(lines[0], "sample-rows")
        self.assertEqual(
            lines[4], base64.b64encode(b"SELECT ? FROM dual").decode("ascii")
        )
        self.assertEqual(lines[5], "10")
        self.assertEqual(lines[6], "")
        bind_type, bind_value = lines[7].split(":")
        self.assertEqual(
            base64.b64decode(bind_type).decode("utf-8"), "java.lang.String"
        )
        self.assertEqual(base64.b64decode(bind_value).decode("utf-8"), special)
        self.assertNotIn("never-log-this-password", argv)
        self.assertNotIn("never-log-this-password", kwargs.get("env", {}))
        self.assertNotIn("never-log-this-password", str(result))
        self.assertNotIn("never-log-this-password", logs)
        self.assertNotIn("never-log-this-password", temp_contents)

    def test_empty_bind_list_is_an_empty_eighth_line(self):
        result, calls, _logs, _temp_contents = self._run_query("SELECT 1 FROM dual", {})
        self.assertTrue(result["ok"])
        lines = calls[0][1]["input"].splitlines()
        self.assertEqual(len(lines), 8)
        self.assertEqual(lines[7], "")

    def test_oversized_encoded_bind_line_is_rejected_before_subprocess(self):
        result, calls, _logs, _temp_contents = self._run_query(
            "SELECT $P{p_value} FROM dual",
            {"p_value": {"class": "java.lang.String", "value": "x" * 50000}},
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result.get("status"), 400)
        self.assertEqual(result.get("error"), "Bind values too large")
        self.assertEqual(calls, [])

    def test_java_helper_uses_base64_pairs_date_conversion_and_safe_diagnostics(self):
        source = studio.QUERY_HELPER_JAVA
        self.assertIn("Base64.getDecoder().decode", source)
        self.assertNotIn("Pattern.compile", source)
        self.assertIn("java.sql.Date", source)
        self.assertIn("getClass().getName()", source)
        self.assertIn("parameter", source.lower())
        self.assertNotIn("testBindJson", source)


class Round4Section2RuntimeTests(unittest.TestCase):
    @staticmethod
    def _fake_jdk(root, version):
        home = Path(root)
        bindir = home / "bin"
        bindir.mkdir(parents=True, exist_ok=True)
        for executable in ("java", "javac"):
            path = bindir / executable
            path.write_text(
                "#!/bin/sh\necho '" + executable + " " + version + "' >&2\n",
                encoding="utf-8",
            )
            path.chmod(0o755)
        return home

    def test_runtime_combines_jasper_homes_keeps_highest_and_parses_versions(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            jasper = root / "jasper"
            jasper.mkdir()
            for name in ("jasperreports-5.6.0.jar", "jasperreports-6.20.6.jar"):
                (jasper / name).touch()
            jdk = self._fake_jdk(root / "jdk", "17.0.2")
            paths = {
                "java": str(jdk / "bin" / "java"),
                "javac": str(jdk / "bin" / "javac"),
            }
            studio._RUNTIME_CACHE.clear()
            with patch.object(
                studio.shutil, "which", side_effect=lambda name: paths.get(name)
            ):
                runtime = studio.detect_jasper_runtime(str(jasper))
            self.assertEqual(runtime["jasperVersion"], "6.20.6")
            self.assertTrue(runtime["jasperJar"].endswith("jasperreports-6.20.6.jar"))
            self.assertEqual(runtime["javaMajor"], 17)
            self.assertTrue(
                any(
                    "jasperreports-5.6.0.jar" in warning
                    for warning in runtime["warnings"]
                )
            )
            self.assertNotIn("jasperreports-5.6.0.jar", runtime["jars"])

    def test_java_major_parses_legacy_javac_version_style(self):
        with tempfile.TemporaryDirectory() as td:
            jdk = self._fake_jdk(Path(td) / "jdk8", "1.8.0_402")
            paths = {
                "java": str(jdk / "bin" / "java"),
                "javac": str(jdk / "bin" / "javac"),
            }
            studio._RUNTIME_CACHE.clear()
            with patch.object(
                studio.shutil, "which", side_effect=lambda name: paths.get(name)
            ):
                runtime = studio.detect_jasper_runtime(td)
            self.assertEqual(runtime["javaMajor"], 8)

    def test_detect_runtime_returns_shallow_copy_of_cached_mapping(self):
        studio._RUNTIME_CACHE.clear()
        first = studio.detect_jasper_runtime("/path/that/does/not/exist")
        first["dbAllowed"] = False
        second = studio.detect_jasper_runtime("/path/that/does/not/exist")
        self.assertNotIn("dbAllowed", second)

    def test_explicit_java_home_and_valid_existing_java_home_precedence(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            existing = self._fake_jdk(root / "existing-jdk", "17.0.1")
            explicit = self._fake_jdk(root / "explicit-jdk", "21.0.1")
            fallback = {
                "jdk_home": str(root / "fallback"),
                "java": "fallback-java",
                "javac": "fallback-javac",
            }
            with patch.dict(
                os.environ,
                {
                    "JAVA_HOME": str(existing),
                    "PATH": "original-path",
                    "JASPER_HOME": "",
                },
            ), patch.object(studio, "find_jdk8", return_value=fallback), patch.object(
                studio, "find_ireport_home", return_value=None
            ):
                kept = studio.auto_configure_jasper_environment()
                self.assertEqual(kept["jdk"]["jdk_home"], str(existing))
                self.assertEqual(os.environ["JAVA_HOME"], str(existing))
                selected = studio.auto_configure_jasper_environment(
                    explicit_java_home=str(explicit)
                )
                self.assertEqual(selected["jdk"]["jdk_home"], str(explicit))
                self.assertEqual(os.environ["JAVA_HOME"], str(explicit))

    def test_target_runtime_warnings_compare_families_and_java_note(self):
        self.assertTrue(
            studio.check_target_against_runtime(
                "7.x", {"jasperVersion": "6.20.6", "javaMajor": 17}
            )
        )
        self.assertTrue(
            studio.check_target_against_runtime(
                "6.x", {"jasperVersion": "7.0.3", "javaMajor": 17}
            )
        )
        self.assertTrue(
            any(
                "Verify the Java requirement" in x
                for x in studio.check_target_against_runtime(
                    "7.x", {"jasperVersion": "7.0.3", "javaMajor": 17}
                )
            )
        )
        self.assertEqual(
            studio.check_target_against_runtime(
                "6.x", {"jasperVersion": "6.20.6", "javaMajor": 8}
            ),
            [],
        )
        self.assertEqual(
            studio.check_target_against_runtime(
                "7.x", {"jasperVersion": "7.0.3", "javaMajor": None}
            ),
            [],
        )

    def test_target_warnings_are_exposed_by_compile_preview_and_audit(self):
        runtime = {
            "available": False,
            "jasperVersion": "6.20.6",
            "javaMajor": 17,
            "warnings": [],
            "jars": [],
        }
        with patch.object(studio, "detect_jasper_runtime", return_value=runtime):
            compiled = studio.compile_jrxml_to_jasper(
                "<jasperReport/>", target_jasper_version="7.x"
            )
            previewed = studio.preview_report(
                "<jasperReport/>", [], target_jasper_version="7.x"
            )
            audited_xml = studio.build_jrxml(studio.DEFAULT_CONFIG)
            audited = studio.audit_jrxml(audited_xml, target_jasper_version="7.x")
        self.assertTrue(compiled["targetWarnings"])
        self.assertTrue(previewed["targetWarnings"])
        target_check = next(
            item for item in audited["checks"] if item["name"] == "target_compat"
        )
        self.assertIn("runtime", target_check["detail"].lower())
        self.assertTrue(target_check["targetWarnings"])

    def test_runtime_handler_uses_copy_and_post_calculates_db_fields_per_server(self):
        class Server:
            def __init__(self, host):
                self.server_address = (host, 8765)
                self.server_port = 8765
                self.jasper_home_override = ""
                self.allow_db_over_lan = False

        cached = {
            "available": True,
            "jars": [],
            "warnings": [],
            "jasperVersion": "6.20.6",
        }
        with patch.object(
            studio, "detect_jasper_runtime", return_value=cached
        ), patch.object(studio, "_allowed_jdbc_jars", return_value=["ojdbc.jar"]):
            get_handler = _Round4HandlerHarness("/api/runtime", Server("0.0.0.0"))
            get_handler.do_GET()
            post_handler = _Round4HandlerHarness(
                "/api/runtime", Server("127.0.0.1"), {}
            )
            post_handler.do_POST()
        self.assertFalse(get_handler.response_json()["dbAllowed"])
        self.assertEqual(get_handler.response_json()["jdbcJars"], ["ojdbc.jar"])
        self.assertTrue(post_handler.response_json()["dbAllowed"])
        self.assertEqual(post_handler.response_json()["jdbcJars"], ["ojdbc.jar"])
        self.assertIn("targetWarnings", get_handler.response_json())
        self.assertIn("targetWarnings", post_handler.response_json())
        self.assertNotIn("dbAllowed", cached)
        self.assertNotIn("jdbcJars", cached)


class Round4Section3FixerTests(unittest.TestCase):
    def test_default_report_fixer_is_a_byte_identical_noop(self):
        xml = studio.build_jrxml(studio.DEFAULT_CONFIG)
        result = studio.apply_fixes(xml)
        self.assertEqual(result["applied"], [])
        self.assertEqual(result["xml"], xml)

    def test_dejavu_rewrites_only_different_values_and_keeps_tags_well_formed(self):
        xml = "<jasperReport><style fontName=\"Arial\"/><font fontName='DejaVu Sans' pdfFontName='DejaVu Sans' pdfEncoding='Identity-H' isPdfEmbedded='true'/></jasperReport>"
        result = studio.apply_fixes(xml, ["force_dejavu"], verify=False)
        self.assertIn('fontName="DejaVu Sans"', result["xml"])
        self.assertEqual(result["xml"].count("<style"), 1)
        studio.ET.fromstring(result["xml"])
        self.assertIn("<font ", result["xml"])
        self.assertTrue(result["xml"].rstrip().endswith("</jasperReport>"))

    def test_each_non_font_fix_remains_idempotent(self):
        broken = (
            '<jasperReport name="x"><parameter name="LANG" class="java.lang.String"/>'
            "<queryString><![CDATA[SELECT A FROM T]]></queryString>"
            '<detail><band height="1"><textField><reportElement x="0" y="0" width="10" height="10">'
            '<printWhenExpression><![CDATA[!"L".equalsIgnoreCase($P{LANG})]]></printWhenExpression></reportElement>'
            '<textElement><font fontName="Arial" isItalic="true"/></textElement>'
            "<textFieldExpression><![CDATA[$F{A} + $F{MISSING} + $P{P1}]]></textFieldExpression>"
            "</textField></band></detail></jasperReport>"
        )
        for fix_id in (
            "add_nodata",
            "strip_arabic_italic",
            "declare_references",
            "order_by_groups",
            "lowercase_lang_hscd",
        ):
            with self.subTest(fix_id=fix_id):
                once = studio.apply_fixes(broken, [fix_id], verify=False)["xml"]
                twice = studio.apply_fixes(once, [fix_id], verify=False)["xml"]
                self.assertEqual(twice, once)


class Round4Section4RobustnessTests(unittest.TestCase):
    @staticmethod
    def _large_catalog():
        columns = [
            {"name": "SYNTHETIC_%06d" % index, "javaClass": "java.lang.Boolean"}
            for index in range(120000)
        ]
        return {"tables": {"BIG_TABLE": {"columns": columns}}}

    def test_catalog_index_matches_agreement_conflict_missing_and_absent_behavior(self):
        catalog = {
            "tables": {
                "A": {
                    "columns": [
                        {"name": "AGREE", "javaClass": "java.lang.Long"},
                        {"name": "CONFLICT", "javaClass": "java.lang.Long"},
                        {"name": "MISSING", "javaClass": "java.lang.Boolean"},
                    ]
                },
                "B": {
                    "columns": [
                        {"name": "AGREE", "javaClass": "java.lang.Long"},
                        {"name": "CONFLICT", "javaClass": "java.lang.String"},
                        {"name": "MISSING", "javaClass": ""},
                    ]
                },
            }
        }
        with patch.object(studio, "load_builtin_catalog", return_value=catalog):
            self.assertEqual(studio.guess_java_type("AGREE"), "java.lang.Long")
            self.assertEqual(studio.guess_java_type("CONFLICT"), "java.lang.String")
            self.assertEqual(studio.guess_java_type("MISSING"), "java.lang.String")
            self.assertEqual(
                studio.guess_java_type("NOT_IN_CATALOG"), "java.lang.String"
            )

    def test_catalog_index_answers_100_calls_on_120k_columns_under_half_second(self):
        catalog = self._large_catalog()
        studio._DATABASE_COLUMN_TYPE_INDEX = None
        studio._DATABASE_COLUMN_TYPE_INDEX_SOURCE = None
        with patch.object(studio, "load_builtin_catalog", return_value=catalog):
            start = time.perf_counter()
            answers = [studio.guess_java_type("SYNTHETIC_119999") for _ in range(100)]
            elapsed = time.perf_counter() - start
        self.assertEqual(answers, ["java.lang.Boolean"] * 100)
        self.assertLess(elapsed, 0.5, "catalog lookup took %.3fs" % elapsed)

    def test_ipv4_mapped_ipv6_is_normalized_for_loopback_detection(self):
        self.assertTrue(studio.is_loopback_bind(_Round4FakeServer("::ffff:127.0.0.1")))
        self.assertFalse(
            studio.is_loopback_bind(_Round4FakeServer("::ffff:192.168.1.5"))
        )

    def test_ui_runtime_refresh_contains_db_allowed_gate_and_explanation(self):
        html = studio.WEB_UI_HTML
        self.assertIn("const dbAllowed = Boolean(d.dbAllowed)", html)
        self.assertIn('hasJdbcDriver && dbAllowed ? "block" : "none"', html)
        self.assertIn('hasJdbcDriver && !dbAllowed ? "block" : "none"', html)
        self.assertIn("localhost-bound Studio", html)
        self.assertIn("--allow-db-over-lan", html)


class Round4Section5DefaultsTests(unittest.TestCase):
    def test_no_personal_name_and_system_user_defaults(self):
        root = Path(studio.__file__).parent
        source_files = [Path(studio.__file__)] + list(root.glob("*.py"))
        self.assertFalse(
            any("Yousef" in path.read_text(encoding="utf-8") for path in source_files)
        )
        self.assertIn("System User", studio.DEFAULT_CONFIG["printedByExpr"])
        make_as = [
            p for p in studio.DEFAULT_CONFIG["parameters"] if p.get("name") == "make_as"
        ]
        self.assertTrue(make_as)
        self.assertTrue(
            all(p.get("defaultValueExpression") == '"System User"' for p in make_as)
        )

    def test_row_num_currently_audits_without_a_declared_field(self):
        xml = studio.build_jrxml(studio.DEFAULT_CONFIG)
        audit = studio.audit_jrxml(xml)
        self.assertTrue(audit["passed"])
        self.assertIn("ROW_NUM", xml)
        self.assertNotIn('<field name="ROW_NUM"', xml)

    def test_orphan_comments_are_at_their_owning_definitions(self):
        constants_text = Path(constants.__file__).read_text(encoding="utf-8")
        compat_text = (
            Path(studio.__file__).parent / "hmis_jrxml_studio" / "jasper_compat.py"
        ).read_text(encoding="utf-8")
        entry_text = Path(studio.__file__).read_text(encoding="utf-8")
        self.assertLess(
            constants_text.index("Two em-spaces"), constants_text.index("PAIR_GAP")
        )
        self.assertLess(
            compat_text.index("Version-target facts"),
            compat_text.index("JASPER_TARGETS"),
        )
        self.assertIn("hmis_jrxml_studio/constants.py", entry_text)


class _Round4FakeServer:
    def __init__(self, host):
        self.server_address = (host, 8765)
        self.server_port = 8765
        self.jasper_home_override = ""
        self.allow_db_over_lan = False


class _Round4HandlerHarness(studio.StudioRequestHandler):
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


class Round4Section6DocumentationTests(unittest.TestCase):
    def test_every_cli_flag_is_mentioned_in_readme(self):
        help_text = subprocess.check_output(
            [sys.executable, str(Path(studio.__file__).resolve()), "--help"],
            text=True,
        )
        flags = sorted(set(re.findall(r"--[a-z][a-z0-9-]*", help_text)))
        readme = (Path(studio.__file__).parent / "README.md").read_text(
            encoding="utf-8"
        )
        for flag in flags:
            with self.subTest(flag=flag):
                self.assertIn(flag, readme)


if __name__ == "__main__":
    unittest.main(verbosity=2)
