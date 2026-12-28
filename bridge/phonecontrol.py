# SPDX-License-Identifier: Apache-2.0
"""In-memory command queue for controlling the Android phone from the PC.

The bridge HTTP layer authenticates callers; this module only keeps a bounded
queue of commands until the phone polls for them and stores the phone's reply.
"""
from __future__ import annotations

import copy
import threading
import time
from typing import Any

MAX_COMMANDS = 200
MAX_WAIT_SECONDS = 15.0
ONLINE_SECONDS = 8.0
COMMAND_TTL = 120.0      # pending/dispatched commands expire after 2 minutes
LEASE_SECONDS = 15.0     # dispatched but unanswered -> redeliver on next poll


class PhoneControl:
    """Thread-safe command queue shared by the bridge's phone routes."""

    def __init__(self, max_commands: int = MAX_COMMANDS) -> None:
        self.max_commands = max(1, int(max_commands))
        self._condition = threading.Condition()
        self._counter = 0
        self._commands: dict[str, dict[str, Any]] = {}
        self._last_seen: float | None = None
        self._device: Any = ""
        self._last_result: dict[str, Any] | None = None

    def enqueue(self, action: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Queue one command; returns {"id": "cN", "status": "pending"}."""
        action = str(action or "").strip().lower()
        if not action:
            raise ValueError("action required")
        if len(action) > 64:
            raise ValueError("action too long")
        payload = dict(params) if isinstance(params, dict) else {}
        payload.pop("action", None)
        payload.pop("id", None)
        now = time.time()
        with self._condition:
            self._expire_locked(now)
            # Make room by dropping the oldest finished command, if any.
            self._prune_locked(self.max_commands - 1)
            if len(self._commands) >= self.max_commands:
                raise ValueError("phone queue full")
            self._counter += 1
            command_id = f"c{self._counter}"
            command: dict[str, Any] = {"id": command_id, "action": action}
            for key, value in payload.items():
                command[key] = copy.deepcopy(value)
            self._commands[command_id] = {
                "command": command,
                "status": "pending",
                "created": now,
                "dispatched": None,
                "finished": None,
                "ok": None,
                "result": None,
                "error": "",
            }
            return {"id": command_id, "status": "pending"}

    def poll(self, device: Any = None) -> list[dict[str, Any]]:
        """Return commands not yet handed to the phone and mark them dispatched."""
        now = time.time()
        with self._condition:
            self._mark_seen_locked(now, device)
            self._expire_locked(now)
            # A dispatched command whose result never came back is re-sent
            # after its lease expires (lost poll response / app restart).
            for entry in self._commands.values():
                if entry["status"] == "dispatched" and now - (entry["dispatched"] or 0) > LEASE_SECONDS:
                    entry["status"] = "pending"
            out: list[dict[str, Any]] = []
            for entry in self._commands.values():
                if entry["status"] == "pending":
                    entry["status"] = "dispatched"
                    entry["dispatched"] = now
                    out.append(copy.deepcopy(entry["command"]))
            return out

    def result(self, command_id: str, ok: bool = True, result: Any = None, err: str = "", device: Any = None) -> bool:
        """Record the phone's reply. Returns False for unknown or duplicate ids."""
        command_id = str(command_id or "")
        now = time.time()
        with self._condition:
            self._mark_seen_locked(now, device)
            entry = self._commands.get(command_id)
            if entry is None or entry["status"] == "done":
                return False
            entry["status"] = "done"
            entry["ok"] = bool(ok)
            entry["result"] = copy.deepcopy(result)
            entry["error"] = "" if ok else str(err or "")
            entry["finished"] = now
            self._last_result = self._public_result(entry)
            self._prune_locked(self.max_commands)
            self._condition.notify_all()
            return True

    def wait_result(self, command_id: str, timeout: float = 0.0) -> dict[str, Any]:
        """Return the command's result, blocking up to timeout (capped at 15s)."""
        command_id = str(command_id or "")
        try:
            seconds = float(timeout)
        except (TypeError, ValueError):
            seconds = 0.0
        if seconds != seconds:  # NaN
            seconds = 0.0
        seconds = max(0.0, min(seconds, MAX_WAIT_SECONDS))
        deadline = time.monotonic() + seconds
        with self._condition:
            while True:
                entry = self._commands.get(command_id)
                if entry is None:
                    return {"id": command_id, "status": "unknown"}
                if entry["status"] == "done":
                    return self._public_result(entry)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return {"id": command_id, "status": "pending"}
                self._condition.wait(remaining)

    def status(self) -> dict[str, Any]:
        """Queue depth, device presence info and the most recent result."""
        now = time.time()
        with self._condition:
            counts = {"pending": 0, "dispatched": 0, "done": 0}
            for entry in self._commands.values():
                counts[entry["status"]] = counts.get(entry["status"], 0) + 1
            last_seen = self._last_seen
            return {
                "pending": counts["pending"],
                "dispatched": counts["dispatched"],
                "done": counts["done"],
                "lastSeen": last_seen,
                "online": last_seen is not None and now - last_seen <= ONLINE_SECONDS,
                "device": copy.deepcopy(self._device),
                "lastResult": copy.deepcopy(self._last_result),
            }

    def _mark_seen_locked(self, now: float, device: Any) -> None:
        self._last_seen = now
        if device not in (None, ""):
            self._device = copy.deepcopy(device) if isinstance(device, (dict, list)) else str(device)

    def _expire_locked(self, now: float) -> None:
        """Drop unfinished commands that are older than COMMAND_TTL."""
        for cid in [cid for cid, entry in self._commands.items()
                    if entry["status"] != "done" and now - entry["created"] > COMMAND_TTL]:
            del self._commands[cid]

    def _prune_locked(self, limit: int) -> None:
        limit = max(0, limit)
        while len(self._commands) > limit:
            oldest_done = next((cid for cid, entry in self._commands.items() if entry["status"] == "done"), None)
            if oldest_done is None:
                return
            del self._commands[oldest_done]

    @staticmethod
    def _public_result(entry: dict[str, Any]) -> dict[str, Any]:
        command = entry["command"]
        return {
            "id": command["id"],
            "action": command["action"],
            "status": "done",
            "ok": bool(entry["ok"]),
            "result": copy.deepcopy(entry["result"]),
            "error": entry["error"],
        }
