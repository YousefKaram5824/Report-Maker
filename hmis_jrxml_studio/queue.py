"""Single-worker queue that serializes each report through delivery or failure."""

import copy
import threading
import time
import uuid


class ReportQueue:
    def __init__(
        self, processor=None, delivery_mode="manual", delivery_timeout=0, max_items=200
    ):
        self.processor = processor
        self.delivery_mode = (
            delivery_mode if delivery_mode in ("manual", "auto") else "manual"
        )
        self.delivery_timeout = max(0.0, float(delivery_timeout or 0))
        self.max_items = max(1, int(max_items or 200))
        self._items = []
        self._condition = threading.Condition()
        self._cancelled = set()
        self._skipped = set()
        self._worker = None

    def _trim(self):
        while len(self._items) > self.max_items:
            removable = next(
                (
                    i
                    for i, row in enumerate(self._items)
                    if row.get("status") in ("delivered", "failed")
                ),
                None,
            )
            if removable is None:
                break
            del self._items[removable]

    def add(self, reports, delivery_mode=None):
        if not isinstance(reports, list):
            raise ValueError("Reports must be a list")
        created = []
        mode = (
            delivery_mode if delivery_mode in ("manual", "auto") else self.delivery_mode
        )
        with self._condition:
            for report in reports:
                if not isinstance(report, dict):
                    continue
                row = {
                    "id": uuid.uuid4().hex,
                    "name": str(report.get("name") or "report"),
                    "status": "loaded",
                    "stage": "loaded",
                    "message": "Queued",
                    "report": copy.deepcopy(report),
                    "audit": None,
                    "diff": None,
                    "fixes": [],
                    "runId": 0,
                    "deliveryMode": mode,
                    "updatedAt": time.time(),
                }
                self._items.append(row)
                created.append(copy.deepcopy(row))
            self._trim()
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(
                    target=self._run, daemon=True, name="hmis-report-queue"
                )
                self._worker.start()
            self._condition.notify_all()
        return created

    def _run(self):
        while True:
            with self._condition:
                item = next(
                    (
                        x
                        for x in self._items
                        if x["status"] == "loaded" and x["id"] not in self._cancelled
                    ),
                    None,
                )
                if item is None:
                    return
                item["runId"] = int(item.get("runId", 0)) + 1
                run_id = item["runId"]
                item.update(
                    {
                        "status": "parsed",
                        "stage": "parsed",
                        "message": "Processing",
                        "updatedAt": time.time(),
                    }
                )
                snapshot = copy.deepcopy(item)
            try:
                output = (
                    self.processor(snapshot)
                    if self.processor
                    else {"status": "generated", "message": "Processor unavailable"}
                )
                with self._condition:
                    current = self._find(item["id"])
                    if (
                        current is None
                        or current.get("runId") != run_id
                        or current["id"] in self._cancelled
                    ):
                        continue
                    output = output if isinstance(output, dict) else {}
                    if output.get("status") == "failed":
                        current.update(output)
                        current.update(
                            {
                                "stage": current.get("stage") or "processing",
                                "message": current.get("message")
                                or "Report processing failed",
                                "updatedAt": time.time(),
                            }
                        )
                        self._condition.notify_all()
                        self._trim()
                        continue
                    current.update(output)
                    stages = output.get("stages") or [
                        ("generated", "Generated"),
                        ("audited", "Audited"),
                        ("compiled", "Compilation skipped: runtime unavailable"),
                    ]
                    for stage, message in stages:
                        if current.get("runId") != run_id:
                            break
                        current.update(
                            {
                                "status": stage,
                                "stage": stage,
                                "message": message,
                                "updatedAt": time.time(),
                            }
                        )
                        self._condition.notify_all()
                        time.sleep(0.005)
                    if current.get("runId") != run_id:
                        continue
                    current.update(
                        {
                            "status": "compiled",
                            "stage": "compiled",
                            "message": output.get("message") or "Ready for delivery",
                            "updatedAt": time.time(),
                        }
                    )
                    if current.get("deliveryMode") == "auto":
                        current.update(
                            {
                                "status": "delivered",
                                "stage": "delivered",
                                "message": "Delivered automatically",
                                "jasperBase64": "",
                                "updatedAt": time.time(),
                            }
                        )
                        self._condition.notify_all()
                        self._trim()
                        continue
                    started = time.monotonic()
                    while (
                        current.get("status") == "compiled"
                        and current.get("runId") == run_id
                        and current["id"] not in self._cancelled
                        and current["id"] not in self._skipped
                    ):
                        if self.delivery_timeout > 0:
                            remaining = self.delivery_timeout - (
                                time.monotonic() - started
                            )
                            if remaining <= 0:
                                current.update(
                                    {
                                        "status": "failed",
                                        "stage": "delivery",
                                        "message": "Delivery timeout",
                                        "updatedAt": time.time(),
                                    }
                                )
                                break
                            self._condition.wait(timeout=min(1.0, remaining))
                        else:
                            self._condition.wait(timeout=1)
                    if current["id"] in self._skipped:
                        current.update(
                            {
                                "status": "failed",
                                "stage": "skipped",
                                "message": "Skipped",
                                "updatedAt": time.time(),
                            }
                        )
                        self._skipped.discard(current["id"])
                    elif current["id"] in self._cancelled:
                        current.update(
                            {
                                "status": "failed",
                                "stage": "cancelled",
                                "message": "Cancelled",
                                "updatedAt": time.time(),
                            }
                        )
                    self._condition.notify_all()
                    self._trim()
            except Exception:
                with self._condition:
                    current = self._find(item["id"])
                    if current and current.get("runId") == run_id:
                        current.update(
                            {
                                "status": "failed",
                                "stage": "processing",
                                "message": "Report processing failed",
                                "updatedAt": time.time(),
                            }
                        )
                    self._condition.notify_all()
                    self._trim()

    def _find(self, item_id):
        return next((x for x in self._items if x["id"] == str(item_id)), None)

    def status(self, full=False):
        with self._condition:
            rows = copy.deepcopy(self._items)
        if full:
            return rows
        slim = []
        for item in rows:
            audit = item.get("audit") if isinstance(item.get("audit"), dict) else {}
            slim.append(
                {
                    "id": item.get("id"),
                    "name": item.get("name"),
                    "status": item.get("status"),
                    "stage": item.get("stage"),
                    "message": item.get("message"),
                    "runId": item.get("runId", 0),
                    "updatedAt": item.get("updatedAt"),
                    "auditSummary": {
                        "passed": audit.get("passed"),
                        "errors": audit.get("errors", 0),
                        "warnings": audit.get("warnings", 0),
                    },
                    "fixes": [
                        x.get("id", x) if isinstance(x, dict) else str(x)
                        for x in item.get("fixes", [])
                    ],
                }
            )
        return slim

    def item(self, item_id):
        with self._condition:
            item = self._find(item_id)
            return copy.deepcopy(item) if item else None

    def mark_delivered(self, item_id):
        with self._condition:
            item = self._find(item_id)
            if not item or item["status"] not in ("generated", "compiled"):
                raise ValueError("Report is not ready for delivery")
            item.update(
                {
                    "status": "delivered",
                    "stage": "delivered",
                    "message": "Delivered",
                    "jasperBase64": "",
                    "updatedAt": time.time(),
                }
            )
            self._condition.notify_all()
            return copy.deepcopy(item)

    def skip(self, item_id):
        with self._condition:
            item = self._find(item_id)
            if not item or item.get("status") != "compiled":
                raise ValueError("No report is waiting for delivery")
            self._skipped.add(item["id"])
            item.update(
                {
                    "status": "failed",
                    "stage": "skipped",
                    "message": "Skipped",
                    "updatedAt": time.time(),
                }
            )
            self._condition.notify_all()
            return copy.deepcopy(item)

    def retry(self, item_id):
        with self._condition:
            item = self._find(item_id)
            if not item or item["status"] != "failed":
                raise ValueError("Failed report not found")
            item.update(
                {
                    "status": "loaded",
                    "stage": "loaded",
                    "message": "Retry queued",
                    "runId": int(item.get("runId", 0)) + 1,
                    "updatedAt": time.time(),
                }
            )
            self._cancelled.discard(item["id"])
            self._skipped.discard(item["id"])
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(
                    target=self._run, daemon=True, name="hmis-report-queue"
                )
                self._worker.start()
            self._condition.notify_all()
            return copy.deepcopy(item)

    def cancel(self, item_id):
        with self._condition:
            item = self._find(item_id)
            if not item or item["status"] in ("delivered", "failed"):
                raise ValueError("Active report not found")
            self._cancelled.add(item["id"])
            item.update(
                {
                    "status": "failed",
                    "stage": "cancelled",
                    "message": "Cancelled",
                    "runId": int(item.get("runId", 0)) + 1,
                    "updatedAt": time.time(),
                }
            )
            self._condition.notify_all()
            return copy.deepcopy(item)

    def counts(self):
        with self._condition:
            result = {}
            for row in self._items:
                status = str(row.get("status", "unknown"))
                result[status] = result.get(status, 0) + 1
            return result
