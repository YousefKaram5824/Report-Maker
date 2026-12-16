import unittest

import hmis_jrxml_studio_5 as studio


class JrxmlTextFieldLabelRecoveryTests(unittest.TestCase):
    def test_literal_text_fields_recover_titles_column_headers_and_user_id_arabic(self):
        xml = '''<jasperReport name="labels" pageWidth="595" pageHeight="842">
  <parameter name="USER_ID" class="java.lang.String"/>
  <field name="USER_ID" class="java.lang.String"/>
  <title><band height="30">
    <textField><reportElement x="0" y="0" width="200" height="15"/><textFieldExpression><![CDATA["Sample User Report"]]></textFieldExpression></textField>
    <textField><reportElement x="0" y="15" width="200" height="15"/><textFieldExpression><![CDATA["تقرير المستخدم"]]></textFieldExpression></textField>
  </band></title>
  <columnHeader><band height="20">
    <textField><reportElement x="0" y="0" width="120" height="20"/><textFieldExpression><![CDATA["User ID"]]></textFieldExpression></textField>
    <textField><reportElement x="0" y="0" width="120" height="20"><printWhenExpression><![CDATA[!"L".equalsIgnoreCase($P{lang})]]></printWhenExpression></reportElement><textFieldExpression><![CDATA["معرّف المستخدم"]]></textFieldExpression></textField>
  </band></columnHeader>
  <detail><band height="20">
    <textField><reportElement x="0" y="0" width="120" height="20"/><textFieldExpression><![CDATA[$F{USER_ID}]]></textFieldExpression></textField>
  </band></detail>
</jasperReport>'''
        parsed = studio.parse_existing_jrxml(xml)
        config = {**studio.copy.deepcopy(studio.EMPTY_CONFIG), **parsed}

        self.assertEqual(parsed["titleEn"], "Sample User Report")
        self.assertEqual(parsed["titleAr"], "تقرير المستخدم")
        self.assertNotIn("English report title could not be recovered", parsed["warnings"])
        self.assertNotIn("Arabic report title could not be recovered", parsed["warnings"])

        column = next(item for item in parsed["columns"] if item["field"] == "USER_ID")
        self.assertEqual(column["headerEn"], "User ID")
        self.assertEqual(column["headerAr"], "معرّف المستخدم")

        user_id_filter = next(item for item in parsed["filters"] if item["parameter"] == "USER_ID")
        self.assertEqual(user_id_filter["labelEn"], "User ID")
        self.assertEqual(user_id_filter["labelAr"], "معرّف المستخدم")
        self.assertNotIn(
            "Filter USER_ID Arabic label could not be recovered", parsed["warnings"]
        )
        self.assertEqual(studio.untranslated_labels(config), [])


    def test_bilingual_twins_merge_by_position_and_keep_row_number_order(self):
        xml = '''<jasperReport name="paired" pageWidth="842" pageHeight="595">
  <field name="REPORT_COUNT" class="java.lang.Integer"/>
  <field name="BILL_NO" class="java.lang.String"/>
  <field name="PBPTNL" class="java.lang.String"/>
  <field name="PBPTNA" class="java.lang.String"/>
  <field name="NATIONALITY_ENG" class="java.lang.String"/>
  <field name="NATIONALITY_AR" class="java.lang.String"/>
  <columnHeader><band height="20">
    <staticText><reportElement x="0" y="0" width="20" height="20"/><text><![CDATA[#]]></text></staticText>
  </band></columnHeader>
  <detail><band height="20">
    <textField><reportElement x="0" y="0" width="20" height="20"/><textFieldExpression><![CDATA[$V{REPORT_COUNT}]]></textFieldExpression></textField>
    <textField><reportElement x="20" y="0" width="60" height="20"/><textFieldExpression><![CDATA[$F{BILL_NO}]]></textFieldExpression></textField>
    <textField><reportElement x="80" y="0" width="108" height="20"><printWhenExpression><![CDATA["L".equalsIgnoreCase($P{lang})]]></printWhenExpression></reportElement><textFieldExpression><![CDATA[$F{PBPTNL}]]></textFieldExpression></textField>
    <textField><reportElement x="80" y="0" width="108" height="20"><printWhenExpression><![CDATA[!"L".equalsIgnoreCase($P{lang})]]></printWhenExpression></reportElement><textFieldExpression><![CDATA[$F{PBPTNA}]]></textFieldExpression></textField>
    <textField><reportElement x="188" y="0" width="66" height="20"><printWhenExpression><![CDATA["L".equalsIgnoreCase($P{lang})]]></printWhenExpression></reportElement><textFieldExpression><![CDATA[$F{NATIONALITY_ENG}]]></textFieldExpression></textField>
    <textField><reportElement x="188" y="0" width="66" height="20"><printWhenExpression><![CDATA[!"L".equalsIgnoreCase($P{lang})]]></printWhenExpression></reportElement><textFieldExpression><![CDATA[$F{NATIONALITY_AR}]]></textFieldExpression></textField>
  </band></detail>
</jasperReport>'''
        parsed = studio.parse_existing_jrxml(xml)
        columns = parsed["columns"]

        self.assertEqual([column["field"] for column in columns], ["REPORT_COUNT", "BILL_NO", "PBPTNL", "NATIONALITY_ENG"])
        patient = next(column for column in columns if column["field"] == "PBPTNL")
        nationality = next(column for column in columns if column["field"] == "NATIONALITY_ENG")
        self.assertEqual(patient["fieldAr"], "PBPTNA")
        self.assertEqual(nationality["fieldAr"], "NATIONALITY_AR")
        self.assertEqual(sum(bool(column.get("isRowNum")) for column in columns), 1)
        self.assertEqual(columns[0]["headerEn"], "#")
        self.assertEqual(columns[0]["headerAr"], "#")
        self.assertEqual(studio.untranslated_labels({"columns": [{"headerAr": "#"}]}), [])
        self.assertEqual(
            studio.untranslated_labels({"columns": [{"headerAr": "Nationality"}]}),
            [{"section": "columns", "label": "Nationality", "code": "AR_LABEL_NOT_TRANSLATED", "severity": "warning"}],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
