"""JasperReports target profiles and compatibility helpers."""

import copy

# Version-target facts are deliberately conservative.  The 7.0.0 release notes
# verify the 6.x/7.x JRXML format break; no JasperReports JAR is installed in
# this sandbox, so exact minor-version element/attribute differences remain
# explicitly marked as unverified rather than guessed.

JASPER_TARGETS = {
    "auto": {
        "family": "auto",
        "label": "Current detected runtime",
        "verified": True,
        "parser": "runtime-selected",
        "accepts_legacy_jrxml": "runtime-selected",
        "adjustments": [],
        "compatibility": [],
    },
    "6.x": {
        "family": "6.x",
        "label": "JasperReports 6.x",
        "verified": True,
        "parser": "Apache Commons Digester",
        "accepts_legacy_jrxml": True,
        "adjustments": ["retain_legacy_jrxml_format"],
        "compatibility": [],
        "minor_version_differences": "unverified",
    },
    "6.20.6": {
        "family": "6.x",
        "label": "JasperReports 6.20.6",
        "verified": True,
        "parser": "Apache Commons Digester",
        "accepts_legacy_jrxml": True,
        "adjustments": ["retain_legacy_jrxml_format"],
        "compatibility": [],
        "minor_version_differences": "unverified",
    },
    "7.x": {
        "family": "7.x",
        "label": "JasperReports 7.x",
        "verified": True,
        "parser": "Jackson XML",
        "accepts_legacy_jrxml": False,
        "adjustments": [],
        "compatibility": [
            {
                "construct": "legacy_jrxml_format",
                "status": "verified",
                "severity": "warning",
                "message": "JasperReports 7.x cannot load 6.x-or-earlier JRXML with the library alone; convert it with Jaspersoft Studio 7+ before compiling.",
            }
        ],
        "minor_version_differences": "unverified",
    },
    "7.0.x": {
        "family": "7.x",
        "label": "JasperReports 7.0.x",
        "verified": True,
        "parser": "Jackson XML",
        "accepts_legacy_jrxml": False,
        "adjustments": [],
        "compatibility": [
            {
                "construct": "legacy_jrxml_format",
                "status": "verified",
                "severity": "warning",
                "message": "JasperReports 7.0.x requires conversion of 6.x-or-earlier JRXML before library-only loading.",
            }
        ],
        "minor_version_differences": "unverified",
    },
}


def normalize_target_jasper_version(value="auto") -> str:
    target = str(value or "auto").strip().lower()
    aliases = {"6": "6.x", "6.20": "6.20.6", "7": "7.x", "7.0": "7.0.x"}
    target = aliases.get(target, target)
    if target not in JASPER_TARGETS:
        raise ValueError("Unsupported JasperReports target version")
    return target


def jasper_target_profile(value="auto") -> dict:
    target = normalize_target_jasper_version(value)
    profile = copy.deepcopy(JASPER_TARGETS[target])
    profile["target"] = target
    return profile


def target_jasper_adjustments(config: dict) -> dict:
    """Return verified adjustments/warnings without silently rewriting JRXML."""
    profile = jasper_target_profile(config.get("targetJasperVersion", "auto"))
    return {
        "target": profile["target"],
        "adjustments": list(profile.get("adjustments", [])),
        "warnings": [x["message"] for x in profile.get("compatibility", [])],
        "unverified": profile.get("minor_version_differences") == "unverified",
    }
