import unittest
import os

from hmis_jrxml_studio.db_diagnostics import (
    _query_helper_classpath,
    parse_thin_url,
    classify_helper_error,
    tcp_preflight,
)


class DbDiagnosticsTests(unittest.TestCase):
    def test_helper_classpath_keeps_driver_jar_path_with_spaces(self):
        helper_dir = r"C:\Users\Administrator\AppData\Local\Temp\query helper"
        driver_jar = r"C:\Users\Administrator\Documents\ojdbc7 (1).jar"
        classpath = _query_helper_classpath(helper_dir, driver_jar)
        self.assertEqual(classpath, helper_dir + os.pathsep + driver_jar)
        self.assertIn(driver_jar, classpath)

    def test_parse_urls(self):
        self.assertEqual(parse_thin_url("jdbc:oracle:thin:@192.168.1.60:1521:jwebdb"), {"host": "192.168.1.60", "port": 1521, "style": "sid"})
        self.assertEqual(parse_thin_url("jdbc:oracle:thin:@//dbhost:1522/JWEB")["style"], "service-name")
        self.assertEqual(parse_thin_url("jdbc:oracle:thin:@dbhost/JWEB")["port"], 1521)
        d = "jdbc:oracle:thin:@(DESCRIPTION=(ADDRESS=(PROTOCOL=TCP)(HOST=10.0.0.5)(PORT=1530))(CONNECT_DATA=(SID=x)))"
        self.assertEqual(parse_thin_url(d), {"host": "10.0.0.5", "port": 1530, "style": "tns-descriptor"})
        self.assertEqual(parse_thin_url("jdbc:mysql://x"), {})

    def test_classify_and_scrub_password(self):
        err = "QueryHelper failed (java.sql.SQLException) sqlcode=1017 sqlstate=72000 message=ORA-01017: invalid username/password pw123"
        info = classify_helper_error(err, "pw123")
        self.assertEqual(info["oraCode"], 1017)
        self.assertNotIn("pw123", info["detail"])
        self.assertIn("hint", info)
        self.assertEqual(classify_helper_error("QueryHelper failed (java.lang.ClassNotFoundException) message=x.Y")["meaning"], "The JDBC driver class was not found.")

    def test_preflight_unresolvable_or_unparsable(self):
        self.assertTrue(tcp_preflight("jdbc:oracle:thin:@(weird)")["skipped"])
        self.assertFalse(tcp_preflight("jdbc:oracle:thin:@no-such-host.invalid:1521:x", 1)["ok"])


if __name__ == "__main__":
    unittest.main()
