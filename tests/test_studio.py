#!/usr/bin/env python3
import json
import tempfile
import threading
import urllib.error
import urllib.request
import unittest
from pathlib import Path
import importlib.util

APP_PATH = Path(__file__).resolve().parents[1] / "hmis_jrxml_studio_4.py"
SPEC = importlib.util.spec_from_file_location("hmis_jrxml_studio_4", APP_PATH)
APP = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(APP)


class StudioV4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.params_dir = Path(cls.tmp.name) / "params"
        cls.params_dir.mkdir()
        (cls.params_dir / "ok.csv").write_text(
            "name,default\nhscd,01\n", encoding="utf-8"
        )
        cls.server = APP.ThreadingHTTPServer(("127.0.0.1", 0), APP.StudioRequestHandler)
        cls.server.params_dir = str(cls.params_dir)
        cls.server.jasper_home_override = ""
        cls.server.jasper_allowlist = APP.allowed_jasper_roots()
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.tmp.cleanup()

    def post(self, path, payload, headers=None):
        h = {"Content-Type": "application/json"}
        h.update(headers or {})
        req = urllib.request.Request(
            self.url + path, data=json.dumps(payload).encode(), headers=h, method="POST"
        )
        return urllib.request.urlopen(req, timeout=5)

    def test_type_inference_whole_tokens(self):
        expected = {
            "STORE_NAME": "java.lang.String",
            "TOKEN": "java.lang.String",
            "PROVIDER_NAME_L": "java.lang.String",
            "TOTAL_VISITS": "java.lang.Long",
            "PAID_AMT": "java.math.BigDecimal",
            "REG_DATE": "java.sql.Timestamp",
            "FROM_DT": "java.sql.Timestamp",
            "DOCTOR_ID": "java.lang.Long",
            "NUMBER_OF_BEDS": "java.lang.Long",
        }
        for name, value in expected.items():
            self.assertEqual(APP.guess_java_type(name), value)

    def test_sql_depth_comments_aliases_and_defaults(self):
        sql = """SELECT h.HSHSNL, NVL(a.AMT,0), (SELECT x FROM t WHERE t.id=a.id) sub FROM appt a WHERE a.HSCD=$P{P_HSCD} AND a.d BETWEEN $P{from_date} AND $P{to_date} -- ORDER BY note\nORDER BY a.CLINIC_L, a.APPT_DATE DESC;"""
        result = APP.parse_oracle_sql(sql)
        self.assertEqual(
            [f["name"] for f in result["fields"]], ["HSHSNL", "COL_2", "sub"]
        )
        self.assertEqual(
            [p["name"] for p in result["parameters"]],
            ["lang", "hscd", "from_date", "to_date"],
        )
        self.assertEqual(result["orderBy"], ["CLINIC_L", "APPT_DATE"])
        self.assertTrue(
            all(
                p["defaultValueExpression"] != '"%"'
                for p in result["parameters"]
                if p["class"] == "java.util.Date"
            )
        )

    def test_order_by_comment_insertion(self):
        out, _ = APP.sync_query_order_by(
            "SELECT a FROM t ORDER BY a -- note\n", [{"codeField": "B"}]
        )
        self.assertIn("ORDER BY a, B -- note", out)

    def test_minimal_report_audit_and_declared_checks(self):
        xml = '<jasperReport name="x"><parameter name="HSCD" class="java.lang.String"/><parameter name="LANG" class="java.lang.String"/><field name="CL_L" class="java.lang.String"/><field name="CL_A" class="java.lang.String"/><field name="DT" class="java.sql.Timestamp"/><detail><band height="1"/></detail></jasperReport>'
        parsed = APP.parse_existing_jrxml(xml)
        cfg = {**APP.copy.deepcopy(APP.EMPTY_CONFIG), **parsed}
        cfg.pop("isEmpty", None)
        cfg["titleEn"] = "New Report"
        cfg["titleAr"] = "تقرير جديد"
        cfg["printedByExpr"] = '"System User"'
        output = APP.build_jrxml(cfg)
        audit = APP.audit_jrxml(output)
        self.assertTrue(audit["passed"])
        self.assertTrue(
            any(x["name"] == "Declared Field References" for x in audit["checks"])
        )
        self.assertTrue(
            any(x["name"] == "Declared Parameter References" for x in audit["checks"])
        )
        self.assertNotIn("Yousef Karam", output)

    def test_undeclared_hospital_falls_back_to_parameter(self):
        cfg = {
            **APP.copy.deepcopy(APP.EMPTY_CONFIG),
            "fields": [{"name": "CL_L", "class": "java.lang.String"}],
            "columns": [
                {
                    "field": "CL_L",
                    "headerEn": "Clinic",
                    "headerAr": "العيادة",
                    "width": 100,
                    "format": "text",
                }
            ],
            "hospitalEnField": "NOT_DECLARED",
            "hospitalArField": "NOT_DECLARED",
        }
        output = APP.build_jrxml(cfg)
        self.assertTrue(APP.audit_jrxml(output)["passed"])
        self.assertIn("$P{hscd}", output)

    def test_show_code_flag(self):
        base = APP.copy.deepcopy(APP.DEFAULT_CONFIG)
        base["groups"] = [
            {
                "name": "G",
                "codeField": "DPCD",
                "nameFieldEn": "DPNM_L",
                "nameFieldAr": "DPNM_A",
                "labelEn": "Department",
                "labelAr": "القسم",
                "showCode": False,
            }
        ]
        self.assertNotIn('Department: [" +', APP.build_jrxml(base))
        base["groups"][0]["showCode"] = True
        self.assertIn('Department: [" +', APP.build_jrxml(base))

    def test_rag_selected_flags_and_groups(self):
        result = APP.rag_generate_report(
            "patient name by clinic", APP.DEFAULT_CONFIG, []
        )
        self.assertTrue(result["audit"]["passed"])
        self.assertTrue(all("selected" in item for item in result["retrieved"]))
        selected = {
            item["name"].upper() for item in result["retrieved"] if item["selected"]
        }
        self.assertTrue(
            all(
                g["codeField"].upper() in selected
                for g in result["config"].get("groups", [])
            )
        )

    def test_security_rejects_path_origin_and_content_type(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.post("/api/parse-params-sheet", {"path": "../secret.csv"})
        self.assertGreaterEqual(cm.exception.code, 400)
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.post("/api/runtime", {}, {"Origin": "http://evil.example"})
        self.assertEqual(cm.exception.code, 403)
        req = urllib.request.Request(
            self.url + "/api/runtime",
            data=b"{}",
            headers={"Content-Type": "text/plain"},
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(cm.exception.code, 415)
        with self.assertRaises(urllib.error.HTTPError):
            self.post("/api/runtime", {"jasperHome": "/tmp/not-allowed"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
