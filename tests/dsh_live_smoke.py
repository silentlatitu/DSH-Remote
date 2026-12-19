# SPDX-License-Identifier: Apache-2.0
"""Read-only live DSH RPC and native WebSocket smoke test."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib import request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))
import bridge
import dshapi
import dshstream

PORT = 8877
BASE = f"http://127.0.0.1:{PORT}"


def call(path: str) -> dict:
    req = request.Request(BASE + path, headers={"X-Bridge-Token": bridge.TOKEN})
    with request.urlopen(req, timeout=60) as response:
        return json.loads(response.read())


def main() -> None:
    environment = os.environ.copy()
    environment.update({"DSH_LAN_ONLY": "1", "DSH_BACKEND": "dsh", "DSH_BRIDGE_PORT": str(PORT)})
    process = subprocess.Popen([sys.executable, "bridge/bridge.py"], cwd=ROOT, env=environment,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                if call("/api/ping")["ok"]:
                    break
            except Exception:
                time.sleep(.25)
        sessions = call("/api/dsh/sessions?limit=1")["sessions"]
        assert sessions, "No DSH sessions available"
        sid = sessions[0]["id"]
        history = call(f"/api/dsh/history?sid={sid}&limit=2")
        assert history["ok"]
        context = call(f"/api/dsh/context?sid={sid}")
        assert context["model"]["catalog"]["groups"]
        print("dsh_live_smoke OK", sid, len(history["messages"]))
        _, port = dshapi.discover_authority()
        events = dshstream.native_events(sid, "dsh", dshapi._auth_cookie(port), f"http://127.0.0.1:{port}")
        first = next(events)
        assert first.get("type") == "item"
        print("dsh_native_websocket OK", len(str(first)))
    finally:
        process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == "__main__":
    main()
