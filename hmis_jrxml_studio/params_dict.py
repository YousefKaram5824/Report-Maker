"""Parameter dictionary helpers; persistence belongs to the active project."""


def normalize_dictionary(value):
    if not isinstance(value, dict):
        raise ValueError("Parameter dictionary must be an object")
    result = {}
    for name, item in value.items():
        key = str(name or "").strip().lower()
        if not key or not isinstance(item, dict):
            continue
        result[key] = {
            "name": key,
            "labelEn": str(item.get("labelEn", item.get("label_en", key))),
            "labelAr": str(item.get("labelAr", item.get("label_ar", ""))),
            "class": str(
                item.get("class", item.get("objectClass", "java.lang.String"))
            ),
            "default": str(item.get("default", "%")),
            "description": str(item.get("description", "")),
        }
    return result


def used_by(dictionary, reports):
    result = {key: [] for key in dictionary}
    for report in reports or []:
        name = str(
            report.get("name") or report.get("config", {}).get("reportName") or "report"
        )
        config = report.get("config", {})
        for param in config.get("parameters", []) if isinstance(config, dict) else []:
            key = str(param.get("name", "")).strip().lower()
            if key in result and name not in result[key]:
                result[key].append(name)
    return result
