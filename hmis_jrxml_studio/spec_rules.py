"""Built-in audit-rule defaults and reserved Jasper names."""

DEFAULT_SPEC_RULES = [
    {
        "id": "XML_WELL_FORMED",
        "title": "Well-Formed XML Schema",
        "severity": "error",
        "check": "xml_well_formed",
        "params": {},
        "fix": None,
    },
    {
        "id": "UUID_UNIQUE",
        "title": "Unique Element UUIDs",
        "severity": "error",
        "check": "uuid_unique",
        "params": {},
        "fix": None,
    },
    {
        "id": "LOWERCASE_PARAMS",
        "title": "Lowercase Parameters (lang, hscd)",
        "severity": "error",
        "check": "lowercase_params",
        "params": {},
        "fix": "lowercase_lang_hscd",
    },
    {
        "id": "FONT_DEJAVU",
        "title": "DejaVu Sans Identity-H Embedded Font",
        "severity": "error",
        "check": "font_all_dejavu",
        "params": {},
        "fix": "force_dejavu",
    },
    {
        "id": "ARABIC_NOT_ITALIC",
        "title": "Zero Italic on Arabic Text (No Square Glyphs)",
        "severity": "error",
        "check": "arabic_not_italic",
        "params": {},
        "fix": "strip_arabic_italic",
    },
    {
        "id": "NODATA_PRESENT",
        "title": "Mandatory <noData> Section",
        "severity": "error",
        "check": "nodata_present",
        "params": {},
        "fix": "add_nodata",
    },
    {
        "id": "DECLARED_FIELDS",
        "title": "Declared Field References",
        "severity": "error",
        "check": "declared_references_fields",
        "params": {},
        "fix": "declare_references",
    },
    {
        "id": "DECLARED_PARAMS",
        "title": "Declared Parameter References",
        "severity": "error",
        "check": "declared_references_params",
        "params": {},
        "fix": "declare_references",
    },
]

BUILTIN_PARAMETER_NAMES = {
    "REPORT_PARAMETERS_MAP",
    "REPORT_CONNECTION",
    "REPORT_DATA_SOURCE",
    "REPORT_SCRIPTLET",
    "REPORT_LOCALE",
    "REPORT_RESOURCE_BUNDLE",
    "REPORT_TIME_ZONE",
    "REPORT_VIRTUALIZER",
    "REPORT_CLASS_LOADER",
    "REPORT_URL_HANDLER_FACTORY",
    "REPORT_FORMAT_FACTORY",
    "REPORT_MAX_COUNT",
    "REPORT_TEMPLATES",
    "IS_IGNORE_PAGINATION",
    "SORT_FIELDS",
    "FILTER",
}

# ROW_NUM remains a built-in exemption for compatibility; generated expressions
# currently use V_GRP_ROW_NUM or REPORT_COUNT and do not declare $F{ROW_NUM}.
BUILTIN_FIELD_NAMES = {
    "REPORT_COUNT",
    "PAGE_NUMBER",
    "COLUMN_NUMBER",
    "MASTER_CURRENT_PAGE",
    "ROW_NUM",
}
