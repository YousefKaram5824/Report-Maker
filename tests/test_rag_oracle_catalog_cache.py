import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import hmis_jrxml_studio_5 as app
from hmis_jrxml_studio.rag.catalog_store import (
    catalog_cache_path,
    catalog_payload_to_rows,
    catalog_status,
    load_oracle_catalog,
    load_oracle_relationships,
    oracle_data_type_to_java,
    save_oracle_catalog,
    save_oracle_relationships,
)
from hmis_jrxml_studio.rag.identifiers import normalize_catalog_identifier, sql_identifier
from hmis_jrxml_studio.rag.oracle_catalog import fetch_oracle_catalog


def _sample_rows():
    return [
        {
            "TABLE_NAME": "DOCTORS",
            "COLUMN_NAME": "DRCD",
            "DATA_TYPE": "NUMBER",
            "DATA_PRECISION": "10",
            "DATA_SCALE": "0",
            "NULLABLE": "N",
            "DATA_LENGTH": "22",
            "TABLE_COMMENTS": "Doctors master",
            "COLUMN_COMMENTS": "Doctor code",
        },
        {
            "TABLE_NAME": "DOCTORS",
            "COLUMN_NAME": "DR_AMT",
            "DATA_TYPE": "NUMBER",
            "DATA_PRECISION": "12",
            "DATA_SCALE": "2",
            "NULLABLE": "Y",
            "DATA_LENGTH": "22",
            "TABLE_COMMENTS": "Doctors master",
            "COLUMN_COMMENTS": "Doctor amount",
        },
        {
            "TABLE_NAME": "VISITS",
            "COLUMN_NAME": "VISIT_DT",
            "DATA_TYPE": "DATE",
            "NULLABLE": "N",
            "DATA_LENGTH": "7",
            "TABLE_COMMENTS": "Patient visits",
            "COLUMN_COMMENTS": "Visit date",
        },
    ]


class OracleCatalogCacheTests(unittest.TestCase):
    def test_oracle_data_type_mapping(self):
        self.assertEqual(oracle_data_type_to_java("NUMBER", "10", "0"), "java.lang.Long")
        self.assertEqual(oracle_data_type_to_java("NUMBER", "12", "2"), "java.math.BigDecimal")
        self.assertEqual(oracle_data_type_to_java("DATE"), "java.sql.Timestamp")
        self.assertEqual(oracle_data_type_to_java("TIMESTAMP(6)"), "java.sql.Timestamp")
        self.assertEqual(oracle_data_type_to_java("VARCHAR2"), "java.lang.String")

    def test_save_load_and_status_round_trip(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertFalse(catalog_status(td)["cached"])
            meta = save_oracle_catalog(td, _sample_rows(), jdbc_url="jdbc:oracle:thin:@192.168.1.60:1521:jwebdb")
            self.assertTrue(meta["cached"])
            self.assertEqual(meta["tableCount"], 2)
            self.assertEqual(meta["columnCount"], 3)
            self.assertTrue(catalog_cache_path(td).is_file())

            loaded = load_oracle_catalog(td)
            self.assertEqual(loaded["tableCount"], 2)
            self.assertEqual(loaded["tables"]["DOCTORS"]["columns"][0]["javaClass"], "java.lang.Long")
            self.assertEqual(loaded["tables"]["DOCTORS"]["columns"][1]["javaClass"], "java.math.BigDecimal")
            self.assertEqual(loaded["tables"]["VISITS"]["columns"][0]["javaClass"], "java.sql.Timestamp")

            flat = catalog_payload_to_rows(loaded)
            self.assertEqual(len(flat), 3)
            self.assertEqual({r["TABLE_NAME"] for r in flat}, {"DOCTORS", "VISITS"})
            self.assertTrue(catalog_cache_path(td).name.endswith(".csv"))
            csv_text = catalog_cache_path(td).read_text(encoding="utf-8-sig")
            self.assertTrue(csv_text.startswith("TABLE_NAME,COLUMN_NAME,DATA_TYPE,"))
            self.assertNotIn("password", csv_text.lower())

    def test_catalog_tables_page_prefix_filter_and_table_columns(self):
        rows = _sample_rows() + [
            {"TABLE_NAME": "__EFMigrationsHistory", "COLUMN_NAME": "MigrationId", "DATA_TYPE": "NVARCHAR2"},
            {"TABLE_NAME": "DEPARTMENTS", "COLUMN_NAME": "DPCD", "DATA_TYPE": "VARCHAR2"},
        ]
        with tempfile.TemporaryDirectory() as td:
            save_oracle_catalog(td, rows)
            with patch.object(app, "WORK_DIR_OVERRIDE", td):
                app.invalidate_builtin_catalog_cache()
                try:
                    all_page = app.catalog_tables_page("", page=1, page_size=10)
                    self.assertTrue(all_page["available"])
                    self.assertEqual(all_page["totalTables"], 4)
                    self.assertEqual(all_page["totalColumns"], 5)
                    self.assertEqual(all_page["matchedTables"], 4)
                    self.assertEqual(all_page["format"], "csv")

                    starts_with_d = app.catalog_tables_page("d", page=1, page_size=10)
                    self.assertEqual([t["tableName"] for t in starts_with_d["tables"]], ["DEPARTMENTS", "DOCTORS"])
                    self.assertEqual(starts_with_d["matchMode"], "prefix")

                    star_prefix = app.catalog_tables_page("*d", page=1, page_size=10)
                    self.assertEqual([t["tableName"] for t in star_prefix["tables"]], ["DEPARTMENTS", "DOCTORS"])
                    self.assertEqual(star_prefix["matchMode"], "prefix")

                    ends_with_s = app.catalog_tables_page("TS*", page=1, page_size=10)
                    self.assertEqual([t["tableName"] for t in ends_with_s["tables"]], ["DEPARTMENTS", "VISITS"])
                    self.assertEqual(ends_with_s["matchMode"], "suffix")

                    contains_mig = app.catalog_tables_page("*MIG*", page=1, page_size=10)
                    self.assertEqual([t["tableName"] for t in contains_mig["tables"]], ["__EFMigrationsHistory"])
                    self.assertEqual(contains_mig["matchMode"], "contains")

                    only_stars = app.catalog_tables_page("**", page=1, page_size=10)
                    self.assertEqual(only_stars["matchedTables"], 4)
                    self.assertEqual(only_stars["matchMode"], "all")

                    cols = app.catalog_table_columns("DOCTORS")
                    self.assertTrue(cols["found"])
                    self.assertEqual(cols["columnCount"], 2)
                    self.assertEqual([c["COLUMN_NAME"] for c in cols["columns"]], ["DRCD", "DR_AMT"])

                    ef_cols = app.catalog_table_columns("__EFMigrationsHistory")
                    self.assertTrue(ef_cols["found"])
                    self.assertEqual(ef_cols["columns"][0]["COLUMN_NAME"], "MigrationId")

                    missing = app.catalog_table_columns("DOES_NOT_EXIST")
                    self.assertFalse(missing["found"])
                finally:
                    app.invalidate_builtin_catalog_cache()

    def test_schema_explorer_ui_has_prefix_filter_pagination_and_columns_pane(self):
        html = app.WEB_UI_HTML
        for marker in (
            'id="schemaSearch"',
            'oninput="onSchemaFilterInput()"',
            'id="schemaPageSize"',
            'id="schemaTablesList"',
            'id="schemaColumnsOutput"',
            "/api/catalog/tables",
            "/api/catalog/table-columns",
            "selectSchemaTable",
            'id="ragPinnedDropzone"',
            "pinTableForRag",
            "pinColumnForRag",
            "ragPinDrop",
        ):
            self.assertIn(marker, html)

    def test_scope_schema_rows_to_pins(self):
        rows = _sample_rows()
        scoped, cols = app._scope_schema_rows_to_pins(rows, ["DOCTORS"], [])
        self.assertEqual({r["TABLE_NAME"] for r in scoped}, {"DOCTORS"})
        self.assertEqual(cols, [])

        scoped2, cols2 = app._scope_schema_rows_to_pins(rows, [], [{"table": "VISITS", "column": "VISIT_DT"}])
        self.assertEqual({r["TABLE_NAME"] for r in scoped2}, {"VISITS"})
        self.assertEqual(cols2, [("VISITS", "VISIT_DT")])

        unscoped, cols3 = app._scope_schema_rows_to_pins(rows, [], [])
        self.assertEqual(len(unscoped), len(rows))
        self.assertEqual(cols3, [])

    def test_relationships_csv_round_trip_and_key_references_attached(self):
        with tempfile.TemporaryDirectory() as td:
            save_oracle_catalog(td, _sample_rows())
            saved = save_oracle_relationships(td, [{
                "CONSTRAINT_NAME": "FK_VISITS_DR",
                "TABLE_NAME": "VISITS",
                "COLUMN_NAME": "VISIT_DT",
                "REFERENCED_TABLE": "DOCTORS",
                "REFERENCED_COLUMN": "DRCD",
                "POSITION": "1",
            }])
            self.assertTrue(saved["cached"])
            self.assertEqual(saved["relationshipCount"], 1)
            loaded = load_oracle_relationships(td)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]["REFERENCED_TABLE"], "DOCTORS")
            with patch.object(app, "WORK_DIR_OVERRIDE", td):
                app.invalidate_builtin_catalog_cache()
                try:
                    rows = app.builtin_catalog_rows("", 50)
                    visit_row = next(r for r in rows if r["TABLE_NAME"] == "VISITS" and r["COLUMN_NAME"] == "VISIT_DT")
                    self.assertEqual(visit_row["KEY_REFERENCES"], [{"table": "DOCTORS", "column": "DRCD"}])
                    rels = app.catalog_table_relations("DOCTORS")
                    self.assertEqual(len(rels), 1)
                    self.assertEqual(rels[0]["relatedTable"], "VISITS")
                finally:
                    app.invalidate_builtin_catalog_cache()

    def test_multi_hop_fk_bridge_join_and_related_ui(self):
        from hmis_jrxml_studio.authoring import _draft_plan_sql
        rows = [
            {"TABLE_NAME": "AHTRNHST", "COLUMN_NAME": "THTTAM", "DATA_TYPE": "NUMBER"},
            {"TABLE_NAME": "AHTRNHST", "COLUMN_NAME": "THCHIT", "DATA_TYPE": "VARCHAR2", "KEY_REFERENCES": [{"table": "AMCHARGE", "column": "CHCHIT"}]},
            {"TABLE_NAME": "AMCHARGE", "COLUMN_NAME": "CHCHIT", "DATA_TYPE": "VARCHAR2"},
            {"TABLE_NAME": "AMCHARGE", "COLUMN_NAME": "CHGLCS", "DATA_TYPE": "VARCHAR2", "KEY_REFERENCES": [{"table": "TYDEPART", "column": "DPDPCD"}]},
            {"TABLE_NAME": "TYDEPART", "COLUMN_NAME": "DPDPCD", "DATA_TYPE": "VARCHAR2"},
            {"TABLE_NAME": "TYDEPART", "COLUMN_NAME": "DPDPNL", "DATA_TYPE": "VARCHAR2"},
        ]
        plan = {
            "columns": [
                {"table": "AHTRNHST", "column": "THTTAM", "field": "THTTAM"},
                {"table": "TYDEPART", "column": "DPDPNL", "field": "DPDPNL"},
            ],
            "groups": [],
            "measures": [],
            "filters": [],
        }
        draft = _draft_plan_sql(plan, rows)
        self.assertIn("JOIN AMCHARGE", draft["sql"])
        self.assertIn("JOIN TYDEPART", draft["sql"])
        self.assertTrue(any("bridge join AMCHARGE" in n for n in draft["joinNotes"]))
        self.assertIn('id="schemaRelatedTablesBar"', app.WEB_UI_HTML)

    def test_report_pattern_matching_and_standard_guards(self):
        from hmis_jrxml_studio.rag.patterns import (
            match_report_pattern,
            rewrite_guard_for_aliases,
            split_standard_filters,
        )
        from hmis_jrxml_studio.authoring import _draft_plan_sql

        matched = match_report_pattern(
            "patient revenue by department summary",
            available_tables={"AHTRNHST", "AMCHARGE", "TYDEPART"},
        )
        self.assertIsNotNone(matched)
        self.assertEqual(matched["id"], "fin_revenue_by_department")
        auto_guards, param_guards = split_standard_filters(matched)
        self.assertIn("AHTRNHST.THCNLD IS NULL", auto_guards)
        self.assertTrue(any("$P{from_date}" in g for g in param_guards))
        rewritten = rewrite_guard_for_aliases(
            "AHTRNHST.THCNLD IS NULL",
            {"AHTRNHST": "T1"},
            {"AHTRNHST": {"THCNLD"}},
        )
        self.assertEqual(rewritten, "T1.THCNLD IS NULL")
        # Absent table must not match
        self.assertIsNone(match_report_pattern("patient revenue by department", available_tables={"OTHER"}))

        rows = [
            {"TABLE_NAME": "AHTRNHST", "COLUMN_NAME": "THTTAM", "DATA_TYPE": "NUMBER"},
            {"TABLE_NAME": "AHTRNHST", "COLUMN_NAME": "THCNLD", "DATA_TYPE": "VARCHAR2"},
            {"TABLE_NAME": "AHTRNHST", "COLUMN_NAME": "THTYPE", "DATA_TYPE": "VARCHAR2"},
        ]
        plan = {
            "columns": [{"table": "AHTRNHST", "column": "THTTAM", "field": "THTTAM"}],
            "groups": [],
            "measures": [],
            "filters": [],
            "standardFilters": ["AHTRNHST.THCNLD IS NULL", "AHTRNHST.THTYPE <> 'P'"],
        }
        draft = _draft_plan_sql(plan, rows)
        self.assertIn("T1.THCNLD IS NULL", draft["sql"])
        self.assertIn("T1.THTYPE <> 'P'", draft["sql"])
        self.assertEqual(len(draft["appliedGuards"]), 2)

    def test_pinned_non_adjacent_tables_bridge_via_full_catalog_fk(self):
        full_rows = [
            {
                "TABLE_NAME": "AHTRNHST",
                "COLUMN_NAME": "THTTAM",
                "DATA_TYPE": "NUMBER",
                "TABLE_DOMAIN": "patient_accounting",
            },
            {
                "TABLE_NAME": "AHTRNHST",
                "COLUMN_NAME": "THCHCD",
                "DATA_TYPE": "VARCHAR2",
                "REFERENCED_TABLE": "AMCHARGE",
                "REFERENCED_COLUMN": "CGCHCD",
            },
            {
                "TABLE_NAME": "AMCHARGE",
                "COLUMN_NAME": "CGCHCD",
                "DATA_TYPE": "VARCHAR2",
            },
            {
                "TABLE_NAME": "AMCHARGE",
                "COLUMN_NAME": "CGDPCD",
                "DATA_TYPE": "VARCHAR2",
                "REFERENCED_TABLE": "TYDEPART",
                "REFERENCED_COLUMN": "DPCD",
            },
            {
                "TABLE_NAME": "TYDEPART",
                "COLUMN_NAME": "DPCD",
                "DATA_TYPE": "VARCHAR2",
            },
            {
                "TABLE_NAME": "TYDEPART",
                "COLUMN_NAME": "DPDESC",
                "DATA_TYPE": "VARCHAR2",
                "TABLE_PURPOSE": "Department master table",
                "COLUMN_PURPOSE": "department name description",
            },
        ]
        scoped_rows, _ = app._scope_schema_rows_to_pins(full_rows, pinned_tables=["AHTRNHST", "TYDEPART"])
        result = app.rag_plan_report(
            "patient revenue by department summary",
            {},
            scoped_rows,
            join_schema_rows=full_rows,
        )
        sql = result["plan"]["sql"]
        self.assertIn("JOIN AMCHARGE", sql)
        self.assertIn("JOIN TYDEPART", sql)
        self.assertTrue(any("bridge join AMCHARGE" in note for note in result["plan"].get("joins", [])))

    def test_load_builtin_catalog_prefers_cached_oracle_catalog(self):
        with tempfile.TemporaryDirectory() as td:
            save_oracle_catalog(td, _sample_rows(), jdbc_url="jdbc:oracle:thin:@local")
            with patch.object(app, "WORK_DIR_OVERRIDE", td):
                app.invalidate_builtin_catalog_cache()
                try:
                    catalog = app.load_builtin_catalog()
                    self.assertEqual(catalog["source"], "oracle-user-catalog")
                    self.assertEqual(catalog["tableCount"], 2)
                    rows = app.builtin_catalog_rows("doctor", 50)
                    self.assertTrue(any(r["TABLE_NAME"] == "DOCTORS" and r["COLUMN_NAME"] == "DRCD" for r in rows))
                finally:
                    app.invalidate_builtin_catalog_cache()

    def test_local_db_config_precedence(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "db_config.local.json").write_text(
                json.dumps({
                    "jdbcUrl": "jdbc:oracle:thin:@file-host:1521:sid",
                    "username": "FILE_USER",
                    "password": "file-password",
                    "driverJar": r"C:\ojdbc7.jar",
                    "driverClass": "oracle.jdbc.driver.OracleDriver",
                }),
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"HMIS_DB_PASSWORD": "env-password"}, clear=False):
                args = SimpleNamespace(jdbc_url="", db_user="CLI_USER", driver_jar="", driver_class="", no_auto_db=False)
                cfg = app._load_local_db_config(td, args)
            self.assertEqual(cfg["jdbcUrl"], "jdbc:oracle:thin:@file-host:1521:sid")
            self.assertEqual(cfg["username"], "CLI_USER")
            self.assertEqual(cfg["password"], "env-password")

    def test_startup_fetches_catalog_once_and_skips_refetch_when_cached(self):
        with tempfile.TemporaryDirectory() as td:
            jar = Path(td) / "ojdbc7.jar"
            jar.write_bytes(b"jar")
            (Path(td) / "db_config.local.json").write_text(
                json.dumps({
                    "jdbcUrl": "jdbc:oracle:thin:@db:1521:jwebdb",
                    "username": "HMIS",
                    "password": "secret-value",
                    "driverJar": str(jar),
                    "driverClass": "oracle.jdbc.driver.OracleDriver",
                    "autoConnect": True,
                }),
                encoding="utf-8",
            )
            server = SimpleNamespace(
                work_dir=td,
                server_address=("127.0.0.1", 9000),
                https_enabled=False,
                allow_db_over_lan=False,
                read_only=False,
                jasper_home_override="",
            )
            fetch_calls = []

            def fake_fast_fetch(*args, **kwargs):
                fetch_calls.append(args)
                return {"ok": True, "rows": _sample_rows(), "rowCount": 3, "pageCount": 1, "complete": True}

            with patch.object(app, "WORK_DIR_OVERRIDE", td), \
                 patch.object(app, "query_database", return_value={"ok": True, "columns": ["CONNECTION_TEST"], "rows": [{"CONNECTION_TEST": "1"}]}) as query_mock, \
                 patch.object(app, "_fetch_oracle_catalog_single_session", side_effect=fake_fast_fetch):
                status1 = app._startup_db_connect_and_cache_catalog(server)
                self.assertTrue(status1["connected"])
                self.assertTrue(status1["catalog"]["cached"])
                self.assertEqual(status1["catalog"]["tableCount"], 2)
                self.assertNotIn("secret-value", json.dumps(status1))
                self.assertEqual(len(fetch_calls), 1)

                fetch_calls.clear()
                query_mock.reset_mock()
                status2 = app._startup_db_connect_and_cache_catalog(server)
                self.assertTrue(status2["connected"])
                self.assertTrue(status2["catalog"]["cached"])
                self.assertEqual(len(fetch_calls), 0)
                self.assertEqual(query_mock.call_count, 1)
            app.invalidate_builtin_catalog_cache()

    def test_quoted_mixed_case_and_underscore_identifiers_and_recycle_bin_skip(self):
        self.assertEqual(normalize_catalog_identifier("__EFMigrationsHistory"), "__EFMigrationsHistory")
        self.assertEqual(sql_identifier("__EFMigrationsHistory"), '"__EFMigrationsHistory"')
        self.assertEqual(normalize_catalog_identifier("MigrationId"), "MigrationId")
        self.assertEqual(sql_identifier("MigrationId"), '"MigrationId"')
        self.assertEqual(normalize_catalog_identifier("net_amt"), "NET_AMT")
        self.assertEqual(sql_identifier("net_amt"), "NET_AMT")
        self.assertEqual(normalize_catalog_identifier("BAD; NAME"), "")

        rows = [
            {"TABLE_NAME": "BIN$abc123==$0", "COLUMN_NAME": "ID", "DATA_TYPE": "NUMBER"},
            {"TABLE_NAME": "__EFMigrationsHistory", "COLUMN_NAME": "MigrationId", "DATA_TYPE": "NVARCHAR2"},
            {"TABLE_NAME": "__EFMigrationsHistory", "COLUMN_NAME": "ProductVersion", "DATA_TYPE": "NVARCHAR2"},
        ]
        result = fetch_oracle_catalog(lambda *_: {"ok": True, "rows": rows})
        self.assertTrue(result["ok"], result.get("error"))
        self.assertEqual(result["rowCount"], 2)
        self.assertEqual({r["TABLE_NAME"] for r in result["rows"]}, {"__EFMigrationsHistory"})

    def test_startup_handles_unreachable_db_gracefully(self):
        with tempfile.TemporaryDirectory() as td:
            jar = Path(td) / "ojdbc7.jar"
            jar.write_bytes(b"jar")
            (Path(td) / "db_config.local.json").write_text(
                json.dumps({
                    "jdbcUrl": "jdbc:oracle:thin:@192.168.1.60:1521:jwebdb",
                    "username": "HMIS",
                    "password": "secret-value",
                    "driverJar": str(jar),
                    "driverClass": "oracle.jdbc.driver.OracleDriver",
                    "autoConnect": True,
                }),
                encoding="utf-8",
            )
            server = SimpleNamespace(
                work_dir=td,
                server_address=("127.0.0.1", 9000),
                https_enabled=False,
                allow_db_over_lan=False,
                read_only=False,
                jasper_home_override="",
            )
            with patch.object(app, "query_database", return_value={"ok": False, "error": "host unreachable", "hint": "check LAN"}):
                status = app._startup_db_connect_and_cache_catalog(server)
            self.assertFalse(status["connected"])
            self.assertIn("host unreachable", status["lastError"])
            self.assertNotIn("secret-value", json.dumps(status))

    def test_resolve_credentials_only_uses_session_password_on_loopback(self):
        server = SimpleNamespace(
            db_config={
                "jdbcUrl": "jdbc:oracle:thin:@db:1521:jwebdb",
                "username": "HMIS",
                "password": "secret-value",
                "driverJar": r"C:\ojdbc7.jar",
                "driverClass": "oracle.jdbc.driver.OracleDriver",
            }
        )
        local_creds = app._resolve_db_request_credentials({}, server, local_peer=True)
        remote_creds = app._resolve_db_request_credentials({}, server, local_peer=False)
        self.assertEqual(local_creds["password"], "secret-value")
        self.assertEqual(remote_creds["password"], "")

    def test_catalog_post_persists_and_can_serve_cache(self):
        with tempfile.TemporaryDirectory() as td:
            class Handler:
                client_address = ("127.0.0.1", 9000)
                server = SimpleNamespace(jasper_home_override="", work_dir=td, read_only=False)

                def _send_json(self, payload, status=200):
                    self.response = payload
                    self.status = status

            handler = Handler()
            with patch.object(app, "WORK_DIR_OVERRIDE", td), \
                 patch.object(app, "query_database", return_value={"ok": True, "rows": _sample_rows()}) as query:
                app.StudioRequestHandler._post_compute_routes(
                    handler,
                    "/api/db/catalog",
                    {"jdbcUrl": "jdbc:oracle:thin:@db", "username": "HMIS", "password": "pw", "driverJar": r"C:\ojdbc7.jar"},
                )
                self.assertEqual(handler.status, 200)
                self.assertTrue(handler.response["savedCatalog"]["cached"])
                self.assertEqual(query.call_count, 1)

                app.StudioRequestHandler._post_compute_routes(
                    handler,
                    "/api/db/catalog",
                    {"useCachedIfPresent": True},
                )
                self.assertEqual(handler.status, 200)
                self.assertTrue(handler.response["fromCache"])
                self.assertEqual(handler.response["rowCount"], 3)
                self.assertEqual(query.call_count, 1)
            app.invalidate_builtin_catalog_cache()

    def test_arabic_label_pairs_nl_na_and_english_fallback(self):
        from hmis_jrxml_studio.rag.plan import _arabic_label
        all_records = [
            {"table": "TYDEPART", "column": "DPDPNL", "column_purpose": "Department name (English)"},
            {"table": "TYDEPART", "column": "DPDPNA", "labelAr": "اسم القسم بالعربي"},
        ]
        self.assertEqual(_arabic_label(all_records[0], [], all_records), "اسم القسم بالعربي")
        no_pair = [{"table": "TYDEPART", "column": "DPDPNL", "column_purpose": "Department name (English)"}]
        self.assertEqual(_arabic_label(no_pair[0], [], no_pair), "اسم القسم")

    def test_safe_select_alias_rename_allowed_and_wrong_column_rejected(self):
        from hmis_jrxml_studio.rag.engine import _validate_edited_sql
        draft = {
            "tables": ["TYDEPART", "AHTRNHST"],
            "fields": [
                {"table": "TYDEPART", "column": "DPDPNL", "field": "DPDPNL", "aggregation": ""},
                {"table": "AHTRNHST", "column": "THTTAM", "field": "TOTAL_THTTAM", "aggregation": "sum"},
            ],
        }
        plan = {"groups": [{"table": "TYDEPART", "column": "DPDPNL", "field": "DPDPNL"}], "filters": []}
        renamed_sql = (
            "SELECT T3.DPDPNL AS DEPT_NAME, SUM(T1.THTTAM) AS GROSS_REVENUE "
            "FROM AHTRNHST T1 JOIN TYDEPART T3 ON T1.THDPCD = T3.DPDPCD "
            "GROUP BY T3.DPDPNL"
        )
        ok_sql, err = _validate_edited_sql(
            renamed_sql, dict(draft), plan, [], app.parse_oracle_sql, app.strip_sql_comments_and_literals, None
        )
        self.assertEqual(err, "")
        self.assertEqual(ok_sql, renamed_sql)

        wrong_col_sql = (
            "SELECT T3.DPDPCD AS DEPT_NAME, SUM(T1.THTTAM) AS GROSS_REVENUE "
            "FROM AHTRNHST T1 JOIN TYDEPART T3 ON T1.THDPCD = T3.DPDPCD "
            "GROUP BY T3.DPDPCD"
        )
        bad_sql, bad_err = _validate_edited_sql(
            wrong_col_sql, dict(draft), plan, [], app.parse_oracle_sql, app.strip_sql_comments_and_literals, None
        )
        self.assertIsNone(bad_sql)
        self.assertIn("must match", bad_err)

    def test_blueprint_filter_like_nvl_and_ui_toggle_chips(self):
        from hmis_jrxml_studio.authoring import _draft_plan_sql
        rows = [
            {"TABLE_NAME": "AHTRNHST", "COLUMN_NAME": "THHSCD", "DATA_TYPE": "VARCHAR2"},
            {"TABLE_NAME": "AHTRNHST", "COLUMN_NAME": "THDATE", "DATA_TYPE": "DATE"},
            {"TABLE_NAME": "AHTRNHST", "COLUMN_NAME": "THTTAM", "DATA_TYPE": "NUMBER"},
        ]
        plan = {
            "columns": [{"table": "AHTRNHST", "column": "THTTAM", "field": "THTTAM"}],
            "groups": [],
            "measures": [],
            "filters": [
                {"table": "AHTRNHST", "column": "THHSCD", "operator": "LIKE_NVL", "parameter": "hscd"},
                {"table": "AHTRNHST", "column": "THDATE", "operator": "BETWEEN", "parameter": "from_date", "parameter_to": "to_date"},
            ],
        }
        draft = _draft_plan_sql(plan, rows)
        self.assertIn("T1.THHSCD LIKE NVL($P{hscd}, '%')", draft["sql"])
        self.assertIn("T1.THDATE BETWEEN $P{from_date} AND $P{to_date}", draft["sql"])
        html = app.WEB_UI_HTML
        self.assertIn("ragBlueprintFilters", html)
        self.assertIn("toggleBlueprintFilter", html)

    def test_all_report_patterns_have_bilingual_keywords_and_metadata(self):
        import re
        from hmis_jrxml_studio.rag.patterns import load_report_patterns
        patterns = load_report_patterns()
        self.assertGreaterEqual(len(patterns), 6)
        for pat in patterns:
            self.assertTrue(pat.get("id"), pat)
            self.assertTrue(pat.get("titleEn"), pat)
            self.assertTrue(re.search(r"[\u0600-\u06FF]", str(pat.get("titleAr", ""))), pat.get("id"))
            self.assertTrue(pat.get("baseTable"), pat.get("id"))
            kws = [str(k) for k in pat.get("keywords", []) if str(k).strip()]
            self.assertTrue(any(re.search(r"[A-Za-z]", k) for k in kws), f"Missing EN keyword in {pat.get('id')}")
            self.assertTrue(any(re.search(r"[\u0600-\u06FF]", k) for k in kws), f"Missing AR keyword in {pat.get('id')}")

    def test_catalog_refresh_preserves_annotations_and_audits_relationships(self):
        from hmis_jrxml_studio.rag.catalog_store import audit_oracle_relationships, save_oracle_relationships
        with tempfile.TemporaryDirectory() as td:
            annotated = [
                {
                    "TABLE_NAME": "DOCTORS",
                    "COLUMN_NAME": "DRCD",
                    "DATA_TYPE": "NUMBER",
                    "TABLE_DOMAIN": "hr_medical",
                    "TABLE_PURPOSE": "Curated doctors master",
                    "COLUMN_PURPOSE": "Curated doctor code",
                    "RAG_PRIORITY": "core",
                    "RAG_ENABLED": "Y",
                },
                {
                    "TABLE_NAME": "DEPT",
                    "COLUMN_NAME": "DPCD",
                    "DATA_TYPE": "NUMBER",
                },
            ]
            save_oracle_catalog(td, annotated)
            refreshed = [
                {"TABLE_NAME": "DOCTORS", "COLUMN_NAME": "DRCD", "DATA_TYPE": "NUMBER"},
                {"TABLE_NAME": "DEPT", "COLUMN_NAME": "DPCD", "DATA_TYPE": "NUMBER"},
            ]
            save_oracle_catalog(td, refreshed, preserve_annotations=True)
            reloaded = load_oracle_catalog(td)
            doc_tbl = reloaded["tables"]["DOCTORS"]
            self.assertEqual(doc_tbl["domain"], "hr_medical")
            self.assertEqual(doc_tbl["purpose"], "Curated doctors master")
            self.assertEqual(doc_tbl["priority"], "core")
            self.assertEqual(doc_tbl["columns"][0]["purpose"], "Curated doctor code")

            save_oracle_relationships(td, [
                {"TABLE_NAME": "DOCTORS", "COLUMN_NAME": "DRCD", "REFERENCED_TABLE": "DEPT", "REFERENCED_COLUMN": "DPCD"},
                {"TABLE_NAME": "DOCTORS", "COLUMN_NAME": "DRCD", "REFERENCED_TABLE": "DEPT", "REFERENCED_COLUMN": "DPCD"},
                {"TABLE_NAME": "DOCTORS", "COLUMN_NAME": "MISSING_COL", "REFERENCED_TABLE": "DEPT", "REFERENCED_COLUMN": "DPCD"},
            ])
            report = audit_oracle_relationships(td)
            self.assertEqual(report["total"], 3)
            self.assertEqual(len(report["duplicates"]), 1)
            self.assertEqual(len(report["orphans"]), 1)
            self.assertFalse(report["ok"])

    def test_rag_ui_shows_blueprint_badge_and_grouped_warnings(self):
        html = app.WEB_UI_HTML
        self.assertIn("ragWarningsGrouped", html)
        self.assertIn("Blueprint:", html)


if __name__ == "__main__":
    unittest.main()
