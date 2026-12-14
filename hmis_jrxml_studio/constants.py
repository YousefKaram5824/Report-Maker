"""Shared report-generation constants."""

PALETTE = {
    "TEAL": "#0F6E7A",
    "TEAL_LIGHT": "#CFE8EB",
    "INK": "#111827",
    "MUTED": "#6B7280",
    "GREY": "#E5E7EB",
    "ZEBRA": "#F1F5F9",
    "BORDER": "#CBD5E1",
    "WHITE": "#FFFFFF",
}

FONT_ATTRS = (
    'fontName="DejaVu Sans" pdfFontName="DejaVu Sans" '
    'pdfEncoding="Identity-H" isPdfEmbedded="true"'
)

STYLE_FONT_ATTRS = (
    "fontName='DejaVu Sans' pdfFontName='DejaVu Sans' "
    "pdfEncoding='Identity-H' isPdfEmbedded='true'"
)

EN_EXPR = '"L".equalsIgnoreCase($P{lang})'

AR_EXPR = '!"L".equalsIgnoreCase($P{lang})'

# Two em-spaces (U+2003) + one en-space (U+2002) ≈ 20 pt at 8.5 pt
PAIR_GAP = "\u2003\u2003\u2002"

DATE_SUFFIX_TOKENS = frozenset({"DT", "DATE", "TIME", "TIMESTAMP", "DOB", "DATETIME"})
DATE_TYPE_TOKENS = DATE_SUFFIX_TOKENS | frozenset({"FROM", "TO"})
CODE_SUFFIX_TOKENS = frozenset({"NO", "CD", "CODE", "CODES", "ICN", "MRN"})
AMOUNT_SUFFIX_TOKENS = frozenset(
    {"AMT", "AMOUNT", "PRICE", "COST", "FEE", "BAL", "PCT", "PERCENT", "SHARE", "RATE"}
)
AMOUNT_TOKENS = AMOUNT_SUFFIX_TOKENS | frozenset(
    {"NET", "GROSS", "DISC", "TAX", "PAID", "REVENUE", "CHARGE"}
)
INTEGER_SUFFIX_TOKENS = frozenset(
    {"ID", "QTY", "COUNT", "CNT", "AGE", "DAYS", "SEQ", "NUMBER"}
)
INTEGER_TOKENS = INTEGER_SUFFIX_TOKENS | frozenset({"NUM", "TOTAL"})

MAX_REQUEST_BYTES = 16 * 1024 * 1024
