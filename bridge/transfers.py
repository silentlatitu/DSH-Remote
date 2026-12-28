# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import threading
import time
import uuid
from typing import Any, Callable


class TransferQueue:
    def __init__(self, root: Path, listener: Callable[[dict[str, Any]], None] | None = None) -> None:
        self.root = root
        self.listener = listener
        self.incoming = root / "incoming"
        self.outgoing = root / "outgoing"
        self.pending = root / "pending"
        self.record = root / "queue.json"
        self.lock = threading.RLock()
        self.tasks: dict[str, dict[str, Any]] = {}
        self.worker: threading.Thread | None = None
        for directory in (self.incoming, self.outgoing, self.pending):
            directory.mkdir(parents=True, exist_ok=True)
        self._load()

    def _load(self) -> None:
        try:
            rows = json.loads(self.record.read_text(encoding="utf-8"))
            if isinstance(rows, list):
                self.tasks = {str(row["id"]): row for row in rows if isinstance(row, dict) and row.get("id")}
        except (OSError, ValueError, KeyError):
            self.tasks = {}
        with self.lock:
            for task in self.tasks.values():
                if task.get("status") == "running":
                    task["status"] = "queued"
        self._save()
        self._wake()

    def _save(self) -> None:
        with self.lock:
            self.record.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.record.with_suffix(".tmp")
            temporary.write_text(json.dumps(list(self.tasks.values()), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            os.replace(temporary, self.record)

    def _public(self, task: dict[str, Any]) -> dict[str, Any]:
        return {key: value for key, value in task.items() if not key.startswith("_")}

    def list(self) -> list[dict[str, Any]]:
        with self.lock:
            return [self._public(task) for task in sorted(self.tasks.values(), key=lambda row: row["created"], reverse=True)]

    def get(self, task_id: str) -> dict[str, Any]:
        with self.lock:
            task = self.tasks.get(task_id)
            if not task:
                raise FileNotFoundError(task_id)
            return self._public(task)

    def add_upload(self, name: str, data: bytes) -> dict[str, Any]:
        task_id = uuid.uuid4().hex[:16]
        safe = re.sub(r"[^0-9a-zA-Z_.\-\u4e00-\u9fff]", "_", Path(name).name)[:200] or "upload.bin"
        temporary = self.pending / (task_id + ".upload")
        temporary.write_bytes(data)
        task = self._new(task_id, "upload", safe, len(data))
        task["_pending"] = str(temporary)
        with self.lock:
            self.tasks[task_id] = task
            self._save()
        self._wake()
        return self._public(task)

    def add_download(self, path: str) -> dict[str, Any]:
        source = Path(path).expanduser().resolve(strict=True)
        if not source.is_file():
            raise ValueError("Not a file")
        if source.stat().st_size > 512 * 1024 * 1024:
            raise ValueError("File exceeds 512MB")
        task_id = uuid.uuid4().hex[:16]
        task = self._new(task_id, "download", source.name, source.stat().st_size)
        task["_source"] = str(source)
        with self.lock:
            self.tasks[task_id] = task
            self._save()
        self._wake()
        return self._public(task)

    @staticmethod
    def _new(task_id: str, direction: str, name: str, size: int) -> dict[str, Any]:
        now = time.time()
        return {"id": task_id, "direction": direction, "name": name, "size": size,
                "status": "queued", "created": now, "updated": now, "sha256": "", "error": ""}

    def cancel(self, task_id: str) -> dict[str, Any]:
        with self.lock:
            task = self.tasks.get(task_id)
            if not task:
                raise FileNotFoundError(task_id)
            if task["status"] not in {"queued", "error", "cancelled"}:
                raise ValueError("Transfer cannot be cancelled")
            task["status"] = "cancelled"
            task["updated"] = time.time()
            pending = task.get("_pending")
            if pending:
                Path(pending).unlink(missing_ok=True)
            self._save()
            return self._public(task)

    def file(self, task_id: str) -> Path:
        with self.lock:
            task = self.tasks.get(task_id)
            if not task or task["status"] != "done":
                raise FileNotFoundError(task_id)
            path = Path(task.get("path", ""))
            if not path.is_file():
                raise FileNotFoundError(task_id)
            return path

    def _wake(self) -> None:
        with self.lock:
            if self.worker and self.worker.is_alive():
                return
            self.worker = threading.Thread(target=self._run, name="transfers", daemon=True)
            self.worker.start()

    def _next(self) -> dict[str, Any] | None:
        with self.lock:
            task = next((row for row in self.tasks.values() if row["status"] == "queued"), None)
            if task:
                task["status"] = "running"
                task["updated"] = time.time()
                self._save()
            return task

    def _run(self) -> None:
        while True:
            task = self._next()
            if not task:
                return
            try:
                if task["direction"] == "upload":
                    target = self.incoming / f"{task['id']}-{task['name']}"
                    os.replace(task["_pending"], target)
                else:
                    target = self.outgoing / f"{task['id']}-{task['name']}"
                    temporary = target.with_suffix(".tmp")
                    shutil.copyfile(task["_source"], temporary)
                    os.replace(temporary, target)
                digest = hashlib.sha256()
                with target.open("rb") as handle:
                    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                        digest.update(chunk)
                with self.lock:
                    task.update(status="done", path=str(target), sha256=digest.hexdigest(), updated=time.time())
                    self._save()
                if self.listener:
                    self.listener(task)
            except Exception as exc:
                with self.lock:
                    task.update(status="error", error=type(exc).__name__, updated=time.time())
                    self._save()
                if self.listener:
                    self.listener(task)
