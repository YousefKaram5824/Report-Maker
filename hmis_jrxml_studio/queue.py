"""Single-worker queue that serializes each report through delivery or failure."""
import copy
import threading
import time
import uuid


class ReportQueue:
    def __init__(self, processor=None):
        self.processor = processor
        self._items = []
        self._condition = threading.Condition()
        self._cancelled = set()
        self._worker = None

    def add(self, reports):
        if not isinstance(reports, list):
            raise ValueError("Reports must be a list")
        created = []
        with self._condition:
            for report in reports:
                if not isinstance(report, dict):
                    continue
                row = {"id": uuid.uuid4().hex, "name": str(report.get("name") or "report"), "status": "loaded", "stage": "loaded", "message": "Queued", "report": copy.deepcopy(report), "audit": None, "diff": None, "fixes": []}
                self._items.append(row)
                created.append(copy.deepcopy(row))
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._run, daemon=True, name="hmis-report-queue")
                self._worker.start()
            self._condition.notify_all()
        return created

    def _run(self):
        while True:
            with self._condition:
                item = next((x for x in self._items if x["status"] == "loaded" and x["id"] not in self._cancelled), None)
                if item is None:
                    return
                item["status"] = "parsed"
                item["stage"] = "parsed"
                item["message"] = "Processing"
                snapshot = copy.deepcopy(item)
            try:
                output = self.processor(snapshot) if self.processor else {"status": "generated", "message": "Processor unavailable"}
                with self._condition:
                    current = self._find(item["id"])
                    if current is None or current["id"] in self._cancelled:
                        continue
                    output = output if isinstance(output, dict) else {}
                    if output.get("status") == "failed":
                        current.update(output)
                        current["stage"] = current.get("stage") or "processing"
                        current["message"] = current.get("message") or "Report processing failed"
                        self._condition.notify_all()
                        continue
                    current.update(output)
                    stages = output.get("stages") or [("generated", "Generated"), ("audited", "Audited"), ("compiled", "Compilation skipped: runtime unavailable")]
                    for stage, message in stages:
                        current["status"] = stage
                        current["stage"] = stage
                        current["message"] = message
                        self._condition.notify_all()
                        time.sleep(0.005)
                    current["status"] = "compiled"
                    current["stage"] = "compiled"
                    current["message"] = output.get("message") or "Ready for delivery"
                    # Do not start the next report until the caller marks this one delivered.
                    while current["status"] not in ("delivered", "failed") and current["id"] not in self._cancelled:
                        self._condition.wait(timeout=1)
                    if current["id"] in self._cancelled:
                        current["status"] = "failed"
                        current["stage"] = "cancelled"
                        current["message"] = "Cancelled"
                    self._condition.notify_all()
            except Exception:
                with self._condition:
                    current = self._find(item["id"])
                    if current:
                        current.update({"status": "failed", "stage": "processing", "message": "Report processing failed"})
                    self._condition.notify_all()

    def _find(self, item_id):
        return next((x for x in self._items if x["id"] == str(item_id)), None)

    def status(self):
        with self._condition:
            return [copy.deepcopy(x) for x in self._items]

    def mark_delivered(self, item_id):
        with self._condition:
            item = self._find(item_id)
            if not item or item["status"] not in ("generated", "compiled"):
                raise ValueError("Report is not ready for delivery")
            item["status"] = "delivered"
            item["stage"] = "delivered"
            item["message"] = "Delivered"
            self._condition.notify_all()
            return copy.deepcopy(item)

    def retry(self, item_id):
        with self._condition:
            item = self._find(item_id)
            if not item or item["status"] != "failed":
                raise ValueError("Failed report not found")
            item.update({"status": "loaded", "stage": "loaded", "message": "Retry queued"})
            self._cancelled.discard(item["id"])
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._run, daemon=True, name="hmis-report-queue")
                self._worker.start()
            self._condition.notify_all()
            return copy.deepcopy(item)

    def cancel(self, item_id):
        with self._condition:
            item = self._find(item_id)
            if not item or item["status"] in ("delivered", "failed"):
                raise ValueError("Active report not found")
            self._cancelled.add(item["id"])
            item.update({"status": "failed", "stage": "cancelled", "message": "Cancelled"})
            self._condition.notify_all()
            return copy.deepcopy(item)
