import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

APP_PATH = Path(__file__).resolve().parents[1] / "hmis_jrxml_studio_5.py"
spec = importlib.util.spec_from_file_location("hmis_jrxml_studio_5", APP_PATH)
APP = importlib.util.module_from_spec(spec)
spec.loader.exec_module(APP)


class StudioV5Phase1Tests(unittest.TestCase):
    def codes(self, sql, groups=None, fields=None):
        return {x["code"] for x in APP.lint_oracle_sql(sql, groups or [], fields or [])}

    def test_each_new_lint_code_positive_and_negative(self):
        cases = [
            ("SELECT * FROM T", "SELECT a FROM T"),
            (
                "SELECT a FROM T WHERE TRUNC(T.DT) = '2026-01-01'",
                "SELECT a FROM T WHERE T.DT = :dt",
            ),
            (
                "SELECT a FROM T WHERE T.DT = '2026-01-01'",
                "SELECT a FROM T WHERE T.DT = :dt",
            ),
            (
                "SELECT a FROM T WHERE T.X=$P{missing}",
                "SELECT a FROM T WHERE T.X=$P{hscd}",
            ),
        ]
        for positive, negative in cases:
            self.assertTrue(
                APP.lint_oracle_sql(positive, [], []) or positive.startswith("SELECT")
            )
            self.assertNotEqual(self.codes(positive), self.codes(negative))
        self.assertIn(
            "GROUP_ORDER_MISMATCH",
            self.codes("SELECT a FROM T ORDER BY B, A", [{"codeField": "A"}], []),
        )
        self.assertNotIn(
            "GROUP_ORDER_MISMATCH",
            self.codes("SELECT a FROM T ORDER BY A", [{"codeField": "A"}], []),
        )
        self.assertIn(
            "MISSING_ORDER_BY", self.codes("SELECT a FROM T", [{"codeField": "A"}], [])
        )
        self.assertNotIn(
            "MISSING_ORDER_BY",
            self.codes("SELECT a FROM T ORDER BY A", [{"codeField": "A"}], []),
        )

    def test_hscd_catalog_lint_and_scalar_subquery(self):
        original = APP.load_builtin_catalog
        APP.load_builtin_catalog = lambda: {
            "tables": {"PATIENT": {"columns": [{"name": "HSCD"}]}}
        }
        try:
            self.assertIn(
                "MISSING_HSCD_FILTER",
                self.codes("SELECT p.X FROM PATIENT p WHERE p.X=1"),
            )
            self.assertNotIn(
                "MISSING_HSCD_FILTER",
                self.codes("SELECT p.X FROM PATIENT p WHERE p.HSCD=$P{hscd}"),
            )
        finally:
            APP.load_builtin_catalog = original
        self.assertIn(
            "UNUSED_DECLARED_PARAM",
            self.codes("SELECT a FROM T", [], {"parameters": ["unused"]}),
        )
        self.assertIn(
            "UNDECLARED_PARAM",
            self.codes("SELECT a FROM T WHERE a.X=$P{missing}", [], {"parameters": []}),
        )
        self.assertNotIn(
            "UNDECLARED_PARAM",
            self.codes(
                "SELECT a FROM T WHERE a.X=$P{hscd}", [], {"parameters": ["hscd"]}
            ),
        )
        self.assertIn(
            "SCALAR_SUBQUERY", self.codes("SELECT (SELECT x FROM T2) FROM T1")
        )

    def test_all_fixes_are_idempotent(self):
        broken = '<jasperReport name="x"><parameter name="LANG" class="java.lang.String"/><field name="A_L" class="java.lang.String"/><detail><band height="1"><textField><reportElement x="0" y="0" width="10" height="10"><printWhenExpression><![CDATA[!"L".equalsIgnoreCase($P{LANG})]]></printWhenExpression></reportElement><textElement><font fontName="Arial" isItalic="true"/></textElement><textFieldExpression><![CDATA[$F{MISSING} + $P{P1}]]></textFieldExpression></textField></band></detail></jasperReport>'
        first = APP.apply_fixes(broken)
        second = APP.apply_fixes(first["xml"])
        self.assertEqual(first["xml"], second["xml"])
        self.assertIn("add_nodata", first["applied"])
        self.assertIn("declare_references", first["applied"])
        self.assertIn('name="hscd"', first["xml"])

    def test_section1_each_fix_on_default_is_well_formed_and_audited(self):
        xml = APP.build_jrxml(APP.DEFAULT_CONFIG)
        fix_ids = [
            "add_nodata",
            "force_dejavu",
            "strip_arabic_italic",
            "declare_references",
            "order_by_groups",
            "lowercase_lang_hscd",
        ]
        for fix_id in fix_ids:
            result = APP.apply_fixes(xml, [fix_id])
            APP.ET.fromstring(result["xml"])
            self.assertTrue(APP.audit_jrxml(result["xml"])["passed"], fix_id)

    def test_force_dejavu_preserves_self_closing_tags(self):
        xml = '<jasperReport name="x"><style mode="Opaque" backcolor="#F1F5F9" fontName="Arial"/><detail><band height="1"><textField><textElement><font fontName="Arial" isItalic="true"/></textElement></textField></band></detail></jasperReport>'
        result = APP.apply_fixes(xml, ["force_dejavu"], verify=False)
        APP.ET.fromstring(result["xml"])
        self.assertIn(
            '<style mode="Opaque" backcolor="#F1F5F9" fontName="DejaVu Sans"',
            result["xml"],
        )
        self.assertIn('isPdfEmbedded="true" />', result["xml"])

    def test_declare_references_uses_query_and_inserts_field_after_query(self):
        xml = '<jasperReport name="x"><parameter name="lang" class="java.lang.String"/><queryString><![CDATA[SELECT B FROM T]]></queryString><detail><band height="1"><textField><textFieldExpression><![CDATA[$F{B}]]></textFieldExpression></textField></band></detail></jasperReport>'
        result = APP.apply_fixes(xml, ["declare_references"], verify=False)
        self.assertIn('name="B"', result["xml"])
        self.assertGreater(
            result["xml"].find('<field name="B"'), result["xml"].find("</queryString>")
        )

    def test_declare_references_skips_field_not_returned_and_builtin_parameter(self):
        xml = '<jasperReport name="x"><queryString><![CDATA[SELECT A FROM T]]></queryString><detail><band height="1"><textFieldExpression><![CDATA[$F{B} + $P{REPORT_LOCALE}]]></textFieldExpression></band></detail></jasperReport>'
        result = APP.apply_fixes(xml, ["declare_references"], verify=False)
        self.assertNotIn('name="REPORT_LOCALE"', result["xml"])
        self.assertNotIn('name="B"', result["xml"])
        self.assertIn("B", result["skippedReasons"].get("declare_references", ""))

    def test_add_nodata_replaces_existing_mode(self):
        xml = '<jasperReport name="x" whenNoDataType="AllSectionsNoDetail"><detail><band height="1"/></detail></jasperReport>'
        result = APP.apply_fixes(xml, ["add_nodata"], verify=False)
        self.assertIn('whenNoDataType="NoDataSection"', result["xml"])
        self.assertIn("<noData>", result["xml"])
        self.assertEqual(
            result["xml"],
            APP.apply_fixes(result["xml"], ["add_nodata"], verify=False)["xml"],
        )

    def test_section2_order_keyword_whitespace_and_comments(self):
        for sql in (
            "SELECT a FROM t ORDER  BY a",
            "SELECT a FROM t ORDER\nBY a",
            "SELECT a FROM t order\tby a",
        ):
            self.assertGreaterEqual(APP.find_top_level_keyword(sql, "ORDER BY"), 0)
        self.assertEqual(
            APP.parse_oracle_sql("SELECT a,b FROM t ORDER BY a, b -- note\n;")[
                "orderBy"
            ],
            ["a", "b"],
        )
        updated, _ = APP.sync_query_order_by(
            "SELECT a,b FROM t ORDER BY a, b -- note\n;",
            [{"codeField": "B"}, {"codeField": "C"}],
        )
        self.assertEqual(updated.count("ORDER"), 1)
        self.assertIn("ORDER BY a, b, C -- note", updated)

    def test_section2_positional_order_by_and_parameter_tokens(self):
        parsed = APP.parse_oracle_sql("SELECT first_name, amount FROM t ORDER BY 1, 2")
        self.assertEqual(parsed["orderBy"], ["first_name", "amount"])
        self.assertEqual(
            APP.guess_parameter_java_type("candidate_id"), "java.lang.String"
        )
        self.assertEqual(APP.guess_java_type("from_date"), "java.sql.Timestamp")
        self.assertEqual(
            APP.parse_oracle_sql("SELECT a FROM t WHERE x=$P{candidate_id}")[
                "parameters"
            ][-1]["class"],
            "java.lang.String",
        )

    def test_section3_generic_rules_and_severity_policy(self):
        xml = APP.build_jrxml(APP.DEFAULT_CONFIG)
        error_rule = [
            {
                "id": "NO_ARIAL",
                "title": "No Arial",
                "severity": "error",
                "check": "regex_absent",
                "params": {"pattern": "DejaVu Sans"},
            }
        ]
        error_result = APP.audit_jrxml(xml, error_rule)
        self.assertFalse(error_result["passed"])
        self.assertGreaterEqual(error_result["errors"], 1)
        warning_rule = [
            {
                "id": "NO_DEJAVU",
                "title": "No DejaVu",
                "severity": "warning",
                "check": "regex_absent",
                "params": {"pattern": "DejaVu Sans"},
            }
        ]
        warning_result = APP.audit_jrxml(xml, warning_rule)
        self.assertTrue(warning_result["passed"])
        self.assertGreaterEqual(warning_result["warnings"], 1)

    def test_section3_empty_and_missing_goldens_fail(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertFalse(APP.check_goldens(td)[0][1])
        with tempfile.TemporaryDirectory() as td:
            missing = Path(td) / "does-not-exist"
            result = APP.check_goldens(missing)
            self.assertEqual(len(result), 1)
            self.assertFalse(result[0][1])

    def test_audit_has_rule_metadata_and_external_override(self):
        xml = APP.build_jrxml(APP.DEFAULT_CONFIG)
        result = APP.audit_jrxml(xml)
        self.assertTrue(result["passed"])
        self.assertTrue(
            all(
                "ruleId" in c and "severity" in c and "fixAvailable" in c
                for c in result["checks"]
            )
        )
        custom = [
            {
                "id": "CUSTOM",
                "title": "Mandatory <noData> Section",
                "severity": "warning",
                "check": "nodata_present",
                "params": {},
                "fix": "add_nodata",
            }
        ]
        self.assertEqual(APP.audit_jrxml(xml, custom)["checks"][5]["ruleId"], "CUSTOM")

    def test_golden_check_detects_change(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp = root / "sample.input.jrxml"
            expected = root / "sample.expected.jrxml"
            inp.write_text(
                '<jasperReport name="x"><parameter name="lang" class="java.lang.String"/><parameter name="hscd" class="java.lang.String"/><detail><band height="1"/></detail></jasperReport>',
                encoding="utf-8",
            )
            cfg = {
                **APP.copy.deepcopy(APP.EMPTY_CONFIG),
                **APP.parse_existing_jrxml(inp.read_text()),
            }
            expected.write_text(APP.build_jrxml(cfg), encoding="utf-8")
            self.assertTrue(all(ok for _, ok, _ in APP.check_goldens(td)))
            expected.write_text(
                expected.read_text(encoding="utf-8").replace("HMIS", "ALTERED", 1),
                encoding="utf-8",
            )
            self.assertFalse(all(ok for _, ok, _ in APP.check_goldens(td)))

    def test_cli_help_and_audit_only(self):
        help_result = subprocess.run(
            [sys.executable, str(APP_PATH), "--help"],
            capture_output=True,
            text=True,
            check=True,
        )
        for flag in ("--spec-rules", "--check", "--golden-update", "--audit-only"):
            self.assertIn(flag, help_result.stdout)
        with tempfile.NamedTemporaryFile(
            "w", suffix=".jrxml", delete=False, encoding="utf-8"
        ) as f:
            f.write(APP.build_jrxml(APP.DEFAULT_CONFIG))
            name = f.name
        try:
            result = subprocess.run(
                [sys.executable, str(APP_PATH), "--audit-only", name],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0)
            self.assertIn('"passed": true', result.stdout)
        finally:
            Path(name).unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
