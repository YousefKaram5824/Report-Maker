"""Project files, autosave, per-report undo/redo, and generated-version history."""
import datetime
import json
import os
from pathlib import Path
import re
import threading
from typing import Any, Dict, cast


def _utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def safe_name(value):
    name = re.sub(r"[^A-Za-z0-9._ -]+", "_", str(value or "report")).strip(" ._")
    return (name or "report")[:100]


def _without_secrets(value):
    if isinstance(value, dict):
        return {
            key: _without_secrets(item)
            for key, item in value.items()
            if not re.search(r"password|passwd|token|secret|credential|access.?key|jdbc.?url", str(key), re.I)
        }
    if isinstance(value, list):
        return [_without_secrets(item) for item in value]
    return value


class ProjectStore:
    def __init__(self, work_dir, max_history=100, max_versions=50):
        self.root = Path(work_dir).resolve()
        self.directory = (self.root / "projects").resolve()
        self.autosave_dir = (self.root / "autosave").resolve()
        if self.root not in self.directory.parents or self.root not in self.autosave_dir.parents:
            raise ValueError("Invalid project storage path")
        self.max_history = max(1, int(max_history))
        self.max_versions = max(1, int(max_versions))
        self._lock = threading.RLock()
        self._undo = {}
        self._redo = {}
        self._versions = {}

    def _project_path(self, name):
        filename = safe_name(name)
        path = (self.directory / (filename + ".hmisproj")).resolve()
        if path.parent != self.directory:
            raise ValueError("Invalid project name")
        return path

    def _atomic_json(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(path.name + ".tmp")
        try:
            with temp.open("w", encoding="utf-8", newline="\n") as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(str(temp), str(path))
        finally:
            try:
                if temp.exists():
                    temp.unlink()
            except OSError:
                pass

    def list_projects(self):
        if not self.directory.is_dir():
            return []
        rows = []
        for path in sorted(self.directory.glob("*.hmisproj")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                rows.append({"name": data.get("name", path.stem), "updatedAt": data.get("updatedAt", ""), "reportCount": len(data.get("reports", []))})
            except (OSError, ValueError):
                continue
        return rows

    def save(self, project: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(project, dict):
            raise ValueError("Project must be an object")
        data = cast(Dict[str, Any], _without_secrets(project))
        data.update({"schemaVersion": 1, "name": safe_name(data.get("name", "project")), "updatedAt": _utc_now()})
        data.setdefault("reports", [])
        data.setdefault("glossary", "glossary.json")
        data.setdefault("parameterDictionary", {})
        data.setdefault("settings", {})
        with self._lock:
            self._atomic_json(self._project_path(data["name"]), data)
        return data

    def load(self, name: str) -> Dict[str, Any]:
        path = self._project_path(name)
        try:
            data = cast(Dict[str, Any], json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            raise ValueError("Project could not be loaded") from exc
        if data.get("schemaVersion") != 1 or not isinstance(data.get("reports"), list):
            raise ValueError("Unsupported project schema")
        return data

    def delete(self, name):
        path = self._project_path(name)
        if not path.is_file():
            raise ValueError("Project not found")
        path.unlink()
        return True

    def autosave(self, workspace):
        path = self.autosave_dir / "workspace.json"
        with self._lock:
            self._atomic_json(path, {"schemaVersion": 1, "updatedAt": _utc_now(), "workspace": _without_secrets(workspace)})
        return str(path)

    def recover_autosave(self):
        path = (self.autosave_dir / "workspace.json").resolve()
        if path.parent != self.autosave_dir or not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def push_config(self, report_id, config):
        with self._lock:
            stack = self._undo.setdefault(str(report_id), [])
            stack.append(json.loads(json.dumps(config, ensure_ascii=False)))
            del stack[:-self.max_history]
            self._redo.setdefault(str(report_id), []).clear()

    def undo(self, report_id, current):
        key = str(report_id)
        with self._lock:
            stack = self._undo.setdefault(key, [])
            if not stack:
                return None
            self._redo.setdefault(key, []).append(json.loads(json.dumps(current, ensure_ascii=False)))
            return stack.pop()

    def redo(self, report_id, current):
        key = str(report_id)
        with self._lock:
            stack = self._redo.setdefault(key, [])
            if not stack:
                return None
            self._undo.setdefault(key, []).append(json.loads(json.dumps(current, ensure_ascii=False)))
            return stack.pop()

    def add_version(self, report_id, jrxml, note="Generated"):
        key = str(report_id)
        with self._lock:
            rows = self._versions.setdefault(key, [])
            rows.append({"timestamp": _utc_now(), "note": str(note or "Generated")[:160], "jrxml": str(jrxml)})
            del rows[:-self.max_versions]
            return list(rows)

    def versions(self, report_id):
        with self._lock:
            return list(self._versions.get(str(report_id), []))

    def restore_version(self, report_id, index):
        rows = self.versions(report_id)
        if index < 0 or index >= len(rows):
            raise ValueError("Version not found")
        return rows[index]["jrxml"]
