# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import platform
import socket
import sys
import time
import zipfile
from typing import Any

import terminal


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def diagnostics(version: str, port: int, endpoints: list[dict[str, Any]], rpc_probe) -> dict[str, Any]:
    rpc = {"ok": False, "error": ""}
    try:
        rpc_probe()
        rpc["ok"] = True
    except Exception as exc:
        rpc["error"] = type(exc).__name__
    return {"ok": True, "version": version, "python": sys.version.split()[0], "platform": platform.platform(),
            "host": socket.gethostname(), "time": time.time(), "port": port, "endpoints": endpoints, "rpc": rpc,
            "capabilities": {"clipboard": os.name == "nt", "audio": os.name == "nt",
                             "conpty": terminal.conpty_available(), "terminalShells": terminal.available_shells(),
                             "mdns": True, "tray": os.name == "nt", "pdf": True}}


def diagnostics_zip(snapshot: dict[str, Any], log_files: list[Path], audit_file: Path) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("diagnostics.json", json.dumps(snapshot, ensure_ascii=False, indent=2))
        for path in log_files:
            if path.is_file():
                archive.writestr("logs/" + path.name, path.read_bytes()[-1024 * 1024:])
        if audit_file.is_file():
            archive.writestr("logs/audit.jsonl", audit_file.read_bytes()[-1024 * 1024:])
    return buffer.getvalue()


def autostart_get() -> bool:
    if os.name != "nt":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, "DSHRemote")
            return bool(value)
    except OSError:
        return False


def autostart_set(enabled: bool) -> None:
    if os.name != "nt":
        raise RuntimeError("autostart_not_supported")
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if enabled:
            command = f'"{sys.executable}" "{Path(__file__).resolve().parent / "bridge.py"}"'
            winreg.SetValueEx(key, "DSHRemote", 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, "DSHRemote")
            except FileNotFoundError:
                pass
