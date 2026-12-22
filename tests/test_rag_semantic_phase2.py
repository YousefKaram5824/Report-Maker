import unittest

from hmis_jrxml_studio.rag.plan import build_report_plan
from hmis_jrxml_studio.rag.retrieve import retrieve_catalog
from hmis_jrxml_studio.rag.semantic import enrich_catalog_records
from hmis_jrxml_studio.rag.patterns import match_report_pattern, pattern_column_boosts


class SemanticPhase2Tests(unittest.TestCase):
    def setUp(self):
        self.source_rows = [
            {
                "table": "VISITS",
                "column": "DRNM",
                "type": "VARCHAR2",
                "column_comment_en": "Physician name",
                "column_comment_ar": "اسم الطبيب",
            },
            {
                "table": "VISITS",
                "column": "DPNM",
                "type": "VARCHAR2",
                "column_comment_en": "Department name",
                "column_comment_ar": "اسم القسم",
            },
            {
                "table": "VISITS",
                "column": "NET_AMT",
                "type": "NUMBER",
                "column_comment_en": "Net amount",
                "column_comment_ar": "صافي المبلغ",
            },
            {
                "table": "VISITS",
                "column": "VISIT_DT",
                "type": "DATE",
                "column_comment_en": "Visit date",
                "column_comment_ar": "تاريخ الزيارة",
            },
            {
                "table": "VISITS",
                "column": "HSCD",
                "type": "VARCHAR2",
                "column_comment_en": "Hospital code",
            },
        ]
        self.records = enrich_catalog_records(self.source_rows)

    def test_semantic_aliases_add_explainable_ranking_reason(self):
        matches = retrieve_catalog("physician income", self.records)
        doctor = next(item for item in matches if item["column"] == "DRNM")
        self.assertIn("semantic role match", " ".join(doctor["reasons"]))
        self.assertEqual(doctor["role"], "doctor_name")

    def test_measure_and_date_flags_are_used_for_intent_matching(self):
        matches = retrieve_catalog("total income by visit date", self.records)
        amount = next(item for item in matches if item["column"] == "NET_AMT")
        visit_date = next(item for item in matches if item["column"] == "VISIT_DT")
        self.assertTrue(amount["isMeasure"])
        self.assertTrue(visit_date["isDate"])
        self.assertIn("semantic measure match", " ".join(amount["reasons"]))
        self.assertIn("semantic date match", " ".join(visit_date["reasons"]))

    def test_plan_prefers_semantic_role_and_preserves_arabic_labels(self):
        matches = retrieve_catalog("doctor income by department", self.records)
        plan = build_report_plan("doctor income by department", matches, all_records=self.records)
        doctor_group = next(item for item in plan["groups"] if item["column"] == "DRNM")
        department_group = next(item for item in plan["groups"] if item["column"] == "DPNM")
        self.assertEqual(doctor_group["label_ar"], "اسم الطبيب")
        self.assertEqual(department_group["label_ar"], "اسم القسم")
        doctor_column = next(item for item in plan["columns"] if item["column"] == "DRNM")
        self.assertEqual(doctor_column["header_ar"], "اسم الطبيب")

    def test_missing_arabic_label_is_not_copied_from_english(self):
        rows = [{
            "table": "VISITS",
            "column": "DRNM",
            "type": "VARCHAR2",
            "column_comment_en": "Physician name",
        }]
        records = enrich_catalog_records(rows)
        matches = retrieve_catalog("physician name", records)
        plan = build_report_plan("doctor", matches, all_records=records)
        self.assertTrue(plan["columns"])
        self.assertEqual(plan["columns"][0]["header_ar"], "")
        self.assertTrue(plan["columns"][0].get("needs_translation"))

    def test_semantic_enrichment_remains_additive(self):
        record = next(item for item in self.records if item["column"] == "HSCD")
        self.assertTrue(record["isTenantKey"])
        self.assertEqual(record["table"], "VISITS")
        self.assertEqual(record["column"], "HSCD")
        self.assertEqual(record["column_comment_en"], "Hospital code")

    def test_blueprint_recall_promotes_opaque_department_dimension(self):
        pattern = match_report_pattern("patient revenue by department summary", available_tables={"AHTRNHST", "TYDEPART"})
        boosts = pattern_column_boosts(pattern, "patient revenue by department summary")
        self.assertIn("TYDEPART", boosts[0])
        rows = [
            {"table": "AHTRNHST", "column": "THTTAM", "type": "NUMBER", "column_comment_en": "Total revenue"},
            {"table": "TYDEPART", "column": "DPDPNL", "type": "VARCHAR2", "column_comment_en": "Department name"},
        ]
        matches = retrieve_catalog("patient revenue by department summary", enrich_catalog_records(rows), pattern_boosts=boosts)
        self.assertTrue(any(x["table"] == "TYDEPART" and x["selected"] for x in matches))


if __name__ == "__main__":
    unittest.main()
