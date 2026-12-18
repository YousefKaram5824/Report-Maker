import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import hmis_jrxml_studio_5 as app
from hmis_jrxml_studio.authoring import draft_sql_for_plan
from hmis_jrxml_studio.rag.index import build_catalog_index

from hmis_jrxml_studio.rag.oracle_catalog import (
    MAX_ORACLE_CATALOG_ROWS,
    ORACLE_CATALOG_PAGE_SIZE,
    fetch_oracle_catalog,
    oracle_catalog_page_query,
)


def metadata_row(index):
    return {
        "TABLE_NAME": "TABLE_%05d" % (index // 3),
        "COLUMN_NAME": "COL_%05d" % index,
        "DATA_TYPE": "NUMBER",
        "COLUMN_ID": str(index % 3 + 1),
        "NULLABLE": "Y",
        "DATA_LENGTH": "22",
        "DATA_PRECISION": "10",
        "DATA_SCALE": "2",
        "TABLE_COMMENTS": "Table comment",
        "COLUMN_COMMENTS": "Column comment",
    }


class OracleCatalogPaginationTests(unittest.TestCase):
    def test_page_query_uses_analytic_paging_and_typed_binds(self):
        sql, binds, size = oracle_catalog_page_query(400, 200)
        self.assertIn("ROW_NUMBER() OVER (ORDER BY c.TABLE_NAME, c.COLUMN_ID)", sql)
        self.assertIn("USER_TAB_COLUMNS", sql)
        self.assertIn("USER_TAB_COMMENTS", sql)
        self.assertIn("USER_COL_COMMENTS", sql)
        self.assertIn("RN > $P{catalog_start}", sql)
        self.assertNotIn("OFFSET", sql.upper())
        self.assertEqual(size, 200)
        self.assertEqual(binds["catalog_start"], {"class": "java.lang.Long", "value": "400"})
        self.assertEqual(binds["catalog_end"], {"class": "java.lang.Long", "value": "600"})
        prepared, ordered, error = app._prepare_jdbc_query(sql, binds)
        self.assertIsNone(error)
        self.assertEqual(prepared.count("?"), 2)
        self.assertEqual([item["type"] for item in ordered], ["java.lang.Long", "java.lang.Long"])

    def test_empty_schema_is_complete(self):
        calls = []
        result = fetch_oracle_catalog(lambda offset, size, sql, binds: calls.append((offset, size)) or {"ok": True, "rows": []})
        self.assertEqual(result["rows"], [])
        self.assertEqual(result["rowCount"], 0)
        self.assertEqual(result["pageCount"], 1)
        self.assertEqual(calls, [(0, 200)])

    def test_one_short_page_returns_normalized_catalog_records(self):
        source = metadata_row(0)
        result = fetch_oracle_catalog(lambda *_: {"ok": True, "rows": [source]})
        self.assertTrue(result["complete"])
        self.assertEqual(result["rowCount"], 1)
        record = result["rows"][0]
        self.assertEqual(record["TABLE_NAME"], "TABLE_00000")
        self.assertEqual(record["DATA_TYPE"], "NUMBER")
        self.assertEqual(record["COLUMN_COMMENTS"], "Column comment")
        self.assertEqual(record["SOURCE"], "oracle-user-catalog")

    def test_exact_page_boundary_probes_for_an_empty_following_page(self):
        page = [metadata_row(i) for i in range(ORACLE_CATALOG_PAGE_SIZE)]
        calls = []

        def read_page(offset, size, _sql, _binds):
            calls.append((offset, size))
            return {"ok": True, "rows": page if offset == 0 else []}

        result = fetch_oracle_catalog(read_page)
        self.assertEqual(result["rowCount"], 200)
        self.assertEqual(result["pageCount"], 2)
        self.assertEqual(calls, [(0, 200), (200, 200)])

    def test_201_rows_are_collected_across_two_pages(self):
        all_rows = [metadata_row(i) for i in range(201)]
        calls = []

        def read_page(offset, size, _sql, _binds):
            calls.append((offset, size))
            return {"ok": True, "rows": all_rows[offset:offset + size]}

        result = fetch_oracle_catalog(read_page)
        self.assertTrue(result["ok"])
        self.assertEqual(result["rowCount"], 201)
        self.assertEqual(result["pageCount"], 2)
        self.assertEqual(calls, [(0, 200), (200, 200)])

    def test_user_schema_size_of_44779_columns_fits_default_bounds(self):
        total = 44779
        calls = []

        def read_page(offset, size, _sql, _binds):
            calls.append(offset)
            return {"ok": True, "rows": [metadata_row(i) for i in range(offset, min(total, offset + size))]}

        result = fetch_oracle_catalog(read_page)
        self.assertTrue(result["ok"], result.get("error"))
        self.assertEqual(result["rowCount"], total)
        self.assertEqual(result["pageCount"], 224)
        self.assertEqual(calls[-1], 44600)

    def test_exact_safety_limit_is_complete_after_overflow_probe(self):
        all_rows = [metadata_row(i) for i in range(3)]
        calls = []

        def read_page(offset, size, _sql, _binds):
            calls.append((offset, size))
            return {"ok": True, "rows": all_rows[offset:offset + size]}

        result = fetch_oracle_catalog(read_page, page_size=2, max_rows=3)
        self.assertTrue(result["ok"])
        self.assertEqual(result["rowCount"], 3)
        self.assertEqual(calls, [(0, 2), (2, 1), (3, 1)])

    def test_schema_over_safety_limit_fails_without_returning_partial_rows(self):
        all_rows = [metadata_row(i) for i in range(4)]

        def read_page(offset, size, _sql, _binds):
            return {"ok": True, "rows": all_rows[offset:offset + size]}

        result = fetch_oracle_catalog(read_page, page_size=2, max_rows=3)
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 413)
        self.assertNotIn("rows", result)
        self.assertIn("no partial catalog", result["error"])

    def test_page_failure_does_not_return_partial_metadata(self):
        calls = 0

        def read_page(offset, _size, _sql, _binds):
            nonlocal calls
            calls += 1
            if offset:
                return {"ok": False, "error": "connection lost", "status": 503}
            return {"ok": True, "rows": [metadata_row(i) for i in range(200)]}

        result = fetch_oracle_catalog(read_page)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "connection lost")
        self.assertNotIn("rows", result)
        self.assertEqual(calls, 2)

    def test_invalid_identifier_page_is_rejected_atomically(self):
        result = fetch_oracle_catalog(lambda *_: {"ok": True, "rows": [{"TABLE_NAME": "BAD; NAME", "COLUMN_NAME": "COL"}]})
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 422)
        self.assertIn("table='BAD; NAME' column='COL'", result["error"])
        self.assertNotIn("rows", result)

    def test_quoted_space_column_is_imported_indexed_and_quoted_in_sql(self):
        result = fetch_oracle_catalog(lambda *_: {"ok": True, "rows": [{"TABLE_NAME": "GYNEX", "COLUMN_NAME": "DOUGLAS POUCH", "DATA_TYPE": "VARCHAR2"}]})
        self.assertTrue(result["ok"])
        records = build_catalog_index(result["rows"])
        self.assertTrue(any(x["table"] == "GYNEX" and x["column"] == "DOUGLAS POUCH" for x in records))
        plan = {"columns": [{"table": "GYNEX", "column": "DOUGLAS POUCH", "field": "DOUGLAS POUCH"}], "groups": [], "measures": [], "filters": []}
        draft = draft_sql_for_plan(plan, result["rows"])
        self.assertIn('T1."DOUGLAS POUCH" AS DOUGLAS_POUCH', draft["sql"])
        self.assertIn("FROM GYNEX T1", draft["sql"])

    def test_metadata_payload_limit_is_enforced(self):
        result = fetch_oracle_catalog(
            lambda *_: {"ok": True, "rows": [metadata_row(0)]}, max_bytes=1
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 413)
        self.assertNotIn("rows", result)

    def test_default_safety_cap_is_explicit(self):
        self.assertEqual(MAX_ORACLE_CATALOG_ROWS, 60000)

    def test_catalog_route_uses_generated_read_only_query_and_does_not_echo_password(self):
        class Handler:
            client_address = ("127.0.0.1", 8765)
            server = SimpleNamespace(jasper_home_override="")

            def _send_json(self, payload, status=200):
                self.response = payload
                self.status = status

        handler = Handler()
        payload = {
            "jdbcUrl": "jdbc:oracle:thin:@local-test",
            "username": "HMIS",
            "password": "do-not-return-this",
            "driverJar": "C:\\ojdbc7.jar",
            "driverClass": "oracle.jdbc.driver.OracleDriver",
        }
        with patch.object(app, "query_database", return_value={"ok": True, "rows": [metadata_row(0)]}) as query:
            handled = app.StudioRequestHandler._post_compute_routes(handler, "/api/db/catalog", payload)
        self.assertTrue(handled)
        self.assertEqual(handler.status, 200)
        self.assertTrue(handler.response["complete"])
        self.assertEqual(handler.response["rowCount"], 1)
        self.assertNotIn(payload["password"], repr(handler.response))
        query.assert_called_once()
        args, kwargs = query.call_args
        self.assertEqual(args[0], "sample-rows")
        self.assertIn("USER_TAB_COLUMNS", args[4])
        self.assertIn("USER_COL_COMMENTS", args[4])
        self.assertEqual(args[9]["catalog_start"]["value"], "0")
        self.assertEqual(args[9]["catalog_end"]["value"], "200")
        self.assertTrue(kwargs["allow_external_driver_jar"])

    def test_catalog_endpoint_retains_non_loopback_database_security_gate(self):
        class Server:
            server_address = ("10.0.0.8", 8765)
            server_port = 8765
            access_token = ""
            allow_db_over_lan = False
            https_enabled = False
            read_only = False
            rate_limiter = None

        class Handler(app.StudioRequestHandler):
            def __init__(self):
                self.server = Server()
                self.path = "/api/db/catalog"
                self.command = "POST"
                self.client_address = ("10.0.0.8", 43210)
                self.status = None
                self.headers_out = {}
                self.wfile = io.BytesIO()
                body = json.dumps({"jdbcUrl": "jdbc:oracle:thin:@local", "password": "not-logged"}).encode()
                self.rfile = io.BytesIO(body)
                self.headers = {"Host": "10.0.0.8:8765", "Content-Type": "application/json", "Content-Length": str(len(body))}

            def send_response(self, status):
                self.status = status

            def send_header(self, key, value):
                self.headers_out[key] = value

            def end_headers(self):
                pass

        handler = Handler()
        with patch.object(app, "request_allowed", return_value=True), patch.object(app, "query_database") as query:
            handler.do_POST()
        self.assertEqual(handler.status, 403)
        self.assertEqual(json.loads(handler.wfile.getvalue().decode())["ok"], False)
        query.assert_not_called()

    def test_catalog_endpoint_is_blocked_in_read_only_mode(self):
        handler = SimpleNamespace(server=SimpleNamespace(read_only=True))
        self.assertTrue(app.StudioRequestHandler._read_only_blocked(handler, "/api/db/catalog"))


if __name__ == "__main__":
    unittest.main()
