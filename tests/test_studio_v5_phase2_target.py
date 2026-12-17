import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

APP_PATH = Path(__file__).resolve().parents[1] / "hmis_jrxml_studio_5.py"
spec = importlib.util.spec_from_file_location("hmis_jrxml_studio_5_target", APP_PATH)
APP = importlib.util.module_from_spec(spec)
spec.loader.exec_module(APP)


class JasperTargetTests(unittest.TestCase):
    def canonical(self, xml):
        return re.sub(r'uuid="[^"]+"', 'uuid="UUID"', xml)

    def test_target_table_is_internally_consistent(self):
        required = {"family", "label", "verified", "parser", "accepts_legacy_jrxml", "adjustments", "compatibility"}
        self.assertIn("auto", APP.JASPER_TARGETS)
        for name, profile in APP.JASPER_TARGETS.items():
            self.assertTrue(required.issubset(profile), name)
            self.assertIsInstance(profile["adjustments"], list)
            self.assertIsInstance(profile["compatibility"], list)
            for item in profile["compatibility"]:
                self.assertIn(item["status"], {"verified", "unverified"})
                self.assertIn(item["severity"], {"warning", "info", "error"})
                self.assertTrue(item["message"])

    def test_auto_preserves_previous_output_and_has_no_target_comment(self):
        cfg = APP.copy.deepcopy(APP.DEFAULT_CONFIG)
        first = APP.build_jrxml(cfg)
        cfg["targetJasperVersion"] = "auto"
        second = APP.build_jrxml(cfg)
        self.assertEqual(self.canonical(first), self.canonical(second))
        self.assertNotIn("JasperReports target", first)
        self.assertEqual(APP.target_jasper_adjustments(cfg)["warnings"], [])

    def test_group_count_collision_is_removed_only_from_compile_copy(self):
        xml = APP.build_jrxml(APP.copy.deepcopy(APP.DEFAULT_CONFIG))
        self.assertEqual(self.canonical(xml), self.canonical(APP.build_jrxml(APP.copy.deepcopy(APP.DEFAULT_CONFIG))))
        self.assertIn('<variable name="GRP_DEPT_COUNT"', xml)
        self.assertIn('<variable name="GRP_DOCTOR_COUNT"', xml)
        self.assertIn('$V{GRP_DEPT_COUNT}', xml)
        self.assertIn('$V{GRP_DOCTOR_COUNT}', xml)

        compile_xml = APP._jrxml_for_runtime_compile(xml)
        root = APP._xml_root(compile_xml)

        self.assertIsNone(root.find('./variable[@name="GRP_DEPT_COUNT"]'))
        self.assertIsNone(root.find('./variable[@name="GRP_DOCTOR_COUNT"]'))
        self.assertIn('<group name="GRP_DEPT"', compile_xml)
        self.assertIn('<group name="GRP_DOCTOR"', compile_xml)
        self.assertIn('$V{GRP_DEPT_COUNT}', compile_xml)
        self.assertIn('$V{GRP_DOCTOR_COUNT}', compile_xml)
        self.assertIn('<variable name="V_GRP_ROW_NUM"', compile_xml)
        self.assertEqual(APP._jrxml_for_runtime_compile(compile_xml), compile_xml)

    def test_six_target_is_explicit_and_verified_for_legacy_format(self):
        cfg = APP.copy.deepcopy(APP.DEFAULT_CONFIG)
        cfg["targetJasperVersion"] = "6.20.6"
        xml = APP.build_jrxml(cfg)
        self.assertIn("JasperReports target 6.20.6", xml)
        audit = APP.audit_jrxml(xml, target_jasper_version="6.20.6")
        check = next(x for x in audit["checks"] if x["name"] == "target_compat")
        self.assertFalse(check["passed"])
        self.assertEqual(check["severity"], "warning")
        self.assertEqual(check["target"], "6.20.6")
        self.assertIn("unverified", check["detail"])
        self.assertGreaterEqual(audit["warnings"], 1)

    def test_seven_target_warns_without_silent_rewrite(self):
        cfg = APP.copy.deepcopy(APP.DEFAULT_CONFIG)
        cfg["targetJasperVersion"] = "7.x"
        xml = APP.build_jrxml(cfg)
        self.assertIn("cannot load", xml)
        self.assertIn("<queryString>", xml)
        audit = APP.audit_jrxml(xml, target_jasper_version="7.x")
        check = next(x for x in audit["checks"] if x["name"] == "target_compat")
        self.assertFalse(check["passed"])
        self.assertTrue(any(i["construct"] == "legacy_jrxml_format" and i["status"] == "verified" for i in check["issues"]))
        self.assertEqual(check["severity"], "warning")
        self.assertGreaterEqual(audit["warnings"], 1)
        self.assertEqual(
            audit["errors"],
            sum(1 for item in audit["checks"] if not item.get("passed") and item.get("severity", "error") == "error"),
        )
        self.assertEqual(audit["passed"], audit["errors"] == 0)

    def test_aliases_and_invalid_target(self):
        self.assertEqual(APP.normalize_target_jasper_version("7"), "7.x")
        self.assertEqual(APP.normalize_target_jasper_version("6.20"), "6.20.6")
        with self.assertRaises(ValueError):
            APP.normalize_target_jasper_version("5.x")

    def test_section5_jasper_home_resolution_is_contained(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            self.assertTrue(APP.is_allowed_jasper_home(str(root / "nested" / ".."), [str(root)]))
            self.assertFalse(APP.is_allowed_jasper_home(str(root.parent / (root.name + "-outside")), [str(root)]))

    def test_section5_help_uses_current_application(self):
        result = subprocess.run([sys.executable, str(APP_PATH), "--help"], capture_output=True, text=True, check=True)
        self.assertIn("--work-dir", result.stdout)
        self.assertNotIn("Phase 1 Quality Gates", APP_PATH.read_text(encoding="utf-8").split("\n", 4)[2])

    def test_verify_jdk_requires_java_and_working_javac(self):
        with tempfile.TemporaryDirectory() as td:
            jdk = Path(td) / "jdk"
            bin_dir = jdk / "bin"
            bin_dir.mkdir(parents=True)
            suffix = ".exe" if sys.platform == "win32" else ""
            java_exe = bin_dir / ("java" + suffix)
            javac_exe = bin_dir / ("javac" + suffix)
            java_exe.touch()
            javac_exe.touch()
            with mock.patch.object(
                APP.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)
            ) as run:
                self.assertEqual(
                    APP._verify_jdk_dir(jdk), (str(java_exe), str(javac_exe))
                )
                run.assert_called_once()
            javac_exe.unlink()
            self.assertIsNone(APP._verify_jdk_dir(jdk))

    def test_find_ireport_home_collects_nested_runtime_jars(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "iReport-5.6.0"
            ext = home / "ireport" / "modules" / "ext"
            ext.mkdir(parents=True)
            (ext / "jasperreports-5.6.0.jar").touch()
            (ext / "commons-logging.jar").touch()
            result = APP.find_ireport_home(str(home))
            self.assertEqual(result["jasper_home"], str(home.resolve()))
            self.assertEqual(len(result["jars"]), 2)
            self.assertIn(os.pathsep, result["classpath"])

    def test_windows_classpath_compacts_large_folders_without_adding_filtered_jars(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dependencies = root / "dependencies"
            jasper = root / "jasper"
            dependencies.mkdir()
            jasper.mkdir()
            jars = []
            for index in range(1200):
                jar = dependencies / ("dependency-%04d.jar" % index)
                jar.touch()
                jars.append(str(jar))
            kept_jasper = jasper / "jasperreports-5.6.0.jar"
            ignored_jasper = jasper / "jasperreports-4.7.0.jar"
            kept_jasper.touch()
            ignored_jasper.touch()
            jars.append(str(kept_jasper))

            result = APP._build_jasper_classpath(jars, force_windows=True)

            self.assertIn(str(dependencies.resolve() / "*"), result)
            self.assertIn(str(kept_jasper.resolve()), result)
            self.assertNotIn(str(ignored_jasper.resolve()), result)
            self.assertNotIn(str(jasper.resolve() / "*"), result)
            self.assertLess(len(result), len(os.pathsep.join(jars)))

    def test_auto_configure_sets_jdk_and_detected_jasper_home(self):
        with tempfile.TemporaryDirectory() as td:
            jdk_home = Path(td) / "jdk8"
            jasper_home = Path(td) / "iReport-5.6.0"
            jdk_info = {"jdk_home": str(jdk_home), "java": "java", "javac": "javac"}
            ireport_info = {"jasper_home": str(jasper_home), "jars": ["jasperreports.jar"], "classpath": "jasperreports.jar"}
            with mock.patch.dict(
                APP.os.environ,
                {"PATH": "old-path", "JAVA_HOME": "", "JASPER_HOME": ""},
                clear=False,
            ), mock.patch.object(APP, "find_jdk8", return_value=jdk_info), mock.patch.object(
                APP, "find_ireport_home", return_value=ireport_info
            ), mock.patch("builtins.print"):
                result = APP.auto_configure_jasper_environment()
                self.assertEqual(result["jdk"], jdk_info)
                self.assertEqual(result["ireport"], ireport_info)
                self.assertEqual(APP.os.environ["JAVA_HOME"], str(jdk_home))
                self.assertEqual(APP.os.environ["JASPER_HOME"], str(jasper_home))
                self.assertEqual(
                    APP.os.environ["PATH"].split(os.pathsep)[0],
                    str(jdk_home / "bin"),
                )

    def test_main_configures_runtime_before_web_server(self):
        events = []

        class FakeServer:
            def __init__(self, address, handler):
                events.append("server-created")
                self.server_address = address

            def serve_forever(self):
                raise KeyboardInterrupt

            def server_close(self):
                events.append("server-closed")

        def configure(home):
            events.append(("configured", home))
            return {"ireport": None}

        with mock.patch.object(
            APP.sys, "argv", [str(APP_PATH), "--no-browser"]
        ), mock.patch.object(
            APP, "auto_configure_jasper_environment", side_effect=configure
        ), mock.patch.object(
            APP, "ThreadingHTTPServer", FakeServer
        ), mock.patch("builtins.print"):
            APP.main()

        self.assertEqual(events[0], ("configured", None))
        self.assertEqual(events[1], "server-created")
        self.assertEqual(events[2], "server-closed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
