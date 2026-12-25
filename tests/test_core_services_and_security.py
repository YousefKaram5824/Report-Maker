"""Unit tests for core services (projects, queue, glossary, encoding), security.py, and RAG fixes."""
import io
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from hmis_jrxml_studio import encoding, glossary, projects, queue, security
from hmis_jrxml_studio.rag import engine as rag_engine
from hmis_jrxml_studio.rag import index as rag_index
from hmis_jrxml_studio.rag import retrieve as rag_retrieve


class SecurityModuleTests(unittest.TestCase):
    def test_tokens_and_request_auth(self):
        tok = security.new_access_token()
        self.assertGreaterEqual(len(tok), 32)
        self.assertTrue(security.token_matches(tok, tok))
        self.assertFalse(security.token_matches(tok, tok + "x"))
        self.assertFalse(security.token_matches(None, tok))
        self.assertFalse(security.token_matches(tok, 123))

        self.assertTrue(security.request_has_token({"Authorization": f"Bearer {tok}"}, tok))
        self.assertTrue(security.request_has_token({"Authorization": f"bearer   {tok}  "}, tok))
        self.assertFalse(security.request_has_token({"Authorization": f"Basic {tok}"}, tok))
        self.assertTrue(security.request_has_token({}, tok, cookie_header=f"foo=bar; hmis_studio_token={tok}"))
        self.assertFalse(security.request_has_token({}, tok, cookie_header="hmis_studio_token=wrong"))
        self.assertFalse(security.request_has_token(None, tok, cookie_header=""))

    def test_security_headers_and_loopback_classification(self):
        headers = security.security_headers()
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])

        self.assertFalse(security.is_non_loopback("localhost"))
        self.assertFalse(security.is_non_loopback("127.0.0.1"))
        self.assertFalse(security.is_non_loopback("::1"))
        self.assertFalse(security.is_non_loopback("::ffff:127.0.0.1"))
        self.assertTrue(security.is_non_loopback(""))
        self.assertTrue(security.is_non_loopback("0.0.0.0"))
        self.assertTrue(security.is_non_loopback("::"))
        self.assertTrue(security.is_non_loopback("192.168.1.50"))
        self.assertTrue(security.is_non_loopback("studio.hospital.local"))

    def test_self_signed_certificate_paths(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch("hmis_jrxml_studio.security.shutil.which", return_value=None):
                with self.assertRaises(RuntimeError) as ctx:
                    security.create_self_signed_certificate("127.0.0.1", td)
                self.assertIn("OpenSSL was not found", str(ctx.exception))

            fail_proc = subprocess.CompletedProcess(["openssl"], 1, stdout="", stderr="err")
            with mock.patch("hmis_jrxml_studio.security.shutil.which", return_value="/usr/bin/openssl"), \
                 mock.patch("hmis_jrxml_studio.security.subprocess.run", return_value=fail_proc):
                with self.assertRaises(RuntimeError):
                    security.create_self_signed_certificate("127.0.0.1", td)

            ok_proc = subprocess.CompletedProcess(["openssl"], 0, stdout="", stderr="")
            with mock.patch("hmis_jrxml_studio.security.shutil.which", return_value="/usr/bin/openssl"), \
                 mock.patch("hmis_jrxml_studio.security.subprocess.run", return_value=ok_proc) as run_mock:
                cert_path, key_path = security.create_self_signed_certificate("studio.local", td)
                self.assertTrue(cert_path.endswith("studio.crt"))
                self.assertTrue(key_path.endswith("studio.key"))
                self.assertTrue(Path(key_path).exists())
                self.assertIn("/CN=studio.local", run_mock.call_args[0][0])

    def test_token_bucket_limiter_refill_and_eviction(self):
        limiter = security.TokenBucketLimiter(requests_per_minute=60, burst=2)
        self.assertEqual(limiter.consume("10.0.0.1"), (True, 0))
        self.assertEqual(limiter.consume("10.0.0.1"), (True, 0))
        allowed, retry_after = limiter.consume("10.0.0.1")
        self.assertFalse(allowed)
        self.assertGreaterEqual(retry_after, 1)

        # Force periodic stale-bucket cleanup at call #128
        limiter._buckets["stale-ip"] = (1.0, time.monotonic() - 1000)
        limiter._calls = 127
        limiter.consume("10.0.0.2")
        self.assertNotIn("stale-ip", limiter._buckets)

    def test_audit_log_redaction_and_rotation(self):
        with tempfile.TemporaryDirectory() as td:
            disabled = security.AuditLog(td, enabled=False)
            disabled.write("127.0.0.1", "GET", "/api/runtime", 200, 5)
            self.assertFalse(disabled.path.exists())

            log = security.AuditLog(td, enabled=True, max_bytes=120, backups=2)
            log.write("127.0.0.1", "POST", "/api/generate?token=secret", 200, 12, report_name="Doctor_Income")
            log.write("127.0.0.1", "POST", "/api/generate", 400, 4, report_name="http://evil.example/x")
            log.write("127.0.0.1", "POST", "/api/generate", 400, 4, report_name="bad\nname")
            log.write("127.0.0.1", "POST", "/api/generate", 200, 8, report_name="Valid Report 2")

            self.assertTrue(log.path.is_file())
            self.assertTrue(Path(str(log.path) + ".1").is_file())
            all_lines = []
            for suffix in ("", ".1", ".2"):
                p = Path(str(log.path) + suffix)
                if p.is_file():
                    all_lines.extend(json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip())
            self.assertTrue(all("?token=" not in row["endpoint"] for row in all_lines))
            report_names = [row["reportName"] for row in all_lines]
            self.assertIn("Valid Report 2", report_names)
            self.assertIn(None, report_names)
            self.assertNotIn("http://evil.example/x", report_names)
            self.assertFalse(Path(str(log.path) + ".3").exists())


class ProjectStoreTests(unittest.TestCase):
    def test_safe_name_unicode_and_reserved_collision_avoidance(self):
        ar1 = projects.safe_name("تقرير الدخل")
        ar2 = projects.safe_name("تقرير العيادات")
        self.assertEqual(ar1, "تقرير الدخل")
        self.assertNotEqual(ar1, ar2)

        con_name = projects.safe_name("CON")
        self.assertNotEqual(con_name.upper(), "CON")
        self.assertIn("-", con_name)

        esc1 = projects.safe_name("../a:b")
        esc2 = projects.safe_name("../a?b")
        self.assertNotIn("..", esc1)
        self.assertNotEqual(esc1, esc2)

    def test_save_load_delete_secret_stripping_and_autosave(self):
        with tempfile.TemporaryDirectory() as td:
            store_a = projects.ProjectStore(td, max_history=3, max_versions=3, autosave_token="tok-a")
            store_b = projects.ProjectStore(td, max_history=3, max_versions=3, autosave_token="tok-b")
            self.assertEqual(store_a.list_projects(), [])

            saved = store_a.save({
                "name": "Finance Project",
                "password": "leaked",
                "settings": {"jdbcUrl": "jdbc:oracle:thin:@db", "theme": "light"},
                "reports": [{"id": "r1", "name": "R1", "config": {"token": "nope", "titleEn": "Rev"}}],
            })
            self.assertNotIn("password", saved)
            self.assertNotIn("jdbcUrl", saved["settings"])
            self.assertNotIn("token", saved["reports"][0]["config"])
            self.assertEqual(saved["settings"]["theme"], "light")

            listed = store_a.list_projects()
            self.assertEqual(len(listed), 1)
            self.assertEqual(listed[0]["name"], "Finance Project")

            loaded = store_a.load("Finance Project")
            self.assertEqual(loaded["schemaVersion"], 1)

            store_a.autosave({"active": "r1", "secret": "hidden"})
            rec_a = store_a.recover_autosave()
            self.assertIsNotNone(rec_a)
            self.assertNotIn("secret", rec_a["workspace"])
            self.assertIsNone(store_b.recover_autosave())

            self.assertTrue(store_a.delete("Finance Project"))
            with self.assertRaises(ValueError):
                store_a.delete("Finance Project")
            with self.assertRaises(ValueError):
                store_a.load("Missing Project")
            with self.assertRaises(ValueError):
                store_a.save("not-a-dict")

    def test_undo_redo_and_version_history(self):
        with tempfile.TemporaryDirectory() as td:
            store = projects.ProjectStore(td, max_history=2, max_versions=2)
            proj = {"name": "HistProj", "reports": [{"id": "r1", "name": "R1", "config": {}}]}

            self.assertIsNone(store.undo("r1", {"v": 0}))
            self.assertIsNone(store.redo("r1", {"v": 0}))

            store.push_config("r1", {"v": 1}, project=proj)
            store.push_config("r1", {"v": 2}, project=proj)
            store.push_config("r1", {"v": 3}, project=proj)  # trims v=1 due to max_history=2

            prev = store.undo("r1", {"v": 4})
            self.assertEqual(prev, {"v": 3})
            nxt = store.redo("r1", prev)
            self.assertEqual(nxt, {"v": 4})

            store.add_version("r1", "<jasperReport name='v1'/>", note="Legacy")
            store.add_version("r1", "<jasperReport name='v2'/>", note="Full", config={"titleEn": "T2"}, audit={"passed": True}, project=proj)
            versions = store.versions("r1")
            self.assertEqual(len(versions), 2)

            v0 = store.restore_version("r1", 0)
            self.assertTrue(v0["legacy"])
            v1 = store.restore_version("r1", 1)
            self.assertFalse(v1["legacy"])
            self.assertEqual(v1["config"]["titleEn"], "T2")

            with self.assertRaises(ValueError):
                store.restore_version("r1", 99)
            with self.assertRaises(ValueError):
                store.add_version("r1", "x" * (2 * 1024 * 1024 + 10))


class ReportQueueTests(unittest.TestCase):
    def _wait_status(self, q, item_id, targets, timeout=3.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            item = q.item(item_id)
            if item and item["status"] in targets:
                return item
            time.sleep(0.01)
        self.fail(f"Item {item_id} did not reach {targets}; last={q.item(item_id)}")

    def test_auto_delivery_and_trim(self):
        q = queue.ReportQueue(
            processor=lambda snap: {"status": "generated", "audit": {"passed": True, "errors": 0, "warnings": 1}, "fixes": [{"id": "add_nodata"}]},
            delivery_mode="auto",
            max_items=2,
        )
        created = q.add([{"name": "R1"}, {"name": "R2"}, {"name": "R3"}])
        self.assertEqual(len(created), 3)
        self._wait_status(q, created[-1]["id"], {"delivered"})
        slim = q.status(full=False)
        self.assertLessEqual(len(slim), 2)
        self.assertIn("auditSummary", slim[0])
        self.assertEqual(len(q.status(full=True)), len(slim))
        self.assertGreaterEqual(q.counts().get("delivered", 0), 1)
        with self.assertRaises(ValueError):
            q.add("not-a-list")

    def test_manual_delivery_skip_retry_cancel_and_timeout(self):
        attempts = {"count": 0}

        def proc(snap):
            attempts["count"] += 1
            if snap["name"] == "Boom":
                raise RuntimeError("boom")
            if snap["name"] == "FailOnce" and attempts["count"] == 1:
                return {"status": "failed", "message": "transient"}
            return {"status": "generated", "message": "ok", "stages": [("generated", "Gen")]}

        q = queue.ReportQueue(processor=proc, delivery_mode="manual", delivery_timeout=0)
        fail_item = q.add([{"name": "FailOnce"}])[0]
        self._wait_status(q, fail_item["id"], {"failed"})
        q.retry(fail_item["id"])
        self._wait_status(q, fail_item["id"], {"compiled"})
        delivered = q.mark_delivered(fail_item["id"])
        self.assertEqual(delivered["status"], "delivered")

        skip_item = q.add([{"name": "ToSkip"}])[0]
        self._wait_status(q, skip_item["id"], {"compiled"})
        skipped = q.skip(skip_item["id"])
        self.assertEqual(skipped["stage"], "skipped")

        cancel_item = q.add([{"name": "ToCancel"}])[0]
        self._wait_status(q, cancel_item["id"], {"compiled"})
        cancelled = q.cancel(cancel_item["id"])
        self.assertEqual(cancelled["stage"], "cancelled")

        boom_item = q.add([{"name": "Boom"}])[0]
        self._wait_status(q, boom_item["id"], {"failed"})

        with self.assertRaises(ValueError):
            q.mark_delivered("missing")
        with self.assertRaises(ValueError):
            q.skip("missing")
        with self.assertRaises(ValueError):
            q.retry("missing")
        with self.assertRaises(ValueError):
            q.cancel(boom_item["id"])

        q_timeout = queue.ReportQueue(processor=lambda snap: {"status": "generated", "stages": []}, delivery_mode="manual", delivery_timeout=0.05)
        t_item = q_timeout.add([{"name": "Slow"}])[0]
        res = self._wait_status(q_timeout, t_item["id"], {"failed"})
        self.assertEqual(res["message"], "Delivery timeout")


class ProductionRagUpgradesTests(unittest.TestCase):
    def test_oracle_catalog_multischema_query_and_owner_normalization(self):
        from hmis_jrxml_studio.rag import oracle_catalog

        default_sql, default_binds, _ = oracle_catalog.oracle_catalog_page_query(0, 100)
        self.assertIn("USER_TAB_COLUMNS", default_sql)
        self.assertNotIn("ALL_TAB_COLUMNS", default_sql)
        self.assertEqual(set(default_binds.keys()), {"catalog_start", "catalog_end"})

        multi_sql, multi_binds, _ = oracle_catalog.oracle_catalog_page_query(0, 100, schemas=["HMIS", "fmis", "HMIS"])
        self.assertIn("ALL_TAB_COLUMNS", multi_sql)
        self.assertIn("WHERE c.OWNER IN ($P{catalog_owner_0}, $P{catalog_owner_1})", multi_sql)
        self.assertEqual(multi_binds["catalog_owner_0"]["value"], "HMIS")
        self.assertEqual(multi_binds["catalog_owner_1"]["value"], "FMIS")

        with self.assertRaises(ValueError):
            oracle_catalog.oracle_catalog_page_query(0, 100, schemas=["HMIS; DROP TABLE X"])

        row = oracle_catalog._normalize_metadata_row(
            {"OWNER": "FMIS", "TABLE_NAME": "INV_STP_WAREHOUSE", "COLUMN_NAME": "WAREHOUSE_ID", "DATA_TYPE": "NUMBER"}
        )
        self.assertEqual(row["OWNER"], "FMIS")
        self.assertEqual(row["TABLE_NAME"], "INV_STP_WAREHOUSE")

    def test_report_exemplars_and_expanded_blueprints(self):
        from hmis_jrxml_studio.rag import patterns

        loaded_patterns = patterns.load_report_patterns()
        pattern_ids = {p["id"] for p in loaded_patterns}
        self.assertGreaterEqual(len(loaded_patterns), 22)
        self.assertTrue({"outpat_clinic_booking_list", "fin_credit_list", "pcy_returned_drugs", "inp_admission_and_discharge"}.issubset(pattern_ids))

        exemplars = patterns.load_report_exemplars()
        self.assertGreaterEqual(len(exemplars), 40)
        hits = patterns.match_report_exemplars("Clinic Booking List appointments", exemplars=exemplars, limit=3)
        self.assertTrue(hits)
        self.assertGreaterEqual(hits[0]["matchedTokenCount"], 2)

    def test_seed_production_joins_used_in_draft_sql_for_plan(self):
        from hmis_jrxml_studio.authoring import draft_sql_for_plan

        rows = [
            {"TABLE_NAME": "BMAPNBOK", "COLUMN_NAME": "ABNMBR", "DATA_TYPE": "NUMBER"},
            {"TABLE_NAME": "BMAPNBOK", "COLUMN_NAME": "ABCLCD", "DATA_TYPE": "VARCHAR2"},
            {"TABLE_NAME": "BMAPNBOK", "COLUMN_NAME": "ABHSCD", "DATA_TYPE": "VARCHAR2"},
            {"TABLE_NAME": "TYCLINIC", "COLUMN_NAME": "CLCLCD", "DATA_TYPE": "VARCHAR2"},
            {"TABLE_NAME": "TYCLINIC", "COLUMN_NAME": "CLCLNL", "DATA_TYPE": "VARCHAR2"},
            {"TABLE_NAME": "TYCLINIC", "COLUMN_NAME": "CLHSCD", "DATA_TYPE": "VARCHAR2"},
        ]
        plan = {
            "columns": [
                {"table": "BMAPNBOK", "column": "ABNMBR", "field": "ABNMBR"},
                {"table": "TYCLINIC", "column": "CLCLNL", "field": "CLCLNL"},
            ],
            "groups": [],
            "measures": [],
            "filters": [],
        }
        draft = draft_sql_for_plan(plan, rows)
        self.assertIn("JOIN TYCLINIC", draft["sql"])
        self.assertIn("ABCLCD", draft["sql"])
        self.assertIn("CLCLCD", draft["sql"])
        self.assertTrue(any("seed production join" in n for n in draft["joinNotes"]))

    def test_parse_db_schemas_helper(self):
        import hmis_jrxml_studio_5 as studio

        self.assertEqual(studio._parse_db_schemas("hmis, FMIS , hmis"), ["HMIS", "FMIS"])
        self.assertEqual(studio._parse_db_schemas(["HMIS", "FMIS"]), ["HMIS", "FMIS"])
        self.assertEqual(studio._parse_db_schemas(""), [])

    def test_catalog_tables_page_column_and_all_search_scopes(self):
        from unittest import mock
        import hmis_jrxml_studio_5 as studio

        fake_catalog = {
            "source": "test",
            "format": "csv",
            "tables": {
                "AHTRNHST": {
                    "objectType": "TABLE",
                    "owner": "HMIS",
                    "comment": "Transaction history",
                    "columns": [
                        {"COLUMN_NAME": "THTTAM", "COLUMN_COMMENTS": "Total bill amount", "COLUMN_PURPOSE": "Revenue"},
                        {"COLUMN_NAME": "THHSCD", "COLUMN_COMMENTS": "Hospital code", "COLUMN_PURPOSE": "Tenant"},
                    ],
                },
                "TYCLINIC": {
                    "objectType": "TABLE",
                    "owner": "HMIS",
                    "comment": "Clinics",
                    "columns": [
                        {"COLUMN_NAME": "CLCLNL", "COLUMN_COMMENTS": "Clinic English name", "COLUMN_PURPOSE": "Label"},
                        {"COLUMN_NAME": "CLHSCD", "COLUMN_COMMENTS": "Hospital code", "COLUMN_PURPOSE": "Tenant"},
                    ],
                },
            },
        }
        with mock.patch.object(studio, "load_builtin_catalog", return_value=fake_catalog):
            t_only = studio.catalog_tables_page("THTTAM", scope="tables")
            self.assertEqual(t_only["matchedTables"], 0)

            c_only = studio.catalog_tables_page("THTTAM", scope="columns")
            self.assertEqual(c_only["matchedTables"], 1)
            self.assertEqual(c_only["totalMatchedColumns"], 1)
            self.assertEqual(c_only["tables"][0]["tableName"], "AHTRNHST")
            self.assertEqual(c_only["tables"][0]["matchedColumns"], ["THTTAM"])

            suffix_cols = studio.catalog_tables_page("HSCD*", scope="columns")
            self.assertEqual(suffix_cols["matchedTables"], 2)
            self.assertEqual(suffix_cols["totalMatchedColumns"], 2)

            comment_match = studio.catalog_tables_page("*REVENUE*", scope="columns")
            self.assertEqual(comment_match["matchedTables"], 1)
            self.assertEqual(comment_match["tables"][0]["tableName"], "AHTRNHST")

            combined = studio.catalog_tables_page("TYCLIN", scope="all")
            self.assertEqual(combined["matchedTables"], 1)
            self.assertEqual(combined["tables"][0]["tableName"], "TYCLINIC")

    def test_preview_query_extraction_and_bind_builder(self):
        import hmis_jrxml_studio_5 as studio

        jrxml = """<?xml version="1.0" encoding="UTF-8"?>
<jasperReport xmlns="http://jasperreports.sourceforge.net/jasperreports" name="t">
  <parameter name="hscd" class="java.lang.String"><defaultValueExpression><![CDATA["01"]]></defaultValueExpression></parameter>
  <parameter name="min_amt" class="java.math.BigDecimal"><defaultValueExpression><![CDATA[new BigDecimal("10.5")]]></defaultValueExpression></parameter>
  <parameter name="lang" class="java.lang.String"/>
  <queryString><![CDATA[SELECT CLCLCD FROM TYCLINIC WHERE CLHSCD = $P{hscd} AND AMT >= $P{min_amt} AND $P{lang} = 'L']]></queryString>
</jasperReport>"""
        sql, declared = studio._extract_jrxml_query_and_params(jrxml)
        self.assertIn("FROM TYCLINIC", sql)
        self.assertEqual(declared["hscd"]["default"], "01")
        self.assertEqual(declared["min_amt"]["default"], "10.5")

        binds = studio._build_preview_test_binds(sql, declared, user_params={"hscd": "02"}, lang="A")
        self.assertEqual(binds["hscd"], {"class": "java.lang.String", "value": "02"})
        # Unspecified min_amt defaults to all data (SQL NULL + bare comparison relaxation)
        self.assertEqual(binds["min_amt"], {"class": "java.math.BigDecimal", "value": ""})
        self.assertEqual(binds["lang"], {"class": "java.lang.String", "value": "A"})

        binds2, relax2 = studio._build_preview_test_binds(sql, declared, user_params={"hscd": "02"}, lang="L", return_relax=True)
        self.assertEqual(relax2, ["min_amt"])
        relaxed = studio._relax_unspecified_preview_sql(sql, relax2)
        self.assertIn("($P{min_amt} IS NULL OR AMT >= $P{min_amt})", relaxed)
        self.assertIn("CLHSCD = $P{hscd}", relaxed)
        self.assertNotIn("($P{hscd} IS NULL", relaxed)

    def test_preview_unspecified_params_default_to_all_data_patterns(self):
        import hmis_jrxml_studio_5 as studio

        sql = (
            "SELECT (SELECT USEPNL FROM TYUSRPRF WHERE USUSID = $P{user_id}) AS UNAME, T.THDATE "
            "FROM AHTRNHST T "
            "WHERE T.THHSCD = $P{hscd} "
            "AND T.THFCCD LIKE $P{fin_cat} "
            "AND ($P{dpcd} IS NULL OR T.THDPCD = $P{dpcd}) "
            "AND T.THDATE BETWEEN $P{from_date} AND $P{to_date}"
        )
        declared = {
            "user_id": {"class": "java.lang.String", "default": "ADMIN"},
            "hscd": {"class": "java.lang.String", "default": "01"},
            "fin_cat": {"class": "java.lang.String", "default": "01"},
            "dpcd": {"class": "java.lang.String", "default": "05"},
            "from_date": {"class": "java.util.Date", "default": ""},
            "to_date": {"class": "java.util.Date", "default": ""},
        }
        binds, relax = studio._build_preview_test_binds(sql, declared, user_params={}, lang="L", return_relax=True)
        self.assertEqual(binds["fin_cat"]["value"], "%")
        self.assertEqual(binds["dpcd"]["value"], "")
        self.assertEqual(binds["from_date"]["value"], "1900-01-01")
        self.assertEqual(binds["to_date"]["value"], "2099-12-31")
        self.assertEqual(binds["hscd"]["value"], "")
        self.assertIn("hscd", relax)
        self.assertNotIn("fin_cat", relax)
        self.assertNotIn("dpcd", relax)
        relaxed_sql = studio._relax_unspecified_preview_sql(sql, relax)
        self.assertIn("($P{hscd} IS NULL OR T.THHSCD = $P{hscd})", relaxed_sql)
        # Scalar subquery without aggregate must not be relaxed (avoids ORA-01427)
        self.assertIn("WHERE USUSID = $P{user_id})", relaxed_sql)
        self.assertNotIn("($P{user_id} IS NULL", relaxed_sql)

    def test_normalize_preview_rows_converts_oracle_jdbc_timestamps(self):
        import hmis_jrxml_studio_5 as studio

        jrxml = """<?xml version="1.0" encoding="UTF-8"?>
<jasperReport xmlns="http://jasperreports.sourceforge.net/jasperreports" name="t">
  <field name="THDATE" class="java.sql.Timestamp"/>
  <field name="birth_dt" class="java.util.Date"/>
  <field name="CODE" class="java.lang.String"/>
  <field name="clinicName" class="java.lang.String"/>
</jasperReport>"""
        rows = [{"THDATE": "2020-10-21 16:33:24.0", "BIRTH_DT": "2020-10-21", "CODE": "2020-10-21", "CLINICNAME": "Cardiology"}]
        norm = studio._normalize_preview_rows(rows, jrxml)
        self.assertEqual(norm[0]["THDATE"], "2020-10-21T16:33:24")
        self.assertEqual(norm[0]["BIRTH_DT"], "2020-10-21T00:00:00")
        self.assertEqual(norm[0]["birth_dt"], "2020-10-21T00:00:00")
        self.assertEqual(norm[0]["clinicName"], "Cardiology")
        # Non-date String field with bare YYYY-MM-DD stays untouched
        self.assertEqual(norm[0]["CODE"], "2020-10-21")
        # Runtime compile copy keeps all <field> elements untouched
        compiled_xml = studio._jrxml_for_runtime_compile(jrxml)
        for fname in ("THDATE", "birth_dt", "CODE", "clinicName"):
            self.assertIn(f'name="{fname}"', compiled_xml)

    def test_compile_java_helper_caches_class_files_and_param_lookups(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        import hmis_jrxml_studio_5 as studio

        with tempfile.TemporaryDirectory() as td_cache, tempfile.TemporaryDirectory() as td_run:
            fake_rt = {"javac": "javac", "jasperJar": "jasper-5.6.0.jar", "classpath": "cp.jar", "jars": []}
            def _fake_run(cmd, **kwargs):
                java_path = Path(cmd[-1])
                (java_path.parent / "DummyHelper.class").write_bytes(b"\xca\xfe\xba\xbe")
                return mock.MagicMock(returncode=0, stdout="", stderr="")
            with mock.patch.object(studio, "WORK_DIR_OVERRIDE", td_cache), \
                 mock.patch.object(studio.subprocess, "run", side_effect=_fake_run) as m_run:
                r1 = studio._compile_java_helper("class DummyHelper {}", "DummyHelper", fake_rt, td_run)
                r2 = studio._compile_java_helper("class DummyHelper {}", "DummyHelper", fake_rt, td_run)
                self.assertTrue(r1["ok"])
                self.assertFalse(r1["cached"])
                self.assertTrue(r2["ok"])
                self.assertTrue(r2["cached"])
                self.assertEqual(m_run.call_count, 1)

        studio._PARAM_OPTIONS_CACHE.clear()
        fake_creds = {"jdbcUrl": "jdbc:oracle:thin:@127.0.0.1:1521:xe", "username": "HMIS", "password": "pw"}
        with mock.patch.object(studio, "query_database", return_value={"ok": True, "rows": [{"CODE": "01", "LABEL_EN": "Main", "LABEL_AR": "الرئيسي"}]}) as m_q:
            res1 = studio.fetch_param_lookup_options(["hscd", "patient_type", "unknown_xyz"], fake_creds)
            res2 = studio.fetch_param_lookup_options(["hscd"], fake_creds)
            self.assertTrue(res1["ok"])
            self.assertEqual(res1["options"]["hscd"][0]["code"], "01")
            self.assertEqual(len(res1["options"]["patient_type"]), 3)
            self.assertNotIn("unknown_xyz", res1["options"])
            self.assertEqual(res2["options"]["hscd"][0]["code"], "01")
            self.assertEqual(m_q.call_count, 1)

    def test_api_preview_database_and_auto_fallback_modes(self):
        import io, json
        from unittest import mock
        import hmis_jrxml_studio_5 as studio

        jrxml = """<?xml version="1.0" encoding="UTF-8"?>
<jasperReport xmlns="http://jasperreports.sourceforge.net/jasperreports" name="t">
  <parameter name="hscd" class="java.lang.String"><defaultValueExpression><![CDATA["01"]]></defaultValueExpression></parameter>
  <queryString><![CDATA[SELECT CLCLCD, CLCLNL FROM TYCLINIC WHERE CLHSCD = $P{hscd}]]></queryString>
  <field name="CLCLCD" class="java.lang.String"/>
  <field name="CLCLNL" class="java.lang.String"/>
</jasperReport>"""

        def _call_preview(payload):
            sent = {}
            handler = studio.StudioRequestHandler.__new__(studio.StudioRequestHandler)
            handler.client_address = ("127.0.0.1", 12345)
            handler.server = mock.MagicMock()
            handler.server.jasper_home_override = ""
            handler.server.work_dir = "."
            handler.server.db_config = {
                "jdbcUrl": "jdbc:oracle:thin:@127.0.0.1:1521:xe",
                "username": "HMIS",
                "password": "secret",
                "driverJar": "",
                "driverClass": "",
            }
            handler._send_json = lambda obj, code=200: sent.update({"body": obj, "code": code})
            handler._post_compute_routes("/api/preview", payload)
            return sent["code"], sent["body"]

        with mock.patch.object(studio, "preview_report_jdbc", return_value={"ok": True, "outputs": {"L": {"pdfBase64": "QQ==", "pageCount": 1}}, "warnings": []}) as m_jdbc:
            code, body = _call_preview({"xml": jrxml, "dataSource": "database", "rowLimit": 25, "lang": "L"})
            self.assertEqual(code, 200)
            self.assertTrue(body["ok"])
            self.assertEqual(body["dataSourceUsed"], "database")
            self.assertEqual(body["fillMode"], "jdbc")
            self.assertEqual(m_jdbc.call_count, 1)

        with mock.patch.object(studio, "preview_report_jdbc", return_value={"ok": False, "status": 503, "error": "ORA-12541: TNS:no listener", "oraCode": 12541}):
            code, body = _call_preview({"xml": jrxml, "dataSource": "database", "lang": "L"})
            self.assertEqual(code, 503)
            self.assertFalse(body["ok"])
            self.assertEqual(body["dataSourceUsed"], "database")
            self.assertEqual(body["oraCode"], 12541)

        with mock.patch.object(studio, "preview_report_jdbc", return_value={"ok": False, "error": "host unreachable"}), \
             mock.patch.object(studio, "generate_sample_data", return_value={"ok": True, "rows": [{"CLCLCD": "S1", "CLCLNL": "Sample"}]}), \
             mock.patch.object(studio, "preview_report", return_value={"ok": True, "outputs": {"L": {"pdfBase64": "QQ=="}}, "warnings": []}):
            code, body = _call_preview({"xml": jrxml, "dataSource": "auto", "lang": "L"})
            self.assertEqual(code, 200)
            self.assertTrue(body["ok"])
            self.assertEqual(body["dataSourceUsed"], "sample")
            self.assertIn("host unreachable", body["dbFallbackError"])
            self.assertTrue(any("fell back to synthetic sample data" in w for w in body["warnings"]))


class GlossaryAndEncodingTests(unittest.TestCase):
    def test_glossary_store_translation_and_csv_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            store = glossary.GlossaryStore(td)
            self.assertEqual(store.get(), {"terms": []})
            saved = store.save([
                {"en": "Clinic", "ar": "عيادة", "source": "user"},
                {"en": "clinic", "ar": "مكرر", "source": "user"},
                {"en": "Department", "ar": "القسم", "source": "catalog"},
                {"en": "", "ar": "ignored"},
            ])
            self.assertEqual(len(saved["terms"]), 2)
            seeded = store.seed_from_catalog([
                {"COLUMN_COMMENTS": "Patient Name", "ARABIC_COMMENT": "اسم المريض"},
                {"COLUMN_COMMENTS": "Clinic", "ARABIC_COMMENT": "should-not-overwrite"},
            ])
            self.assertEqual(len(seeded["terms"]), 3)
            terms = store.get()["terms"]

            self.assertEqual(glossary.resolve_term("Clinic", terms), "عيادة")
            self.assertEqual(glossary.resolve_term("Clinic Department", terms), "عيادة القسم")
            self.assertEqual(glossary.resolve_term("عيادة جاهزة", terms), "عيادة جاهزة")
            self.assertEqual(glossary.resolve_term("Unknown Term", terms), "Unknown Term")

            cfg = {
                "columns": [{"headerEn": "Clinic", "headerAr": ""}, {"headerEn": "Untranslated", "headerAr": "Untranslated"}],
                "groups": [{"labelEn": "Department", "labelAr": "", "countNounEn": "Clinic", "countNounAr": ""}],
                "kpis": [{"kpiLabelEn": "Clinic", "kpiLabelAr": ""}],
                "filters": [{"labelEn": "Department", "labelAr": ""}],
            }
            translated = glossary.translate_config(cfg, terms)
            self.assertEqual(translated["columns"][0]["headerAr"], "عيادة")
            self.assertEqual(translated["groups"][0]["labelAr"], "القسم")
            self.assertEqual(translated["kpis"][0]["kpiLabelAr"], "عيادة")
            self.assertEqual(translated["filters"][0]["labelAr"], "القسم")

            missing = glossary.untranslated_labels(translated)
            self.assertEqual(len(missing), 1)
            self.assertEqual(missing[0]["label"], "Untranslated")

            exported = glossary.export_csv(terms)
            self.assertTrue(exported.startswith("\ufeff"))
            rows, enc = glossary.import_csv_with_encoding(exported.encode("utf-8"), "glossary.csv")
            self.assertEqual(enc, "UTF-8 BOM")
            self.assertEqual(len(rows), 3)
            self.assertEqual(len(glossary.import_csv(exported.lstrip("\ufeff"))), 3)

            ar_win1256 = "en,ar\nClinic,عيادة\n".encode("windows-1256")
            rows_1256, enc_1256 = glossary.import_csv_with_encoding(ar_win1256, "ar.csv")
            self.assertEqual(enc_1256, "cp1256")
            self.assertEqual(rows_1256[0]["ar"], "عيادة")

            with self.assertRaises(ValueError):
                store.save("not-a-list")


class RagRegressionFixTests(unittest.TestCase):
    def test_large_catalog_retains_blueprint_columns_without_lexical_overlap(self):
        # >2000 rows triggers large_catalog=True; Arabic query has zero char overlap with Latin DPDPNL.
        rows = [{"TABLE_NAME": f"FILLER_{i}", "COLUMN_NAME": f"COL_{i}", "DATA_TYPE": "VARCHAR2"} for i in range(2100)]
        rows.extend([
            {"TABLE_NAME": "AHTRNHST", "COLUMN_NAME": "THTTAM", "DATA_TYPE": "NUMBER", "COLUMN_COMMENTS": "Total Amount"},
            {"TABLE_NAME": "TYDEPART", "COLUMN_NAME": "DPDPNL", "DATA_TYPE": "VARCHAR2"},
        ])
        indexed = rag_index.build_catalog_index(rows, {})
        hits = rag_retrieve.retrieve_catalog(
            "إيرادات المرضى حسب القسم",
            indexed,
            pattern_boosts=({"AHTRNHST": 0.34, "TYDEPART": 0.22}, {"THTTAM"}),
        )
        hit_pairs = {(h["table"], h["column"]) for h in hits}
        self.assertIn(("TYDEPART", "DPDPNL"), hit_pairs)
        self.assertIn(("AHTRNHST", "THTTAM"), hit_pairs)

    def test_embed_model_rerank_preserves_blueprint_metadata(self):
        rows = [
            {"TABLE_NAME": "AHTRNHST", "COLUMN_NAME": "THTTAM", "DATA_TYPE": "NUMBER", "COLUMN_COMMENTS": "Total Amount"},
            {"TABLE_NAME": "AHTRNHST", "COLUMN_NAME": "THDATE", "DATA_TYPE": "DATE", "COLUMN_COMMENTS": "Transaction Date"},
            {"TABLE_NAME": "TYDEPART", "COLUMN_NAME": "DPDPNL", "DATA_TYPE": "VARCHAR2", "COLUMN_COMMENTS": "Department Name"},
            {"TABLE_NAME": "TYDEPART", "COLUMN_NAME": "DPDPCD", "DATA_TYPE": "VARCHAR2", "COLUMN_COMMENTS": "Department Code"},
        ]
        with mock.patch("hmis_jrxml_studio.rag.engine.semantic_scores", return_value={("AHTRNHST", "THTTAM"): 0.9, ("TYDEPART", "DPDPNL"): 0.8}):
            state = rag_engine.prepare_rag_state(
                "patient revenue by department summary",
                schema_rows=rows,
                llm_settings={"embed_model": "fake-embed", "url": "http://127.0.0.1:11434/v1"},
            )
        plan = state["plan"]
        self.assertIn("matchedPattern", plan)
        self.assertEqual(plan["matchedPattern"]["id"], "fin_revenue_by_department")
        self.assertTrue(plan.get("standardFilters"))

    def test_arabic_normalized_pattern_boosts_promote_lookup_tables(self):
        from hmis_jrxml_studio.rag.patterns import match_report_pattern, pattern_column_boosts
        avail = {"AMPATACT", "AHTRNHST", "AMPATBIO", "AJDADMIT", "AMNRSSTN", "AMRABMST"}
        p1 = match_report_pattern("المرضى بدون فاتورة نهائية", available_tables=avail)
        self.assertIsNotNone(p1)
        boosts1, _ = pattern_column_boosts(p1, "المرضى بدون فاتورة نهائية")
        self.assertIn("AMPATBIO", boosts1)
        self.assertIn("AHTRNHST", boosts1)
        p2 = match_report_pattern("إشغال الأسرة حسب محطة التمريض", available_tables=avail)
        self.assertIsNotNone(p2)
        boosts2, _ = pattern_column_boosts(p2, "إشغال الأسرة حسب محطة التمريض")
        self.assertIn("AMRABMST", boosts2)
        self.assertIn("AMNRSSTN", boosts2)


if __name__ == "__main__":
    unittest.main()
