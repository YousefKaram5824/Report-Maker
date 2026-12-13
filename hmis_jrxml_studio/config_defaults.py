"""Default and empty JRXML Studio configurations."""

EMPTY_CONFIG = {
    "isEmpty": True,
    "reportName": "",
    "orientation": "Portrait",
    "rowRenderMode": "detail",
    "targetJasperVersion": "auto",
    "rescaleColumnsOnPreset": True,
    "arabicIndicDigits": False,
    "useFragments": False,
    "kpiLayout": "cards",
    "charts": [],
    "titleEn": "",
    "titleAr": "",
    "logoPath": r"C:\HMIS_ORA\IMAGE\QRLOGO.png",
    "showLogo": True,
    "showPrintedBy": True,
    "printedByExpr": '$P{make_as} != null ? $P{make_as} : "System User"',
    "hospitalEnField": "HSHSNL",
    "hospitalArField": "HSHSNA",
    "sortedByEn": "",
    "sortedByAr": "",
    "queryString": "",
    "parameters": [],
    "fields": [],
    "filters": [],
    "groups": [],
    "columns": [],
}

DEFAULT_CONFIG = {
    "reportName": "hmis_dept_doctor_revenue_j",
    "orientation": "Portrait",
    "rowRenderMode": "detail",
    "targetJasperVersion": "auto",
    "rescaleColumnsOnPreset": True,
    "arabicIndicDigits": False,
    "useFragments": False,
    "kpiLayout": "cards",
    "charts": [],
    "titleEn": "Outpatient Clinic Revenue by Department & Doctor",
    "titleAr": "إيرادات العيادات الخارجية حسب القسم والطبيب",
    "logoPath": r"C:\HMIS_ORA\IMAGE\QRLOGO.png",
    "showLogo": True,
    "showPrintedBy": True,
    "printedByExpr": '$P{make_as} != null ? $P{make_as} : "System User"',
    "hospitalEnField": "HSHSNL",
    "hospitalArField": "HSHSNA",
    "sortedByEn": "Department > Doctor > Visit Date",
    "sortedByAr": "القسم > الطبيب > تاريخ الزيارة",
    "queryString": (
        "SELECT H.HSHSNL, H.HSHSNA,\n"
        "       D.DPCD, D.DPNM_L, D.DPNM_A,\n"
        "       DOC.DRCD, DOC.DRNM_L, DOC.DRNM_A,\n"
        "       V.VISIT_NO, V.VISIT_DT, P.PAT_NAME_L, P.PAT_NAME_A,\n"
        "       INS.ICN_NAME_L, INS.ICN_NAME_A,\n"
        "       V.GROSS_AMT, V.PAT_SHARE, V.NET_AMT\n"
        "  FROM HMIS_VISITS V\n"
        "  JOIN HMIS_HOSP H ON H.HSCD = V.HSCD\n"
        "  JOIN HMIS_DEPT D ON D.DPCD = V.DPCD\n"
        "  JOIN HMIS_DOCTORS DOC ON DOC.DRCD = V.DRCD\n"
        "  JOIN HMIS_PATIENTS P ON P.PAT_ID = V.PAT_ID\n"
        "  LEFT JOIN HMIS_INSURANCE INS ON INS.ICN = V.ICN\n"
        " WHERE V.HSCD = $P{hscd}\n"
        "   AND V.VISIT_DT BETWEEN $P{from_date} AND $P{to_date}\n"
        "   AND ($P{dpcd} = '%' OR V.DPCD = $P{dpcd})\n"
        " ORDER BY D.DPCD, DOC.DRCD, V.VISIT_DT"
    ),
    "parameters": [
        {"name": "hscd", "class": "java.lang.String", "defaultValueExpression": '"01"'},
        {"name": "make_as", "class": "java.lang.String", "defaultValueExpression": '"System User"'},
        {
            "name": "from_date",
            "class": "java.util.Date",
            "defaultValueExpression": 'java.sql.Date.valueOf("2026-01-01")',
        },
        {
            "name": "to_date",
            "class": "java.util.Date",
            "defaultValueExpression": 'java.sql.Date.valueOf("2026-12-31")',
        },
        {"name": "dpcd", "class": "java.lang.String", "defaultValueExpression": '"%"'},
        {
            "name": "make_as",
            "class": "java.lang.String",
            "defaultValueExpression": '"System User"',
        },
    ],
    "fields": [
        {"name": "HSHSNL", "class": "java.lang.String"},
        {"name": "HSHSNA", "class": "java.lang.String"},
        {"name": "DPCD", "class": "java.lang.String"},
        {"name": "DPNM_L", "class": "java.lang.String"},
        {"name": "DPNM_A", "class": "java.lang.String"},
        {"name": "DRCD", "class": "java.lang.String"},
        {"name": "DRNM_L", "class": "java.lang.String"},
        {"name": "DRNM_A", "class": "java.lang.String"},
        {"name": "VISIT_NO", "class": "java.lang.String"},
        {"name": "VISIT_DT", "class": "java.sql.Timestamp"},
        {"name": "PAT_NAME_L", "class": "java.lang.String"},
        {"name": "PAT_NAME_A", "class": "java.lang.String"},
        {"name": "ICN_NAME_L", "class": "java.lang.String"},
        {"name": "ICN_NAME_A", "class": "java.lang.String"},
        {"name": "GROSS_AMT", "class": "java.math.BigDecimal"},
        {"name": "PAT_SHARE", "class": "java.math.BigDecimal"},
        {"name": "NET_AMT", "class": "java.math.BigDecimal"},
    ],
    "filters": [
        {
            "parameter": "from_date",
            "labelEn": "From",
            "labelAr": "من تاريخ",
            "exprEn": 'new java.text.SimpleDateFormat("dd/MM/yyyy").format($P{from_date})',
            "exprAr": 'new java.text.SimpleDateFormat("dd/MM/yyyy").format($P{from_date})',
        },
        {
            "parameter": "to_date",
            "labelEn": "To",
            "labelAr": "إلى تاريخ",
            "exprEn": 'new java.text.SimpleDateFormat("dd/MM/yyyy").format($P{to_date})',
            "exprAr": 'new java.text.SimpleDateFormat("dd/MM/yyyy").format($P{to_date})',
        },
        {
            "parameter": "hscd",
            "labelEn": "Hospital",
            "labelAr": "المستشفى",
            "exprEn": "$F{HSHSNL} != null ? $F{HSHSNL} : $P{hscd}",
            "exprAr": "$F{HSHSNA} != null ? $F{HSHSNA} : $P{hscd}",
        },
        {
            "parameter": "dpcd",
            "labelEn": "Department",
            "labelAr": "القسم",
            "exprEn": '"%".equals($P{dpcd}) ? "All" : $F{DPNM_L}',
            "exprAr": '"%".equals($P{dpcd}) ? "الكل" : $F{DPNM_A}',
        },
    ],
    "groups": [
        {
            "name": "GRP_DEPT",
            "codeField": "DPCD",
            "nameFieldEn": "DPNM_L",
            "nameFieldAr": "DPNM_A",
            "parameter": "dpcd",
            "labelEn": "Department",
            "labelAr": "القسم",
            "kpiLabelEn": "Departments",
            "kpiLabelAr": "الأقسام",
            "countNounEn": "visits",
            "countNounAr": "زيارة",
        },
        {
            "name": "GRP_DOCTOR",
            "codeField": "DRCD",
            "nameFieldEn": "DRNM_L",
            "nameFieldAr": "DRNM_A",
            "labelEn": "Doctor",
            "labelAr": "الطبيب",
            "kpiLabelEn": "Doctors",
            "kpiLabelAr": "الأطباء",
            "countNounEn": "visits",
            "countNounAr": "زيارة",
        },
    ],
    "columns": [
        {
            "field": "ROW_NUM",
            "headerEn": "#",
            "headerAr": "#",
            "width": 28,
            "isRowNum": True,
            "format": "number",
        },
        {
            "field": "VISIT_NO",
            "headerEn": "Visit No",
            "headerAr": "رقم الزيارة",
            "width": 62,
            "format": "text",
        },
        {
            "field": "VISIT_DT",
            "headerEn": "Date",
            "headerAr": "التاريخ",
            "width": 64,
            "format": "date",
        },
        {
            "field": "PAT_NAME_L",
            "fieldAr": "PAT_NAME_A",
            "headerEn": "Patient Name",
            "headerAr": "اسم المريض",
            "width": 122,
            "format": "text",
        },
        {
            "field": "ICN_NAME_L",
            "fieldAr": "ICN_NAME_A",
            "headerEn": "Insurance",
            "headerAr": "شركة التأمين",
            "width": 94,
            "format": "text",
        },
        {
            "field": "GROSS_AMT",
            "headerEn": "Gross",
            "headerAr": "الإجمالي",
            "width": 66,
            "isNumeric": True,
            "format": "money",
        },
        {
            "field": "NET_AMT",
            "headerEn": "Net Amount",
            "headerAr": "الصافي",
            "width": 70,
            "isNumeric": True,
            "format": "money",
        },
    ],
}
