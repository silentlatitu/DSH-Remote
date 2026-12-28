# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import threading
import time
from typing import Any, Callable


class Notifications:
    def __init__(self) -> None:
        self.condition = threading.Condition()
        self.items: list[dict[str, Any]] = []
        self.pos = 0

    def add(self, kind: str, title: str, data: dict[str, Any] | None = None) -> None:
        with self.condition:
            self.pos += 1
            self.items.append({"seq": self.pos, "kind": kind, "title": title, "data": data or {}, "created": time.time()})
            del self.items[:-500]
            self.condition.notify_all()

    def read(self, since: int, wait: float = 0) -> dict[str, Any]:
        deadline = time.monotonic() + max(0, min(float(wait), 25))
        with self.condition:
            while self.pos <= since and wait:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self.condition.wait(remaining)
            return {"ok": True, "items": [item for item in self.items if item["seq"] > since], "pos": self.pos}


def transfer_notification(add: Callable[[str, str, dict[str, Any] | None], None], task: dict[str, Any]) -> None:
    if task["status"] == "done":
        add("transfer_done", f"传输完成：{task['name']}", {"id": task["id"], "direction": task["direction"]})
    elif task["status"] == "error":
        add("error", f"传输失败：{task['name']}", {"id": task["id"], "error": task["error"]})
