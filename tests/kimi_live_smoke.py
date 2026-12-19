# SPDX-License-Identifier: Apache-2.0
"""Optional live Kimi Code smoke test; consumes a small model request."""
from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib import request, error
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))
import bridge
import kimibackend

PORT = 8877
BASE = f"http://127.0.0.1:{PORT}"


def call(path: str, method: str = "GET", body: dict | None = None) -> dict:
    req = request.Request(BASE + path, method=method, headers={"X-Bridge-Token": bridge.TOKEN, "Content-Type": "application/json"},
                          data=json.dumps(body).encode() if body is not None else None)
    with request.urlopen(req, timeout=90) as response:
        return json.loads(response.read())


def stream(sid: str) -> list[str]:
    connection = http.client.HTTPConnection("127.0.0.1", PORT, timeout=120)
    frames = []
    try:
        connection.request("GET", f"/api/dsh/stream?sid={sid}", headers={"X-Bridge-Token": bridge.TOKEN})
        response = connection.getresponse()
        assert response.status == 200, response.status
        deadline = time.time() + 100
        while time.time() < deadline:
            line = response.fp.readline().decode("utf-8").strip()
            if not line.startswith("data:"):
                continue
            frame = json.loads(line[5:])
            frames.append(frame["type"])
            if frame["type"] == "delta":
                print("delta", frame.get("text", "")[:100])
            if frame["type"] in {"turn/end", "error"}:
                break
        return frames
    finally:
        connection.close()


def main() -> None:
    environment = os.environ.copy()
    environment.update({"DSH_LAN_ONLY": "1", "DSH_BACKEND": "kimi", "DSH_BRIDGE_PORT": str(PORT)})
    process = subprocess.Popen([sys.executable, "bridge/bridge.py"], cwd=ROOT, env=environment,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    sid = ""
    previous = ROOT / ".build" / "kimi-test-session-id"
    try:
        for _ in range(60):
            try:
                if call("/api/ping")["ok"]:
                    break
            except Exception:
                time.sleep(.25)
        print("backend", call("/api/backend"))
        context = call("/api/dsh/context")
        groups = context["model"]["catalog"]["groups"]
        assert groups[0]["id"] == "kimi-code"
        model = next(item for item in groups[0]["models"] if item["id"] == "kimi-code/k3.1-pro")
        created = call("/api/dsh/new", "POST", {"cwd": str(ROOT)})
        sid = created["sid"]
        print("created", sid)
        call("/api/dsh/model", "POST", {"sid": sid, "provider": "kimi-code", "model": model["id"], "reasoningEffort": "high"})
        accepted = call("/api/dsh/send", "POST", {"sid": sid, "text": "请只回复：Kimi 接入成功", "requestId": uuid.uuid4().hex, "mode": "queue"})
        assert accepted["ok"]
        frames = stream(sid)
        print("frames", frames)
        assert "delta" in frames or "turn/end" in frames
        history = call(f"/api/dsh/history?sid={sid}&limit=20")
        assert any("Kimi" in row.get("text", "") for row in history["messages"])
        print("history_messages", len(history["messages"]))
        print("stats", call(f"/api/dsh/stats?sid={sid}")["stats"].get("model"))
        call("/api/dsh/rename", "POST", {"sid": sid, "title": "Kimi 接入验证（可删除）"})
        call("/api/dsh/archive", "POST", {"sid": sid, "on": True})
        call("/api/dsh/archive", "POST", {"sid": sid, "on": False})
        call("/api/dsh/cancel", "POST", {"sid": sid})
        print("live smoke OK")
    finally:
        if previous.exists():
            old_sid = previous.read_text().strip()
            try:
                kimibackend.KIMI.request("POST", f"/api/v1/sessions/{old_sid}:delete", {})
            except Exception:
                pass
            previous.unlink()
        if sid:
            try:
                kimibackend.KIMI.request("POST", f"/api/v1/sessions/{sid}:delete", {})
            except Exception:
                pass
        process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == "__main__":
    main()
