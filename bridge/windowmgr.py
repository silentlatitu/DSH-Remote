# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import ctypes
from ctypes import wintypes
import csv
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any


CREATE_NO_WINDOW = 0x08000000


def windows() -> list[dict[str, Any]]:
    if os.name != "nt":
        raise RuntimeError("windows_not_supported")
    user32 = ctypes.windll.user32
    rows = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _data):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if not length:
            return True
        title = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, title, length + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        rows.append({"id": int(hwnd), "title": title.value, "pid": pid.value,
                     "minimized": bool(user32.IsIconic(hwnd)),
                     "rect": [rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top]})
        return True
    user32.EnumWindows(callback_type(callback), 0)
    names = process_names()
    for row in rows:
        row["process"] = names.get(row["pid"], "")
    return sorted(rows, key=lambda row: (row["process"].casefold(), row["title"].casefold()))


def process_names() -> dict[int, str]:
    result = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=10, creationflags=CREATE_NO_WINDOW)
    names = {}
    for row in csv.reader(io.StringIO(result.stdout)):
        if len(row) > 1:
            try:
                names[int(row[1])] = row[0]
            except ValueError:
                pass
    return names


def action(hwnd: int, action: str) -> None:
    if os.name != "nt":
        raise RuntimeError("windows_not_supported")
    user32 = ctypes.windll.user32
    if not user32.IsWindow(hwnd):
        raise FileNotFoundError(str(hwnd))
    if action == "minimize":
        user32.ShowWindowAsync(hwnd, 6)
    elif action == "focus":
        user32.ShowWindowAsync(hwnd, 9)
        user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 3)
        user32.SetForegroundWindow(hwnd)
        user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, 3)
    else:
        raise ValueError("Unsupported window action")


def _first(paths: list[Path]) -> Path | None:
    return next((path for path in paths if path.is_file()), None)


def _devenv() -> Path | None:
    roots = [Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Microsoft Visual Studio"]
    for root in roots:
        if root.is_dir():
            found = sorted(root.glob("*/*/Common7/IDE/devenv.exe"), reverse=True)
            if found:
                return found[0]
    return None


def launch(app: str, target: str = "") -> dict[str, Any]:
    if os.name != "nt":
        raise RuntimeError("apps_not_supported")
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    programs = Path(os.environ.get("ProgramFiles", "C:/Program Files"))
    app = app.casefold()
    if app == "vscode":
        executable = _first([Path(shutil.which("code", path="")) if shutil.which("code") else Path(),
                             local / "Programs/Microsoft VS Code/Code.exe", programs / "Microsoft VS Code/Code.exe"])
        args = [target] if target else []
    elif app == "devenv":
        executable = _devenv()
        args = [target] if target else []
    elif app == "deveco":
        executable = _first([programs / "Huawei/DevEco Studio/bin/devecostudio64.exe",
                             programs / "Huawei/DevEco Studio/bin/devecostudio.exe"])
        args = [target] if target else []
    elif app == "virtualbox":
        executable = _first([programs / "Oracle/VirtualBox/VBoxManage.exe"])
        if not target:
            raise ValueError("VirtualBox VM name is required")
        args = ["startvm", target, "--type", "headless"]
    elif app == "notepad":
        executable = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/notepad.exe"
        args = [target] if target else []
    else:
        raise ValueError("Unsupported application")
    if not executable:
        raise FileNotFoundError(app)
    if target and app != "virtualbox" and not Path(target).exists():
        raise FileNotFoundError(target)
    process = subprocess.Popen([str(executable), *args], creationflags=CREATE_NO_WINDOW)
    return {"pid": process.pid, "app": app, "target": target}
