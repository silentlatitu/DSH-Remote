# SPDX-License-Identifier: Apache-2.0
"""DSH Remote local bridge. Python 3.10+, standard library only."""
from __future__ import annotations

import codecs
import ctypes
from ctypes import wintypes
import hashlib
import hmac
import html
import ipaddress
import json
import logging
from logging.handlers import RotatingFileHandler
import mimetypes
import os
from pathlib import Path
import queue
import re
import secrets
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from collections import OrderedDict, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import ThreadingMixIn
from typing import Any, Callable
from urllib.parse import parse_qs, quote, urlparse
import uuid

import dshapi
import dshstream
import kimibackend
import qrcodegen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PORT = int(os.environ.get("DSH_BRIDGE_PORT", "8770"))
CENTRAL_TOKEN_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "DSH-Remote"
CENTRAL_TOKEN_FILE = CENTRAL_TOKEN_DIR / "bridge-token.txt"
TOKEN_FILE = HERE / "bridge-token.txt"
CACHE_DIR = CENTRAL_TOKEN_DIR / "rpc-cache"
NSUDO = HERE / "NSudo.exe"
SHOT = HERE / "screen.jpg"
APK = ROOT / "android" / "DSHRemote-debug.apk"
VERSION = (ROOT / "VERSION.txt").read_text(encoding="utf-8").splitlines()[0].strip() if (ROOT / "VERSION.txt").exists() else "0.3.83"
CREATE_NO_WINDOW = 0x08000000
MAX_BODY = 16 * 1024 * 1024
SID_RE = re.compile(r"^[0-9a-zA-Z_-]{8,64}$")
TUNNEL_HOST = os.environ.get("DSH_TUNNEL_HOST", "")
if not TUNNEL_HOST and (HERE / "tunnel_url.txt").is_file():
    TUNNEL_HOST = urlparse((HERE / "tunnel_url.txt").read_text(encoding="utf-8").strip()).hostname or ""


def load_token() -> str:
    CENTRAL_TOKEN_DIR.mkdir(parents=True, exist_ok=True)
    if CENTRAL_TOKEN_FILE.exists():
        token = CENTRAL_TOKEN_FILE.read_text(encoding="utf-8").strip()
        if re.fullmatch(r"[0-9a-f]{16}", token):
            return token
    if TOKEN_FILE.exists():
        token = TOKEN_FILE.read_text(encoding="utf-8").strip()
        if re.fullmatch(r"[0-9a-f]{16}", token):
            temporary = CENTRAL_TOKEN_FILE.with_suffix(".tmp")
            temporary.write_text(token + "\n", encoding="utf-8")
            os.replace(temporary, CENTRAL_TOKEN_FILE)
            return token
    token = uuid.uuid4().hex[:16]
    temporary = CENTRAL_TOKEN_FILE.with_suffix(".tmp")
    temporary.write_text(token + "\n", encoding="utf-8")
    os.replace(temporary, CENTRAL_TOKEN_FILE)
    return token


TOKEN = load_token()
BACKEND_FILE = CENTRAL_TOKEN_DIR / "backend.json"


def _load_backend() -> str:
    configured = os.environ.get("DSH_BACKEND", "")
    if configured in {"dsh", "kimi"}:
        return configured
    try:
        value = json.loads(BACKEND_FILE.read_text(encoding="utf-8")).get("backend", "dsh")
        return value if value in {"dsh", "kimi"} else "dsh"
    except (OSError, ValueError):
        return "dsh"


ACTIVE_BACKEND = _load_backend()
_BACKEND_REGISTRY_LOCK = threading.Lock()
_BACKEND_REGISTRY: dict[str, str] = {}


def _register_backend(sid: str, backend: str) -> None:
    with _BACKEND_REGISTRY_LOCK:
        _BACKEND_REGISTRY[sid] = backend


def _set_backend(value: str) -> None:
    global ACTIVE_BACKEND
    if value not in {"dsh", "kimi"}:
        raise ValueError("Backend must be dsh or kimi")
    ACTIVE_BACKEND = value
    _atomic_json(BACKEND_FILE, {"backend": value})
    CACHE.invalidate("context:")


def _backend(sid: str = "") -> str:
    if sid:
        with _BACKEND_REGISTRY_LOCK:
            registered = _BACKEND_REGISTRY.get(sid)
        if registered in {"dsh", "kimi"}:
            return registered
        if sid.startswith("session_"):
            return "kimi"
    return "dsh"


def _is_kimi(sid: str) -> bool:
    return _backend(sid) == "kimi"


def _find_dsh_exe() -> Path | None:
    candidates = []
    if os.environ.get("DSH_EXE"):
        candidates.append(Path(os.environ["DSH_EXE"]))
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    program_files = Path(os.environ.get("ProgramFiles", "C:/Program Files"))
    for name in ("DSH NEXT", "DeepSeek Harness"):
        exe = f"{name}.exe"
        candidates.extend([local / "Programs" / name / exe, local / name / exe, program_files / name / exe])
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    if os.name == "nt":
        try:
            import winreg
            for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                for view in (0, winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
                    try:
                        with winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\Uninstall", 0, winreg.KEY_READ | view) as root:
                            for index in range(winreg.QueryInfoKey(root)[0]):
                                try:
                                    with winreg.OpenKey(root, winreg.EnumKey(root, index)) as key:
                                        name = str(winreg.QueryValueEx(key, "DisplayName")[0])
                                        if "DeepSeek Harness" not in name and "DSH NEXT" not in name:
                                            continue
                                        location = Path(str(winreg.QueryValueEx(key, "InstallLocation")[0]))
                                        for exe_name in dshapi.PROCESS_NAMES:
                                            candidate = location / exe_name
                                            if candidate.is_file():
                                                return candidate
                                except OSError:
                                    continue
                    except OSError:
                        continue
        except ImportError:
            pass
    return None


class Metrics:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.counters: defaultdict[str, int] = defaultdict(int)
        self.samples: defaultdict[str, deque[float]] = defaultdict(lambda: deque(maxlen=2048))

    def count(self, name: str, amount: int = 1) -> None:
        with self.lock:
            self.counters[name] += amount

    def observe(self, route: str, elapsed_ms: float) -> None:
        with self.lock:
            self.samples[route].append(elapsed_ms)

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            counters = dict(self.counters)
            samples = {key: sorted(values) for key, values in self.samples.items()}
        histograms = {}
        for route, values in samples.items():
            def percentile(fraction: float) -> float:
                return round(values[min(len(values) - 1, int(len(values) * fraction))], 3) if values else 0
            histograms[route] = {"count": len(values), "p50": percentile(.50), "p95": percentile(.95), "p99": percentile(.99)}
        return {"ok": True, "counters": counters, "latencyMs": histograms}


METRICS = Metrics()


class RateLimiter:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.buckets: dict[str, tuple[float, float]] = {}
        self.failures: dict[str, tuple[int, float]] = {}

    def allowed(self, ip: str) -> bool:
        now = time.monotonic()
        with self.lock:
            locked_until = self.failures.get(ip, (0, 0))[1]
            if locked_until > now:
                return False
            tokens, updated = self.buckets.get(ip, (30.0, now))
            tokens = min(30.0, tokens + (now - updated) * 10)
            self.buckets[ip] = (tokens - 1, now)
            return tokens >= 1

    def failed_auth(self, ip: str) -> None:
        now = time.monotonic()
        with self.lock:
            count, _ = self.failures.get(ip, (0, 0))
            count += 1
            self.failures[ip] = (count, now + 60 if count >= 5 else 0)


LIMITER = RateLimiter()


def _atomic_json(path: Path, value: Any) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + f".{threading.get_ident()}.tmp")
        temporary.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(temporary, path)
    except OSError:
        pass


class RpcCache:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.values: dict[str, tuple[float, Any]] = {}
        self.fail_at: dict[str, float] = {}
        self.flights: dict[str, threading.Lock] = {}
        self.flight_guard = threading.Lock()

    def flight(self, key: str) -> threading.Lock:
        with self.flight_guard:
            return self.flights.setdefault(key, threading.Lock())

    def invalidate(self, prefix: str = "") -> None:
        with self.lock:
            for key in list(self.values):
                if key.startswith(prefix):
                    del self.values[key]
            for key in list(self.fail_at):
                if key.startswith(prefix):
                    del self.fail_at[key]

    def merge_history(self, sid: str, message: dict[str, Any]) -> None:
        with self.lock:
            for key, (created, value) in list(self.values.items()):
                if not key.startswith(f"history:v2:{sid}:") or not isinstance(value, dict):
                    continue
                rows = list(value.get("messages", []))
                if not any(row.get("requestId") == message.get("requestId") for row in rows):
                    rows.append(message)
                    self.values[key] = (created, dict(value, messages=rows[-600:]))

    def get(self, key: str, ttl: float, fetcher: Callable[[], Any], disk: Path | None = None,
            background: bool = False) -> Any:
        now = time.monotonic()
        with self.lock:
            cached = self.values.get(key)
            if cached and now - cached[0] > 12 * 3600:
                cached = None
            if cached and (now - cached[0] <= ttl or background):
                METRICS.count("cache_hit")
                if background and now - cached[0] > 15 and now - self.fail_at.get(key, 0) > 120:
                    threading.Thread(target=self._refresh_bg, args=(key, fetcher, disk), daemon=True).start()
                return cached[1]
            METRICS.count("cache_miss")
            if not cached and now - self.fail_at.get(key, 0) < 120:
                return None
        flight = self.flight(key)
        with flight:
            now = time.monotonic()
            with self.lock:
                cached = self.values.get(key)
                if cached and now - cached[0] > 12 * 3600:
                    cached = None
                if cached and (now - cached[0] <= ttl or background):
                    return cached[1]
                if not cached and now - self.fail_at.get(key, 0) < 120:
                    return None
            try:
                value = fetcher()
            except Exception:
                with self.lock:
                    self.fail_at[key] = time.monotonic()
                METRICS.count("errors_total")
                return cached[1] if cached else None
            with self.lock:
                self.values[key] = (time.monotonic(), value)
                self.fail_at.pop(key, None)
            if disk:
                _atomic_json(disk, {"created": time.time(), "value": value})
            return value

    def _refresh_bg(self, key: str, fetcher: Callable[[], Any], disk: Path | None) -> None:
        flight = self.flight(key)
        if not flight.acquire(blocking=False):
            return
        try:
            value = fetcher()
            with self.lock:
                self.values[key] = (time.monotonic(), value)
                self.fail_at.pop(key, None)
            if disk:
                _atomic_json(disk, {"created": time.time(), "value": value})
        except Exception:
            with self.lock:
                self.fail_at[key] = time.monotonic()
        finally:
            flight.release()

    def load_disk(self) -> None:
        if not CACHE_DIR.is_dir():
            return
        now = time.time()
        for path in CACHE_DIR.glob("*.json"):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                age = max(0, now - float(record["created"]))
                if age <= 12 * 3600:
                    self.values[path.stem.replace("__", ":")] = (time.monotonic() - age, record["value"])
            except (OSError, ValueError, TypeError, KeyError):
                continue


CACHE = RpcCache()
_PENDING_LOCK = threading.Lock()
_PENDING: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
_STREAMS_LOCK = threading.Lock()
_STREAMS: dict[str, threading.Event] = {}


def _cache_path(key: str) -> Path:
    return CACHE_DIR / (key.replace(":", "__") + ".json")


def _sessions_cached(limit: int, archived: str) -> Any:
    key = f"sessions:{limit}:{archived}"
    def fetch() -> dict[str, Any]:
        rows = []
        errors = {}
        try:
            for row in dshapi.sessions(limit):
                row["backend"] = "dsh"
                _register_backend(row["id"], "dsh")
                rows.append(row)
        except dshapi.DshError as exc:
            errors["dsh"] = str(exc)
        try:
            for row in kimibackend.sessions(limit, archived):
                _register_backend(row["id"], "kimi")
                rows.append(row)
        except dshapi.DshError as exc:
            errors["kimi"] = str(exc)
        if not rows and errors:
            raise dshapi.DshError("; ".join(errors.values()))
        if archived == "exclude":
            rows = [row for row in rows if not row["archived"]]
        elif archived == "only":
            rows = [row for row in rows if row["archived"]]
        rows.sort(key=lambda row: (not row["pinned"], -(float(row["updatedAt"] or 0) if str(row["updatedAt"] or 0).replace(".", "", 1).isdigit() else 0)))
        result = {"ok": True, "sessions": rows}
        if errors:
            result["backendErrors"] = errors
        return result
    return CACHE.get(key, 60, fetch, _cache_path(key), True)


def _history_cached(sid: str, limit: int, before: str = "") -> Any:
    key = f"history:v2:{sid}:{limit}:{before or 'latest'}"
    def fetch() -> dict[str, Any]:
        rows, has_more = kimibackend.messages(sid, limit, before) if _is_kimi(sid) else dshapi.messages(sid, limit, before or None)
        if not before:
            with _PENDING_LOCK:
                delivered = {str(row.get("requestId") or row.get("messageId") or "") for row in rows}
                _PENDING[sid] = [pending for pending in _PENDING.get(sid, []) if pending.get("requestId") not in delivered]
                rows.extend(_PENDING.get(sid, []))
        def sequence(row: dict[str, Any]) -> tuple[int, float]:
            try:
                return (0, float(row.get("seq", 0)))
            except (TypeError, ValueError):
                return (1, 0)
        rows.sort(key=sequence)
        return {"ok": True, "messages": rows[-600:], "hasMore": has_more}
    return CACHE.get(key, 8, fetch, _cache_path(key), True)


def _misc_cached(kind: str, sid: str, ttl: float, fetcher: Callable[[], Any]) -> Any:
    return CACHE.get(f"{kind}:{sid or 'default'}", ttl, fetcher)


def _refresh_sessions_bg() -> None:
    CACHE.invalidate("sessions:")


def _refresh_history_bg(sid: str) -> None:
    CACHE.invalidate(f"history:v2:{sid}:")


def _init_rpc_cache() -> None:
    CACHE.load_disk()


def _prewarm_caches() -> None:
    def run() -> None:
        time.sleep(2)
        result = _sessions_cached(60, "all")
        if result:
            for row in result.get("sessions", [])[:3]:
                _history_cached(row["id"], 20)
    threading.Thread(target=run, name="cache-prewarm", daemon=True).start()


def power_action(action: str) -> None:
    commands = {
        "shutdown": ["shutdown", "/s", "/t", "3"],
        "reboot": ["shutdown", "/r", "/t", "3"],
        "lock": ["rundll32.exe", "user32.dll,LockWorkStation"],
        "hibernate": os.environ.get("DSH_HIBERNATE_CMD", "shutdown /h").split(),
    }
    if action == "monitor_off":
        script = os.environ.get("DSH_MONITOR_OFF_PS1", "")
        if script and Path(script).is_file():
            command = [str(NSUDO), "-U:T", "-ShowWindowMode:Hide", "powershell.exe", "-File", script] if NSUDO.is_file() else ["powershell.exe", "-File", script]
            subprocess.Popen(command, creationflags=CREATE_NO_WINDOW)
        elif os.name == "nt":
            result = wintypes.DWORD()
            ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x0112, 0xF170, 2, 2, 5000, ctypes.byref(result))
        return
    if action not in commands:
        raise ValueError("Unsupported power action")
    if action in {"shutdown", "reboot"}:
        check = HERE / "tools" / ("shutcheck.bat" if action == "shutdown" else "rebootcheck.bat")
        final = HERE / "tools" / ("shutdown.bat" if action == "shutdown" else "reboot.bat")
        if check.is_file() and final.is_file():
            output = subprocess.run([str(check)], capture_output=True, text=True, timeout=30, creationflags=CREATE_NO_WINDOW).stdout.strip()
            if output != "OK":
                raise RuntimeError(output.removeprefix("BLOCK:") or "Power action blocked")
            subprocess.Popen([str(final)], creationflags=CREATE_NO_WINDOW)
            return
    subprocess.Popen(commands[action], creationflags=CREATE_NO_WINDOW)


def mouse_action(data: dict[str, Any]) -> None:
    if os.name != "nt":
        raise RuntimeError("Mouse control requires Windows")
    action = str(data.get("action", "move"))
    user32 = ctypes.windll.user32
    if "x" in data and "y" in data:
        user32.SetCursorPos(int(data["x"]), int(data["y"]))
    events = {"leftdown": 0x0002, "leftup": 0x0004, "rightdown": 0x0008, "rightup": 0x0010,
              "middledown": 0x0020, "middleup": 0x0040}
    if action == "click":
        button = str(data.get("button", "left"))
        for _ in range(max(1, min(int(data.get("count", 1)), 3))):
            user32.mouse_event(events.get(button + "down", 0x0002), 0, 0, 0, 0)
            user32.mouse_event(events.get(button + "up", 0x0004), 0, 0, 0, 0)
    elif action in events:
        user32.mouse_event(events[action], 0, 0, 0, 0)
    elif action == "wheel":
        user32.mouse_event(0x0800, 0, 0, int(data.get("dy", 0)), 0)


def keyboard_action(data: dict[str, Any]) -> None:
    if os.name != "nt":
        raise RuntimeError("Keyboard control requires Windows")
    user32 = ctypes.windll.user32
    action = str(data.get("action", "type"))
    if action == "key":
        key = str(data.get("text", "")).upper()
        codes = {"ENTER": 0x0D, "ESC": 0x1B, "TAB": 0x09, "BACKSPACE": 0x08, "DELETE": 0x2E,
                 "UP": 0x26, "DOWN": 0x28, "LEFT": 0x25, "RIGHT": 0x27, "HOME": 0x24, "END": 0x23}
        code = codes.get(key)
        if code is None and len(key) == 1:
            code = user32.VkKeyScanW(ord(key)) & 0xFF
        if code:
            user32.keybd_event(code, 0, 0, 0)
            user32.keybd_event(code, 0, 2, 0)
        return

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", wintypes.ULONG_PTR)]
    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", wintypes.ULONG_PTR)]
    class INPUTUNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]
    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("union", INPUTUNION)]

    def unicode_key(char: str) -> None:
        encoded = char.encode("utf-16-be")
        for offset in range(0, len(encoded), 2):
            unit = int.from_bytes(encoded[offset:offset + 2], "big")
            inputs = (INPUT * 2)(INPUT(1, INPUTUNION(ki=KEYBDINPUT(0, unit, 4, 0, 0))),
                                 INPUT(1, INPUTUNION(ki=KEYBDINPUT(0, unit, 6, 0, 0))))
            user32.SendInput(2, inputs, ctypes.sizeof(INPUT))

    for char in str(data.get("text", ""))[:65536]:
        scan = user32.VkKeyScanW(ord(char))
        if scan == -1 or ord(char) > 0xFFFF:
            unicode_key(char)
            continue
        code = scan & 0xFF
        shift = bool(scan & 0x100)
        if shift:
            user32.keybd_event(0x10, 0, 0, 0)
        user32.keybd_event(code, 0, 0, 0)
        user32.keybd_event(code, 0, 2, 0)
        if shift:
            user32.keybd_event(0x10, 0, 2, 0)


def send_wol(mac: str, broadcast: str = "255.255.255.255") -> None:
    compact = re.sub(r"[^0-9a-fA-F]", "", mac)
    if len(compact) != 12:
        raise ValueError("Invalid MAC address")
    packet = b"\xff" * 6 + bytes.fromhex(compact) * 16
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.sendto(packet, (broadcast or "255.255.255.255", 9))


def screens() -> list[dict[str, Any]]:
    if os.name != "nt":
        return [{"id": 0, "x": 0, "y": 0, "width": 1920, "height": 1080, "primary": True}]
    class RECT(ctypes.Structure):
        _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG), ("right", wintypes.LONG), ("bottom", wintypes.LONG)]
    result = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(RECT), wintypes.LPARAM)
    def callback(monitor: Any, _dc: Any, rect: Any, _data: Any) -> bool:
        box = rect.contents
        result.append({"id": len(result), "x": box.left, "y": box.top, "width": box.right - box.left,
                       "height": box.bottom - box.top, "primary": len(result) == 0})
        return True
    ctypes.windll.user32.EnumDisplayMonitors(None, None, callback_type(callback), 0)
    return result


def _crop_bounds(x: int, y: int, width: int, height: int, crop_x: int | None, crop_y: int | None,
                 crop_width: int | None, crop_height: int | None) -> tuple[int, int, int, int]:
    if crop_x is None and crop_y is None and crop_width is None and crop_height is None:
        return x, y, width, height
    if crop_x is None or crop_y is None or crop_width is None or crop_height is None:
        raise ValueError("Incomplete screen crop")
    left = max(x, min(int(crop_x), x + width - 1))
    top = max(y, min(int(crop_y), y + height - 1))
    crop_width = max(1, min(int(crop_width), x + width - left))
    crop_height = max(1, min(int(crop_height), y + height - top))
    return left, top, crop_width, crop_height


def screenshot(monitor: int = -1, width: int = 1280, crop_x: int | None = None, crop_y: int | None = None,
               crop_width: int | None = None, crop_height: int | None = None) -> bytes:
    if os.name != "nt":
        raise RuntimeError("Screenshots require Windows")
    displays = screens()
    selected = next((item for item in displays if item["id"] == monitor), None)
    if selected:
        x, y, shot_width, shot_height = selected["x"], selected["y"], selected["width"], selected["height"]
    else:
        x = ctypes.windll.user32.GetSystemMetrics(76)
        y = ctypes.windll.user32.GetSystemMetrics(77)
        shot_width = ctypes.windll.user32.GetSystemMetrics(78)
        shot_height = ctypes.windll.user32.GetSystemMetrics(79)
    x, y, shot_width, shot_height = _crop_bounds(x, y, shot_width, shot_height, crop_x, crop_y, crop_width, crop_height)
    width = max(1, min(int(width or shot_width), shot_width, 7680))
    height = max(1, round(shot_height * width / shot_width))
    if dshstream.native_available():
        target = CENTRAL_TOKEN_DIR / f"native-screen-{uuid.uuid4().hex}.jpg"
        try:
            result = subprocess.run([str(dshstream.NATIVE_EXE), "capture", "--x", str(x), "--y", str(y),
                                     "--src-width", str(shot_width), "--src-height", str(shot_height),
                                     "--width", str(width), "--height", str(height), "--output", str(target)],
                                    capture_output=True, timeout=15, creationflags=CREATE_NO_WINDOW)
            if result.returncode == 0 and target.is_file():
                data = target.read_bytes()
                if data.startswith(b"\xff\xd8"):
                    return data
        except (OSError, subprocess.SubprocessError):
            pass
        finally:
            try:
                target.unlink()
            except OSError:
                pass
    script = r"""
$X=[int]$env:DSH_SHOT_X
$Y=[int]$env:DSH_SHOT_Y
$W=[int]$env:DSH_SHOT_W
$H=[int]$env:DSH_SHOT_H
$OW=[int]$env:DSH_SHOT_OW
$OH=[int]$env:DSH_SHOT_OH
Add-Type -AssemblyName System.Drawing
$src = New-Object System.Drawing.Bitmap $W,$H
$g = [System.Drawing.Graphics]::FromImage($src)
$g.CopyFromScreen($X,$Y,0,0,$src.Size)
$bmp = New-Object System.Drawing.Bitmap $OW,$OH
$g2 = [System.Drawing.Graphics]::FromImage($bmp)
$g2.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
$g2.DrawImage($src,0,0,$OW,$OH)
$ms = New-Object System.IO.MemoryStream
$codec = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object {$_.MimeType -eq 'image/jpeg'}
$ep = New-Object System.Drawing.Imaging.EncoderParameters 1
$ep.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter ([System.Drawing.Imaging.Encoder]::Quality),92L
$bmp.Save($ms,$codec,$ep)
[Console]::OpenStandardOutput().Write($ms.ToArray(),0,$ms.Length)
$g.Dispose();$g2.Dispose();$src.Dispose();$bmp.Dispose();$ms.Dispose()
"""
    environment = os.environ.copy()
    environment.update({"DSH_SHOT_X": str(x), "DSH_SHOT_Y": str(y), "DSH_SHOT_W": str(shot_width),
                        "DSH_SHOT_H": str(shot_height), "DSH_SHOT_OW": str(width), "DSH_SHOT_OH": str(height)})
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                            capture_output=True, timeout=15, creationflags=CREATE_NO_WINDOW, env=environment)
    if result.returncode or not result.stdout.startswith(b"\xff\xd8"):
        raise RuntimeError(result.stderr.decode("utf-8", "replace")[-500:] or "Screenshot failed")
    return result.stdout


class _Shell:
    def __init__(self) -> None:
        self.kind = "cmd"
        self.proc: subprocess.Popen[bytes] | None = None
        self.buf = ""
        self.pos = 0
        self.lock = threading.Lock()

    def start(self, kind: str) -> None:
        self.close()
        commands = {"cmd": ["cmd.exe"], "powershell": ["powershell.exe", "-NoLogo"], "bash": ["bash.exe"]}
        if kind not in commands:
            raise ValueError("Unsupported shell")
        with self.lock:
            self.kind = kind
            self.buf = ""
            self.pos = 0
            self.proc = subprocess.Popen(commands[kind], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, creationflags=CREATE_NO_WINDOW)
            threading.Thread(target=self._reader, args=(self.proc,), daemon=True).start()

    def _reader(self, proc: subprocess.Popen[bytes]) -> None:
        if proc.stdout is None:
            return
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        while True:
            chunk = proc.stdout.read(4096)
            if not chunk:
                break
            text = decoder.decode(chunk)
            with self.lock:
                self.buf += text
                self.pos += len(text)
                if len(self.buf) > 1000000:
                    removed = len(self.buf) - 1000000
                    self.buf = self.buf[removed:]
        tail = decoder.decode(b"", final=True)
        if tail:
            with self.lock:
                self.buf += tail
                self.pos += len(tail)

    def write(self, data: str, echo: bool = False) -> None:
        with self.lock:
            proc = self.proc
        if not proc or proc.poll() is not None or not proc.stdin:
            raise RuntimeError("Shell is not open")
        proc.stdin.write(data.encode("utf-8"))
        proc.stdin.flush()
        if echo:
            with self.lock:
                self.buf += data
                self.pos += len(data)

    def read(self, since: int) -> dict[str, Any]:
        with self.lock:
            base = self.pos - len(self.buf)
            since = max(base, min(int(since), self.pos))
            return {"ok": True, "data": self.buf[since - base:], "shell": self.kind, "pos": self.pos}

    def close(self) -> None:
        with self.lock:
            proc, self.proc = self.proc, None
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()


SHELL = _Shell()


def stt(audio: bytes) -> str:
    script = HERE / "stt.ps1"
    if not script.is_file():
        raise RuntimeError("Speech recognition script is missing")
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as handle:
        handle.write(audio)
        path = handle.name
    try:
        result = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), path],
                                capture_output=True, text=True, timeout=60, creationflags=CREATE_NO_WINDOW)
        if result.returncode:
            raise RuntimeError(result.stderr[-500:] or "Speech recognition failed")
        return result.stdout.strip()
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def client_platform(handler: BaseHTTPRequestHandler) -> str:
    explicit = handler.headers.get("X-DSH-Client", "").casefold()
    agent = handler.headers.get("User-Agent", "").casefold()
    for platform in ("android", "harmony", "windows"):
        if platform in explicit or platform in agent:
            return platform
    return "unknown"


def local_endpoints() -> list[dict[str, Any]]:
    addresses = set()
    try:
        for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addresses.add(item[4][0])
    except socket.gaierror:
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 80))
            addresses.add(sock.getsockname()[0])
    except OSError:
        pass
    mac = ":".join(f"{(uuid.getnode() >> shift) & 0xff:02X}" for shift in range(40, -1, -8))
    return [{"url": f"http://{ip}:{PORT}", "type": "lan", "ip": ip, "mac": mac}
            for ip in sorted(addresses) if not ip.startswith(("127.", "169.254."))]


def root_session(sid: str) -> str:
    rows = dshapi.sessions(200)
    return next((str(row.get("cwd", "")) for row in rows if row.get("id") == sid), "")


def _path_within(root: str, requested: str) -> Path:
    if len(root) > 1024 or len(requested) > 1024:
        raise ValueError("Path is too long")
    root_path = Path(root).resolve()
    full = Path(requested)
    if not full.is_absolute():
        full = root_path / full
    full = full.resolve()
    if os.path.commonpath([str(root_path), str(full)]) != str(root_path):
        raise PermissionError("Path escapes its allowed root")
    return full


def _apk_info() -> dict[str, Any]:
    if not APK.is_file():
        raise FileNotFoundError(APK)
    manifest = ROOT / "android" / "AndroidManifest.xml"
    code = 0
    name = VERSION
    if manifest.exists():
        text = manifest.read_text(encoding="utf-8")
        code_match = re.search(r"versionCode=[\"'](\d+)", text)
        name_match = re.search(r"versionName=[\"']([^\"']+)", text)
        code = int(code_match.group(1)) if code_match else 0
        name = name_match.group(1) if name_match else VERSION
    stat = APK.stat()
    return {"ok": True, "versionCode": code, "versionName": name, "size": stat.st_size,
            "sha256": dshapi.file_sha256(APK), "mtime": stat.st_mtime}


class RequestDeduplicator:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.values: OrderedDict[tuple[str, str], tuple[float, dict[str, Any]]] = OrderedDict()

    def get(self, sid: str, request_id: str) -> dict[str, Any] | None:
        now = time.monotonic()
        with self.lock:
            key = (sid, request_id)
            self.values = OrderedDict((k, v) for k, v in self.values.items() if now - v[0] < 600)
            value = self.values.get(key)
            if value:
                self.values.move_to_end(key)
                return value[1]
            return None

    def put(self, sid: str, request_id: str, result: dict[str, Any]) -> None:
        if not request_id:
            return
        with self.lock:
            self.values[(sid, request_id)] = (time.monotonic(), result)
            self.values.move_to_end((sid, request_id))
            while len(self.values) > 1024:
                self.values.popitem(last=False)


DEDUP = RequestDeduplicator()


class ThreadPoolMixIn(ThreadingMixIn):
    daemon_threads = True
    block_on_close = False
    max_workers = 64

    def server_init(self) -> None:
        self.executor = ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="bridge")
        self.slots = threading.BoundedSemaphore(256)

    def process_request(self, request: Any, client_address: Any) -> None:
        if not self.slots.acquire(blocking=False):
            try:
                body = b'{"ok":false,"error":"overload"}'
                request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nContent-Type: application/json\r\nContent-Length: " + str(len(body)).encode() + b"\r\nConnection: close\r\n\r\n" + body)
                request.close()
            except OSError:
                pass
            return
        try:
            self.executor.submit(self._process_in_pool, request, client_address)
        except RuntimeError:
            self.slots.release()
            request.close()

    def _process_in_pool(self, request: Any, client_address: Any) -> None:
        try:
            self.finish_request(request, client_address)
        except Exception:
            self.handle_error(request, client_address)
        finally:
            self.shutdown_request(request)
            self.slots.release()

    def server_close(self) -> None:
        super().server_close()
        if hasattr(self, "executor"):
            self.executor.shutdown(wait=False, cancel_futures=True)


class BridgeServer(ThreadPoolMixIn, ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], handler: type[BaseHTTPRequestHandler]) -> None:
        self.server_init()
        super().__init__(address, handler)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "DSH-Remote/" + VERSION

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(5)
        self.started = time.monotonic()
        self.request_id = uuid.uuid4().hex[:16]

    def parse_request(self) -> bool:
        valid = super().parse_request()
        if valid:
            self.request_id = self.headers.get("X-Request-Id", self.request_id)[:100]
        return valid

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Request-Id", self.request_id)
        super().end_headers()

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        route = urlparse(self.path).path
        METRICS.count("requests_total")
        if isinstance(code, int) and code >= 400:
            METRICS.count("errors_total")
        METRICS.observe(route, (time.monotonic() - self.started) * 1000)

    def send_json(self, value: Any, status: int = 200) -> None:
        body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_bytes(self, body: bytes, content_type: str, status: int = 200, filename: str = "") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if filename:
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(filename)}")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path: Path, content_type: str = "", filename: str = "") -> None:
        size = path.stat().st_size
        start, end = 0, size - 1
        status = 200
        range_header = self.headers.get("Range", "")
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header)
        if match:
            if match.group(1):
                start = int(match.group(1))
                end = int(match.group(2)) if match.group(2) else size - 1
            elif match.group(2):
                start = max(0, size - int(match.group(2)))
            end = min(size - 1, end)
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            status = 206
        length = max(0, end - start + 1)
        self.send_response(status)
        self.send_header("Content-Type", content_type or mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        if filename:
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(filename)}")
        self.end_headers()
        with path.open("rb") as handle:
            handle.seek(start)
            remaining = length
            while remaining:
                chunk = handle.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def authorized(self) -> bool:
        header = self.headers.get("X-Bridge-Token", "")
        query = parse_qs(urlparse(self.path).query).get("t", [""])[0]
        supplied = header or query
        secret = os.environ.get("DSH_2FA_TOTP_SECRET", "")
        if secret:
            otp = self.headers.get("X-Bridge-OTP", "")
            if not hmac.compare_digest(otp, _totp(secret)):
                return False
        return hmac.compare_digest(supplied, TOKEN)

    def client_key(self) -> str:
        source = self.client_address[0]
        host = (self.headers.get("Host", "").split(":", 1)[0] or "").casefold()
        if source == "127.0.0.1" and TUNNEL_HOST and host == TUNNEL_HOST.casefold():
            forwarded = self.headers.get("CF-Connecting-IP", "")
            try:
                return "tunnel:" + str(ipaddress.ip_address(forwarded))
            except ValueError:
                return "tunnel:invalid"
        return source

    def pair_allowed(self) -> bool:
        if self.client_address[0] != "127.0.0.1":
            return False
        proxy_headers = {"CF-Connecting-IP", "X-Forwarded-For", "X-Real-IP", "Forwarded"}
        if any(name in self.headers for name in proxy_headers):
            return False
        host = self.headers.get("Host", "").casefold()
        port = self.server.server_address[1]
        return host in {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}

    def require_auth(self) -> bool:
        ip = self.client_key()
        if not LIMITER.allowed(ip):
            self.send_json({"ok": False, "error": "rate_limited"}, 429)
            return False
        if not self.authorized():
            LIMITER.failed_auth(ip)
            self.send_json({"ok": False, "error": "unauthorized"}, 401)
            return False
        return True

    def query(self) -> dict[str, list[str]]:
        return parse_qs(urlparse(self.path).query, max_num_fields=100)

    def q1(self, key: str, default: str = "") -> str:
        value = self.query().get(key, [default])[0]
        if len(value) > 65536:
            raise ValueError("Query value is too long")
        return value

    def body(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Invalid content length") from exc
        if length < 0 or length > MAX_BODY:
            raise OverflowError("JSON body exceeds 16MB")
        raw = self.rfile.read(length)
        value = json.loads(raw.decode("utf-8")) if raw else {}
        if not isinstance(value, dict):
            raise ValueError("JSON body must be an object")
        return value

    def valid_sid(self, sid: str) -> str:
        if not SID_RE.fullmatch(sid):
            raise ValueError("Invalid session id")
        return sid

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def _dispatch(self, method: str) -> None:
        route = urlparse(self.path).path
        try:
            if route in {"/pair", "/api/pair"}:
                if not self.pair_allowed():
                    self.send_json({"ok": False, "error": "forbidden"}, 403)
                elif self.q1("data") == "1":
                    self._pair_data()
                else:
                    self._pair_page()
                return
            if not self.require_auth():
                return
            if method == "GET":
                self._get(route)
            else:
                self._post_route(route)
        except (BrokenPipeError, ConnectionError):
            pass
        except (ValueError, OverflowError) as exc:
            self.send_json({"ok": False, "error": str(exc)}, 400)
        except FileNotFoundError:
            self.send_json({"ok": False, "error": "not_found"}, 404)
        except PermissionError as exc:
            self.send_json({"ok": False, "error": str(exc)}, 403)
        except dshapi.DshError as exc:
            status = 404 if exc.code == "not_found" else 400 if exc.code in {"rpc_error", "no_user_message", "invalid_attachment"} or exc.code.endswith("_not_supported") else 502
            self.send_json({"ok": False, "error": exc.code if status == 502 else str(exc)}, status)
        except Exception as exc:
            logging.getLogger("bridge").error(json.dumps({"ts": time.time(), "route": route, "method": method, "err": type(exc).__name__}))
            self.send_json({"ok": False, "error": str(exc)[:500]}, 500)

    def _get(self, route: str) -> None:
        if route == "/api/backend":
            self.send_json({"ok": True, "backend": ACTIVE_BACKEND, "backends": [
                {"id": "dsh", "name": "DSH / DSH NEXT"},
                {"id": "kimi", "name": "Kimi Code", "available": kimibackend.shutil_which("kimi") is not None},
            ]})
        elif route == "/api/ping":
            self.send_json({"ok": True, "time": time.time(), "host": socket.gethostname(), "clientPlatform": client_platform(self)})
        elif route == "/api/status":
            pids = dshapi.dsh_pids()
            rpc_ok = True
            try:
                dshapi.discover_authority()
            except dshapi.DshError:
                rpc_ok = False
            self.send_json({"ok": True, "dshRunning": bool(pids), "dshPid": pids[0] if pids else 0, "rpc": rpc_ok})
        elif route == "/api/endpoints":
            self.send_json({"ok": True, "endpoints": local_endpoints()})
        elif route == "/api/apk":
            self.send_file(APK, "application/vnd.android.package-archive", APK.name)
        elif route == "/api/apk/info":
            self.send_json(_apk_info())
        elif route == "/api/dsh/sessions":
            limit = max(1, min(int(self.q1("limit", "60")), 200))
            archived = self.q1("archived", "all")
            if archived not in {"all", "exclude", "only"}:
                raise ValueError("Invalid archived filter")
            result = _sessions_cached(limit, archived)
            self.send_json(result or {"ok": False, "error": "dsh_busy"}, 200 if result else 502)
        elif route == "/api/dsh/history":
            sid = self.valid_sid(self.q1("sid"))
            limit = max(1, min(int(self.q1("limit", "60")), 200))
            result = _history_cached(sid, limit, self.q1("before"))
            self.send_json(result or {"ok": False, "error": "dsh_busy"}, 200 if result else 502)
        elif route == "/api/dsh/presets":
            self.send_json({"ok": True, "presets": dshapi.agent_presets()})
        elif route == "/api/dsh/context":
            sid = self.q1("sid")
            if sid:
                self.valid_sid(sid)
            result = _misc_cached("context", sid, 30, lambda: self._context(sid))
            self.send_json(result or {"ok": False, "error": "dsh_busy"}, 200 if result else 502)
        elif route == "/api/dsh/state":
            sid = self.valid_sid(self.q1("sid"))
            result = _misc_cached("state", sid, 2, lambda: {"ok": True, "state": kimibackend.state(sid) if _is_kimi(sid) else dshapi.state(sid)})
            self.send_json(result or {"ok": False, "error": "dsh_busy"}, 200 if result else 502)
        elif route == "/api/dsh/stats":
            sid = self.valid_sid(self.q1("sid"))
            result = _misc_cached("stats", sid, 5, lambda: {"ok": True, "stats": kimibackend.stats(sid) if _is_kimi(sid) else dshapi.session_stats(sid)})
            self.send_json(result or {"ok": False, "error": "dsh_busy"}, 200 if result else 502)
        elif route == "/api/dsh/generated":
            sid = self.valid_sid(self.q1("sid"))
            refresh = self.q1("refresh")
            if _is_kimi(sid):
                raise dshapi.DshError("generated_not_supported", "generated_not_supported")
            if refresh:
                CACHE.invalidate(f"generated:{sid}")
            result = _misc_cached("generated", sid, 20, lambda: {"ok": True, "sid": sid, "files": dshapi.generated_files(sid)})
            self.send_json(result or {"ok": False, "error": "dsh_busy"}, 200 if result else 502)
        elif route == "/api/dsh/trajectory":
            sid = self.valid_sid(self.q1("sid"))
            limit = max(1, min(int(self.q1("limit", "160")), 500))
            turns = kimibackend.messages(sid, limit)[0] if _is_kimi(sid) else dshapi.trajectory(sid, limit)
            with _PENDING_LOCK:
                pending = list(_PENDING.get(sid, []))
            state = kimibackend.state(sid) if _is_kimi(sid) else dshapi.state(sid)
            self.send_json({"ok": True, "turns": turns, "pending": pending, **state})
        elif route == "/api/dsh/search":
            query = self.q1("q")
            if len(query) > 512:
                raise ValueError("Search query is too long")
            items = dshapi.search_sessions(query, int(self.q1("scan", "0")))
            try:
                items.extend(kimibackend.search(query))
            except dshapi.DshError:
                pass
            self.send_json({"ok": True, "items": items})
        elif route == "/api/dsh/export":
            sid = self.valid_sid(self.q1("sid"))
            text = kimibackend.export_conversation(sid) if _is_kimi(sid) else dshapi.export_conversation(sid)
            self.send_bytes(text.encode("utf-8"), "text/plain; charset=utf-8", filename=f"dsh-{sid}.txt")
        elif route == "/api/dsh/attachment":
            path = dshapi.attachment_path(self.q1("id"))
            self.send_file(path)
        elif route == "/api/dsh/meme/image":
            self.send_file(dshapi.match_meme(self.q1("desc"), self.q1("path")))
        elif route == "/api/dsh/memes":
            self.send_json({"ok": True, "items": dshapi.meme_list(self.q1("q"), int(self.q1("limit", "50")), int(self.q1("offset", "0")))})
        elif route == "/api/fs/dirs":
            self.send_json({"ok": True, **dshapi.list_directories(self.q1("path"))})
        elif route == "/api/files/list":
            sid = self.valid_sid(self.q1("sid"))
            path = self.q1("path")
            value = kimibackend.ws_list(sid, path) if _is_kimi(sid) else dshapi.ws_list(sid, path)
            if isinstance(value, dict):
                self.send_json({"ok": True, "sid": sid, "path": path, **value})
            else:
                self.send_json({"ok": True, "sid": sid, "path": path, "entries": value, "truncated": False})
        elif route == "/api/files/read":
            sid = self.valid_sid(self.q1("sid"))
            path = self.q1("path")
            value = kimibackend.ws_read(sid, path) if _is_kimi(sid) else dshapi.ws_read(sid, path)
            if isinstance(value, dict):
                text = str(value.get("text", ""))[:200000]
                self.send_json({"ok": True, "path": path, **value, "text": text, "lines": text.count("\n") + bool(text),
                                "bytes": len(text.encode("utf-8")), "eof": value.get("eof", len(text) < 200000)})
            else:
                text = str(value or "")[:200000]
                self.send_json({"ok": True, "path": path, "text": text, "lines": text.count("\n") + bool(text),
                                "bytes": len(text.encode("utf-8")), "eof": len(text) < 200000})
        elif route == "/api/files/raw":
            path = _path_within(self.q1("root"), self.q1("path"))
            self.send_file(path, filename=path.name)
        elif route == "/api/files/stat":
            path = Path(self.q1("path")).resolve()
            stat = path.stat()
            self.send_json({"ok": True, "path": str(path), "name": path.name,
                            "type": "directory" if path.is_dir() else "file", "size": stat.st_size})
        elif route == "/api/shell/read":
            self.send_json(SHELL.read(int(self.q1("since", "0"))))
        elif route == "/api/screens":
            self.send_json({"ok": True, "screens": screens()})
        elif route == "/api/screen.jpg":
            crop = tuple(int(value) if value else None for value in (self.q1("x"), self.q1("y"), self.q1("crop_w"), self.q1("crop_h")))
            self.send_bytes(screenshot(int(self.q1("monitor", "-1")), int(self.q1("w", "1280")), *crop), "image/jpeg")
        elif route == "/api/dsh/stream":
            self._stream(self.valid_sid(self.q1("sid")))
        elif route == "/api/dsh/plugins":
            self.send_json({"ok": True, "plugins": dshapi.plugin_bundles()})
        elif route == "/api/metrics":
            snapshot = METRICS.snapshot()
            if "text/plain" in self.headers.get("Accept", ""):
                lines = []
                for name, value in snapshot["counters"].items():
                    lines.append(f"# TYPE dsh_remote_{name} counter")
                    lines.append(f"dsh_remote_{name} {value}")
                self.send_bytes(("\n".join(lines) + "\n").encode(), "text/plain; version=0.0.4")
            else:
                self.send_json(snapshot)
        else:
            self.send_json({"ok": False, "error": "not_found"}, 404)

    def _context(self, sid: str) -> dict[str, Any]:
        errors = []
        try:
            dsh_catalog = dshapi.model_catalog()
        except dshapi.DshError as exc:
            dsh_catalog = {}
            errors.append(str(exc))
        try:
            kimi_catalog = kimibackend.model_catalog()
        except dshapi.DshError as exc:
            kimi_catalog = {}
            errors.append(str(exc))
        groups = []
        groups.extend(kimi_catalog.get("groups", []) if isinstance(kimi_catalog, dict) else [])
        groups.extend(dsh_catalog.get("groups", []) if isinstance(dsh_catalog, dict) else [])
        catalog = dict(dsh_catalog) if isinstance(dsh_catalog, dict) else {}
        catalog["groups"] = groups
        backend = _backend(sid) if sid else ACTIVE_BACKEND
        current: dict[str, Any] = {}
        if backend == "kimi":
            permission = {"options": [{"id": "manual", "name": "手动确认"}, {"id": "yolo", "name": "常规自动"}, {"id": "auto", "name": "全部自动"}], "defaultPreset": "yolo"}
            permission_current = "yolo"
            if sid:
                summary = kimibackend.stats(sid)
                current = {"provider": "kimi-code", "model": summary.get("model", "")}
            elif groups and groups[0].get("models"):
                first = groups[0]["models"][0]
                current = {"provider": "kimi-code", "model": first["id"], "reasoningEffort": first.get("reasoning", {}).get("defaultEffort", "high")}
        else:
            permission = dshapi.permission_catalog()
            permission_current = permission.get("defaultPreset", "") if isinstance(permission, dict) else ""
            if sid:
                projections = dshapi.projections(sid)
                if isinstance(projections, dict):
                    values = dshapi._projection_values(projections)
                    selection = values.get("modelSelection") if isinstance(values.get("modelSelection"), dict) else {}
                    candidate = selection.get("next") or selection.get("lastUsed") or projections.get("model")
                    if isinstance(candidate, dict):
                        current = candidate
                    else:
                        current = {"model": candidate or projections.get("modelId", ""), "provider": projections.get("provider", ""),
                                   "reasoningEffort": projections.get("reasoningEffort", "")}
                    permissions = values.get("permissions") if isinstance(values.get("permissions"), dict) else {}
                    permission_current = permissions.get("currentValue") or projections.get("permission") or projections.get("permissionPreset") or ""
            elif isinstance(catalog, dict) and isinstance(catalog.get("default"), dict):
                current = catalog["default"]
        model: dict[str, Any] = {"catalog": catalog, "current": current}
        if errors:
            model["error"] = "; ".join(errors)
        return {"ok": True, "backend": backend, "model": model, "permission": {"catalog": permission, "current": permission_current}}

    def _post_route(self, route: str) -> None:
        if route == "/api/stt":
            length = int(self.headers.get("Content-Length", "0"))
            if length > MAX_BODY:
                raise OverflowError("Audio exceeds 16MB")
            self.send_json({"ok": True, "text": stt(self.rfile.read(length))})
            return
        data = self.body()
        if route == "/api/backend":
            _set_backend(str(data.get("backend", "")))
            self.send_json({"ok": True, "backend": ACTIVE_BACKEND})
        elif route == "/api/launch":
            exe = _find_dsh_exe()
            if not exe:
                raise FileNotFoundError("DSH executable")
            command = [str(NSUDO), "-U:T", "-ShowWindowMode:Hide", str(exe)] if NSUDO.is_file() else [str(exe)]
            subprocess.Popen(command, creationflags=CREATE_NO_WINDOW)
            self.send_json({"ok": True})
        elif route == "/api/exec":
            command = str(data.get("cmd", ""))
            if not command or len(command) > 65536:
                raise ValueError("Invalid command")
            result = subprocess.run(["cmd.exe", "/d", "/s", "/c", command], capture_output=True, text=True,
                                    encoding="utf-8", errors="replace", timeout=60, creationflags=CREATE_NO_WINDOW)
            self.send_json({"ok": result.returncode == 0, "exitCode": result.returncode,
                            "output": (result.stdout + result.stderr)[-200000:]})
        elif route == "/api/dsh/send":
            self._send(data)
        elif route == "/api/dsh/new":
            session = kimibackend.create(str(data.get("cwd", "")), str(data.get("agentPreset", ""))) if ACTIVE_BACKEND == "kimi" else dshapi.create(str(data.get("cwd", "")), str(data.get("agentPreset", "")))
            _register_backend(str(session["id"]), ACTIVE_BACKEND)
            _refresh_sessions_bg()
            self.send_json({"ok": True, "sid": session["id"], "agentPreset": data.get("agentPreset", ""), "session": session})
        elif route == "/api/dsh/rename":
            sid = self.valid_sid(str(data.get("sid", "")))
            title = str(data.get("title", "")).strip()
            if not title or len(title) > 500:
                raise ValueError("Invalid title")
            selected = kimibackend.rename(sid, title) if _is_kimi(sid) else dshapi.rename(sid, title)
            _refresh_sessions_bg()
            self.send_json({"ok": True})
        elif route == "/api/dsh/pin":
            sid = self.valid_sid(str(data.get("sid", "")))
            if _is_kimi(sid):
                raise dshapi.DshError("pin_not_supported", "pin_not_supported")
            dshapi.pin(sid, bool(data.get("on")))
            _refresh_sessions_bg()
            self.send_json({"ok": True})
        elif route == "/api/dsh/archive":
            sid = self.valid_sid(str(data.get("sid", "")))
            kimibackend.archive(sid, bool(data.get("on"))) if _is_kimi(sid) else dshapi.archive(sid, bool(data.get("on")))
            _refresh_sessions_bg()
            self.send_json({"ok": True})
        elif route == "/api/dsh/retry":
            sid = self.valid_sid(str(data.get("sid", "")))
            text = kimibackend.last_user_text(sid) if _is_kimi(sid) else dshapi.last_user_text(sid)
            if _is_kimi(sid):
                kimibackend.prompt(sid, text, uuid.uuid4().hex, "queue")
            else:
                dshapi.prompt(sid, text, uuid.uuid4().hex)
            _refresh_history_bg(sid)
            self.send_json({"ok": True, "sid": sid})
        elif route == "/api/dsh/cancel":
            sid = self.valid_sid(str(data.get("sid", "")))
            kimibackend.cancel(sid) if _is_kimi(sid) else dshapi.cancel(sid)
            self.send_json({"ok": True})
        elif route == "/api/dsh/model":
            sid = self.valid_sid(str(data.get("sid", "")))
            provider = str(data.get("provider", ""))
            model = str(data.get("model", ""))
            effort = str(data.get("reasoningEffort", ""))
            if provider == "kimi-code" or model.startswith("kimi-code/"):
                _set_backend("kimi")
                selected = kimibackend.select_model(sid, model, effort) if _is_kimi(sid) else {"backend": "kimi", "model": model, "appliesTo": "new_sessions"}
            elif _is_kimi(sid):
                _set_backend("dsh")
                selected = {"backend": "dsh", "provider": provider, "model": model, "appliesTo": "new_sessions"}
            else:
                _set_backend("dsh")
                selected = dshapi.select_model(sid, provider, model, effort)
            CACHE.invalidate("context:")
            self.send_json({"ok": True, "selected": selected})
        elif route == "/api/dsh/permission":
            sid = self.valid_sid(str(data.get("sid", "")))
            preset = str(data.get("preset", ""))
            if not re.fullmatch(r"[0-9a-zA-Z_-]{1,100}", preset):
                raise ValueError("Invalid permission preset")
            selected = kimibackend.select_permission(sid, preset) if _is_kimi(sid) else dshapi.select_permission(sid, preset)
            CACHE.invalidate("context:")
            self.send_json({"ok": True, "selected": selected})
        elif route == "/api/dsh/preset":
            sid = self.valid_sid(str(data.get("sid", "")))
            if _is_kimi(sid):
                raise dshapi.DshError("preset_not_supported", "preset_not_supported")
            self.send_json({"ok": True, "selected": dshapi.select_preset(sid, str(data.get("preset", "")))})
        elif route == "/api/dsh/feedback":
            sid = self.valid_sid(str(data.get("sid", "")))
            if _is_kimi(sid):
                raise dshapi.DshError("feedback_not_supported", "feedback_not_supported")
            rating = str(data.get("rating", ""))
            if rating not in {"positive", "negative"}:
                raise ValueError("Invalid rating")
            result = dshapi.feedback_put(self.valid_sid(str(data.get("sid", ""))), str(data.get("messageId", "")), rating, str(data.get("note", ""))[:2000])
            self.send_json({"ok": True, "result": result})
        elif route == "/api/dsh/plugin":
            self.send_json({"ok": True, "result": dshapi.plugin_set_bundle(str(data.get("name", "")), bool(data.get("on")))})
        elif route == "/api/shell/open":
            SHELL.start(str(data.get("shell", "cmd")))
            self.send_json({"ok": True, "shell": SHELL.kind})
        elif route == "/api/shell/write":
            SHELL.write(str(data.get("data", "")), bool(data.get("echo")))
            self.send_json({"ok": True})
        elif route == "/api/shell/close":
            SHELL.close()
            self.send_json({"ok": True})
        elif route == "/api/client/exit":
            SHELL.close()
            self.send_json({"ok": True})
        elif route == "/api/power":
            action = str(data.get("action", ""))
            power_action(action)
            self.send_json({"ok": True, "action": action})
        elif route == "/api/mouse":
            mouse_action(data)
            self.send_json({"ok": True})
        elif route == "/api/keyboard":
            keyboard_action(data)
            self.send_json({"ok": True})
        elif route == "/api/wol":
            send_wol(str(data.get("mac", "")), str(data.get("broadcast", "255.255.255.255")))
            self.send_json({"ok": True})
        else:
            self.send_json({"ok": False, "error": "not_found"}, 404)

    def _send(self, data: dict[str, Any]) -> None:
        text = str(data.get("text", ""))
        if len(text.encode("utf-8")) > 65536:
            raise ValueError("Message text exceeds 64KB")
        if not text.strip() and not data.get("images") and not data.get("files"):
            raise ValueError("Message is empty")
        sid = str(data.get("sid", ""))
        request_id = str(data.get("requestId", ""))[:100]
        if sid:
            self.valid_sid(sid)
            cached = DEDUP.get(sid, request_id) if request_id else None
            if cached:
                self.send_json(cached)
                return
        else:
            session = kimibackend.create(str(data.get("cwd", "")), str(data.get("agentPreset", ""))) if ACTIVE_BACKEND == "kimi" else dshapi.create(str(data.get("cwd", "")), str(data.get("agentPreset", "")))
            sid = str(session["id"])
            _register_backend(sid, ACTIVE_BACKEND)
        provider = str(data.get("provider", ""))
        model = str(data.get("model", ""))
        effort = str(data.get("reasoningEffort", ""))
        if provider or model:
            if _is_kimi(sid):
                kimibackend.select_model(sid, model, effort)
            else:
                dshapi.select_model(sid, provider, model, effort)
        mode = str(data.get("mode", "auto"))
        if mode == "auto":
            running = kimibackend.state(sid).get("running") if _is_kimi(sid) else dshapi.state(sid).get("running")
            mode = "steer" if running else "queue"
        if mode not in {"queue", "steer"}:
            raise ValueError("Invalid send mode")
        receipts = []
        for item in data.get("files", []):
            if isinstance(item, dict) and "data" in item:
                raw = base64_decode(str(item["data"]))
                if _is_kimi(sid):
                    name = re.sub(r"[^0-9a-zA-Z_.-]", "_", str(item.get("name", "upload.bin"))[:255]) or "upload.bin"
                    directory = CENTRAL_TOKEN_DIR / "uploads" / sid
                    directory.mkdir(parents=True, exist_ok=True)
                    target = directory / f"{request_id or uuid.uuid4().hex}-{name}"
                    temporary = target.with_suffix(".tmp")
                    temporary.write_bytes(raw)
                    os.replace(temporary, target)
                    receipts.append({"type": "file", "path": str(target), "name": name, "media_type": str(item.get("mediaType", "application/octet-stream")), "size": len(raw)})
                else:
                    receipts.append(dshapi.upload_file(sid, str(item.get("name", "upload.bin"))[:255], raw))
            else:
                receipts.append(item)
        accepted = kimibackend.prompt(sid, text, request_id or uuid.uuid4().hex, mode, data.get("images") or [], receipts) if _is_kimi(sid) else dshapi.prompt(sid, text, request_id, mode, data.get("images") or [], receipts, provider, model, effort)
        result = {"ok": True, "sid": sid, "title": text[:80], "cwd": str(data.get("cwd", "")),
                  "accepted": accepted if accepted is not None else True, "mode": mode}
        accepted_ok = accepted is not False and (not isinstance(accepted, dict) or accepted.get("accepted", True) is not False)
        DEDUP.put(sid, request_id, result)
        with _PENDING_LOCK:
            _PENDING[sid] = [row for row in _PENDING[sid] if row.get("requestId") != request_id]
            if mode == "queue" and accepted_ok:
                _PENDING[sid].append({"requestId": request_id, "text": text, "mode": mode, "createdAt": time.time()})
                del _PENDING[sid][:-100]
            if not _PENDING[sid]:
                _PENDING.pop(sid, None)
        CACHE.merge_history(sid, {"role": "user", "seq": time.time_ns(), "messageId": request_id,
                                  "requestId": request_id, "text": text, "images": data.get("images") or [], "files": receipts})
        _refresh_history_bg(sid)
        _refresh_sessions_bg()
        self.send_json(result)

    def _stream(self, sid: str) -> None:
        with _STREAMS_LOCK:
            previous = _STREAMS.get(sid)
            if previous:
                previous.set()
            stop = threading.Event()
            _STREAMS[sid] = stop
        METRICS.count("sse_connections_active")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        events: queue.Queue[dict[str, Any] | Exception] = queue.Queue(maxsize=256)
        def reader() -> None:
            try:
                source = kimibackend.follow(sid) if _is_kimi(sid) else dshstream.follow(sid)
                for frame in source:
                    if stop.is_set():
                        break
                    encoded = json.dumps(frame, ensure_ascii=False)
                    if len(encoded.encode("utf-8")) > 262144:
                        frame = {"type": "error", "error": "Stream frame exceeds 256KB"}
                    events.put(frame)
            except Exception as exc:
                events.put(exc)
            else:
                if not stop.is_set():
                    events.put(dshapi.DshError("DSH stream ended"))
        thread = threading.Thread(target=reader, name=f"sse-{sid}", daemon=True)
        thread.start()
        try:
            while not stop.is_set():
                try:
                    frame = events.get(timeout=15)
                except queue.Empty:
                    self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
                    continue
                if isinstance(frame, Exception):
                    frame = {"type": "error", "error": "dsh_stream_disconnected"}
                if frame.get("type") == "turn/end":
                    with _PENDING_LOCK:
                        if _PENDING.get(sid):
                            _PENDING[sid].pop(0)
                        if not _PENDING.get(sid):
                            _PENDING.pop(sid, None)
                    _refresh_history_bg(sid)
                self.wfile.write(("data: " + json.dumps(frame, ensure_ascii=False) + "\n\n").encode("utf-8"))
                self.wfile.flush()
                if isinstance(frame, Exception):
                    break
        finally:
            stop.set()
            self.close_connection = True
            with _STREAMS_LOCK:
                if _STREAMS.get(sid) is stop:
                    del _STREAMS[sid]
            METRICS.count("sse_connections_active", -1)
            thread.join(timeout=5)

    def _pair_data(self) -> None:
        servers = [item["url"] for item in local_endpoints()]
        tunnel = HERE / "tunnel_url.txt"
        if tunnel.is_file():
            url = tunnel.read_text(encoding="utf-8").strip().rstrip("/")
            if url.startswith("https://"):
                servers.append(url)
        payload = {"type": "dsh-remote-pair", "v": 1, "token": TOKEN, "servers": servers}
        self.send_json({"ok": True, "servers": servers, "token": TOKEN, "payload": json.dumps(payload, ensure_ascii=False),
                        "qr": qrcodegen.QrCode(json.dumps(payload, ensure_ascii=False)).data_uri()})

    def _pair_page(self) -> None:
        page = """<!doctype html><html lang=zh-CN><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>
<title>DSH Remote 配对</title><style>body{font:16px system-ui;background:#f4f6fa;color:#172033;max-width:680px;margin:40px auto;padding:20px}section{background:white;border-radius:20px;padding:28px;box-shadow:0 8px 30px #2341}img{display:block;width:min(100%,360px);margin:20px auto}code,button{font:inherit}code{display:block;overflow-wrap:anywhere;background:#eef2f8;padding:12px;border-radius:8px;margin:8px 0}button{border:0;background:#356fe5;color:white;padding:12px 18px;border-radius:10px;margin:5px;cursor:pointer}input{width:100%;padding:10px;box-sizing:border-box}</style></head><body><section><h1>DSH Remote</h1><p>在 Android 客户端中选择“扫码连接”，或复制服务器地址和令牌。</p><img id=qr alt=配对二维码><div id=servers></div><h3>令牌</h3><code id=token></code><button onclick=copyToken()>复制令牌</button><p>请勿将二维码或令牌发送给不受信任的人。</p></section><script>
let token='';async function load(){let r=await fetch('?data=1');let d=await r.json();token=d.token;document.getElementById('qr').src=d.qr;document.getElementById('token').textContent=token;for(const s of d.servers){let c=document.createElement('code');c.textContent=s;document.getElementById('servers').appendChild(c);let b=document.createElement('button');b.textContent='复制服务器地址';b.onclick=()=>navigator.clipboard.writeText(s);document.getElementById('servers').appendChild(b)}}function copyToken(){navigator.clipboard.writeText(token)}load().catch(e=>document.body.textContent=e)</script></body></html>"""
        self.send_bytes(page.encode("utf-8"), "text/html; charset=utf-8")


def _totp(secret: str) -> str:
    import base64
    normalized = secret.strip().replace(" ", "").upper()
    key = base64.b32decode(normalized + "=" * (-len(normalized) % 8))
    counter = int(time.time() // 30)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7fffffff) % 1000000:06d}"


def base64_decode(value: str) -> bytes:
    import base64
    if value.startswith("data:") and "," in value:
        value = value.split(",", 1)[1]
    return base64.b64decode(value, validate=True)


def configure_logging() -> None:
    logger = logging.getLogger("bridge")
    logger.setLevel(logging.INFO)
    handler = RotatingFileHandler(HERE / "bridge.out.log", maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)


def start_tunnel() -> None:
    executable = HERE / "cloudflared.exe"
    if os.environ.get("DSH_LAN_ONLY") == "1" or not executable.is_file():
        return
    url_file = HERE / "tunnel_url.txt"
    def run() -> None:
        process = subprocess.Popen([str(executable), "tunnel", "--url", f"http://127.0.0.1:{PORT}", "--no-autoupdate"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                   creationflags=CREATE_NO_WINDOW)
        if process.stderr is None:
            return
        for line in process.stderr:
            match = re.search(r"https://[-a-z0-9]+\.trycloudflare\.com", line)
            if match:
                global TUNNEL_HOST
                TUNNEL_HOST = urlparse(match.group(0)).hostname or ""
                _atomic_text(url_file, match.group(0) + "\n")
    threading.Thread(target=run, name="cloudflared", daemon=True).start()


def _atomic_text(path: Path, text: str) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def main() -> None:
    configure_logging()
    if os.environ.get("DSH_FREELANE") == "1" and (HERE / "freelane.py").is_file():
        subprocess.Popen([sys.executable, str(HERE / "freelane.py")], creationflags=CREATE_NO_WINDOW)
    start_tunnel()
    _init_rpc_cache()
    _prewarm_caches()
    server = BridgeServer(("0.0.0.0", PORT), Handler)
    def stop(_signum: int = 0, _frame: Any = None) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()
    signal.signal(signal.SIGTERM, stop)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, stop)
    try:
        server.serve_forever(poll_interval=.5)
    except KeyboardInterrupt:
        pass
    finally:
        SHELL.close()
        kimibackend.KIMI.stop()
        server.server_close()


if __name__ == "__main__":
    main()
