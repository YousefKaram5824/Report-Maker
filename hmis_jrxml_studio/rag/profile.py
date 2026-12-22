"""Deterministic semantic profiles and conservative join hints."""

from collections import defaultdict


_SAFE_JOIN_ROLES = {
    "hospital_code",
    "medical_number",
    "account_number",
    "doctor_code",
    "clinic_code",
    "resource_code",
    "department_code",
    "pharmacy",
    "warehouse",
    "drug",
    "batch",
    "transaction",
    "transfer_source",
    "transfer_destination",
}


def resolve_table_profiles(records):
    """Return stable table profiles derived from additive semantic metadata."""
    profiles = {}
    for record in records or []:
        table = str(record.get("table", "")).upper().strip()
        if not table:
            continue
        profile = profiles.setdefault(table, {
            "table": table,
            "modules": set(),
            "entities": set(),
            "roles": set(),
            "fields": [],
        })
        for key, target in (("module", "modules"), ("entity", "entities"), ("role", "roles")):
            value = str(record.get(key, "")).strip()
            if value:
                profile[target].add(value)
        profile["fields"].append({
            "column": str(record.get("column", "")).upper(),
            "role": str(record.get("role", "")),
            "isTenantKey": bool(record.get("isTenantKey")),
            "isIdentifier": bool(record.get("isIdentifier")),
        })
    for profile in profiles.values():
        profile["modules"] = sorted(profile["modules"])
        profile["entities"] = sorted(profile["entities"])
        profile["roles"] = sorted(profile["roles"])
        profile["fields"].sort(key=lambda item: (item["role"], item["column"]))
        profile["moduleConfidence"] = 1.0 if len(profile["modules"]) == 1 else (0.5 if profile["modules"] else 0.0)
        profile["entityConfidence"] = 1.0 if len(profile["entities"]) == 1 else (0.5 if profile["entities"] else 0.0)
        role_confidence = 1.0 if profile["roles"] else 0.0
        profile["profileConfidence"] = round((profile["moduleConfidence"] + profile["entityConfidence"] + role_confidence) / 3.0, 3)
        conflicts = []
        if len(profile["modules"]) > 1:
            conflicts.append("multiple semantic modules: " + ", ".join(profile["modules"]))
        if len(profile["entities"]) > 1:
            conflicts.append("multiple semantic entities: " + ", ".join(profile["entities"]))
        profile["conflicts"] = conflicts
        profile["hasConflict"] = bool(conflicts)
        profile["confidenceReasons"] = [
            reason for reason, present in (
                ("single semantic module", profile["moduleConfidence"] == 1.0),
                ("single semantic entity", profile["entityConfidence"] == 1.0),
                ("semantic roles present", bool(profile["roles"])),
            ) if present
        ]
    return profiles


def semantic_join_hints(records, target_tables=None):
    """Return conservative `(table, column, ref_table, ref_column)` hints.

    A hint is emitted only when both tables expose the same allowlisted semantic
    identifier role. Tenant keys are intentionally excluded: HSCD-only joins are
    still handled and reported as weak by the existing SQL planner.
    When ``target_tables`` is provided, only records belonging to those tables
    are considered to avoid quadratic explosion across very large schemas.
    """
    if target_tables is not None:
        allowed = {str(t or "").upper().strip() for t in target_tables if str(t or "").strip()}
        if len(allowed) < 2:
            return []
        records = [r for r in (records or []) if str(r.get("table", "")).upper().strip() in allowed]
    by_role = defaultdict(list)
    profiles = resolve_table_profiles(records)
    for table, profile in profiles.items():
        for field in profile["fields"]:
            role = field["role"]
            if role not in _SAFE_JOIN_ROLES or not field["isIdentifier"]:
                continue
            by_role[role].append((table, field["column"]))
    hints = []
    for role, fields in by_role.items():
        tables = {}
        for table, column in fields:
            tables.setdefault(table, []).append(column)
        table_names = sorted(tables)
        for index, left in enumerate(table_names):
            for right in table_names[index + 1:]:
                for left_column in sorted(set(tables[left])):
                    for right_column in sorted(set(tables[right])):
                        hints.append((left, left_column, right, right_column, "semantic profile key: %s" % role))
    return hints
