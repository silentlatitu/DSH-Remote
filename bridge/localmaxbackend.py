# SPDX-License-Identifier: Apache-2.0
"""LocalMaxxer ("LocalMax") backend for DSH Remote.

LocalMaxxer 0.3.0 has **no HTTP API**. Its Electron main process starts
``resources/engine/lmx-engine.exe serve --parent-pid <pid>`` and talks to it
over stdin/stdout with *length-prefixed JSON frames*::

    [4 bytes little-endian payload length][UTF-8 JSON object] x N

The engine answers ``hello``/``recommend``/``memory`` and runs chat with
``generate``. Chat events are ``gen_start``, ``gen_progress``, ``tokens``
(``text``/``count``/``think``/``think_done``/``redo``), ``done`` and
``error``; generation is stopped with ``cancel``.  There is no OpenAI
compatible endpoint and no listening socket -- the only way for another
process to use LocalMaxxer is to spawn its engine and speak that protocol.

This module does exactly that: it owns a private ``lmx-engine`` child process
(bound to the bridge's PID via ``--parent-pid``), maps the LocalMaxxer engine
events to the DSH Remote SSE frames (``turn/start``, ``delta``,
``reasoning``, ``tool/call``, ``tool/result``, ``error``, ``turn/end``) and
keeps DSH Remote sessions on disk in
``$DSH_DATA_DIR/localmax-sessions.json``.

Notes / limits
----------------
* Chat only. Requests are sent with ``plain: true`` so LocalMaxxer's own
  agent/tool loop (which uses its own workspace/permission system) is off.
* Only one generation can run at a time: the engine has one loaded model and
  the LocalMaxxer UI never runs two answers at once either.
* Starting this backend loads a *second* engine process at the OS level; do
  not make LocalMaxxer load the same model from its own UI at the same time
  (the GPU/RAM budget is sized for one loaded model).
* Public functions mirror :mod:`kimibackend` so bridge.py can dispatch to
  this module whereever it currently dispatches to Kimi.
"""
from __future__ import annotations

import atexit
import copy
import json
import os
from pathlib import Path
import queue
import struct
import subprocess
import threading
import time
from typing import Any, Iterator
import uuid

import dshapi

CREATE_NO_WINDOW = 0x08000000
MAX_FRAME = 16 * 1024 * 1024
DEFAULT_CONTEXT = 4096
DEFAULT_EFFORT = "high"
BACKEND_ID = "localmax"
GROUP_ID = "localmax"
GROUP_NAME = "LocalMax / 本地 AI"
PROMPT_CHARS_LIMIT = 200_000


# ---------------------------------------------------------------------------
# Where LocalMaxxer lives
# ---------------------------------------------------------------------------

def engine_path() -> Path | None:
    """Return the lmx-engine executable, or None when LocalMaxxer is absent."""
    explicit = os.environ.get("LOCALMAX_ENGINE", "").strip()
    if explicit:
        candidate = Path(explicit)
        return candidate if candidate.is_file() else None
    candidates: list[Path] = []
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA", "")
        if local:
            candidates.append(Path(local) / "Programs" / "LocalMaxxer" / "resources" / "engine" / "lmx-engine.exe")
            candidates.append(Path(local) / "LocalMaxxer" / "resources" / "engine" / "lmx-engine.exe")
        for base in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")):
            if base:
                candidates.append(Path(base) / "LocalMaxxer" / "resources" / "engine" / "lmx-engine.exe")
    elif os.name == "darwin":
        candidates.append(Path("/Applications/LocalMaxxer.app/Contents/Resources/engine/lmx-engine"))
        candidates.append(Path.home() / "Applications" / "LocalMaxxer.app" / "Contents" / "Resources" / "engine" / "lmx-engine")
    else:
        candidates.append(Path("/opt/LocalMaxxer/resources/engine/lmx-engine"))
        candidates.append(Path("/usr/lib/LocalMaxxer/resources/engine/lmx-engine"))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def models_dir() -> Path:
    """The LocalMaxxer model directory (settings.json ``modelsDir``)."""
    explicit = os.environ.get("LOCALMAX_MODELS_DIR", "").strip()
    if explicit:
        return Path(explicit)
    appdata = os.environ.get("APPDATA", "")
    if appdata:
        try:
            raw = json.loads((Path(appdata) / "LocalMaxxer" / "settings.json").read_text(encoding="utf-8"))
            configured = raw.get("modelsDir") if isinstance(raw, dict) else None
            if isinstance(configured, str) and configured.strip():
                return Path(configured)
        except (OSError, ValueError):
            pass
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        return Path(local) / "LocalMaxxer" / "models"
    if os.name == "darwin":
        return Path.home() / "Library" / "Application Support" / "LocalMaxxer" / "models"
    return Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))) / "LocalMaxxer" / "models"


def available() -> bool:
    """Cheap probe used by /api/backend: is the LocalMaxxer engine installed?"""
    return engine_path() is not None


# ---------------------------------------------------------------------------
# Engine transport: 4-byte LE length + JSON, over the child's stdout/stdin
# ---------------------------------------------------------------------------

_ENGINE_EXIT: dict[str, Any] = {"type": "__engine_exit__"}


def _read_exact(stream: Any, length: int) -> bytes | None:
    chunks: list[bytes] = []
    remaining = length
    while remaining > 0:
        chunk = stream.read(remaining)
        if not chunk:
            return None
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


class LocalMaxxEngine:
    """Owns one ``lmx-engine serve`` child and demultiplexes its frames."""

    def __init__(self, executable: str | os.PathLike[str] | None = None,
                 models: str | os.PathLike[str] | None = None,
                 argv: list[str] | None = None) -> None:
        self.executable = Path(executable) if executable is not None else None
        self._models_override = Path(models) if models is not None else None
        self._argv = list(argv) if argv else None
        self.lock = threading.RLock()
        self.start_lock = threading.Lock()
        self.write_lock = threading.Lock()
        self.process: subprocess.Popen[bytes] | None = None
        self.version = ""
        self._ready = threading.Event()
        self._pending: dict[str, queue.Queue[dict[str, Any]]] = {}
        self._subscribers: dict[str, queue.Queue[dict[str, Any]]] = {}
        self._stderr: list[str] = []
        self._counter = 0

    # -- discovery ---------------------------------------------------------
    def engine_exe(self) -> Path | None:
        if self.executable is not None:
            return self.executable if self.executable.is_file() else None
        return engine_path()

    def model_dir(self) -> Path:
        return self._models_override if self._models_override is not None else models_dir()

    def available(self) -> bool:
        return self._argv is not None or self.engine_exe() is not None

    # -- lifecycle ---------------------------------------------------------
    def _spawn_locked(self) -> None:
        exe = self.engine_exe()
        if self._argv is not None:
            command = list(self._argv)
        elif exe is not None:
            command = [str(exe)]
        else:
            raise dshapi.DshError(
                "LocalMaxxer 引擎未安装（找不到 lmx-engine.exe，可设 LOCALMAX_ENGINE）",
                "localmax_unavailable",
            )
        command += ["serve", "--parent-pid", str(os.getpid())]
        environment = os.environ.copy()
        environment["LMX_MODELS"] = str(self.model_dir())
        environment.setdefault("LMX_ALLCORES", "1")
        self._stderr = []
        self._ready.clear()
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=environment,
                creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        except OSError as exc:
            raise dshapi.DshError(f"LocalMaxxer 引擎启动失败: {exc}", "localmax_unavailable") from exc
        self.process = process
        self.version = ""
        threading.Thread(target=self._read_loop, args=(process,), name="localmax-engine-stdout", daemon=True).start()
        threading.Thread(target=self._stderr_loop, args=(process,), name="localmax-engine-stderr", daemon=True).start()

    def ensure_started(self) -> None:
        with self.start_lock:
            process = self.process
            if process is None or process.poll() is not None:
                self._spawn_locked()
            ready = self._ready
        deadline = time.monotonic() + 20
        while not ready.wait(timeout=0.2):
            with self.lock:
                current = self.process
            if current is None or current.poll() is not None:
                break
            if time.monotonic() >= deadline:
                break
        if not ready.is_set():
            detail = self._stderr_tail()
            raise dshapi.DshError("LocalMaxxer 引擎没有就绪" + (f": {detail}" if detail else ""),
                                  "localmax_unavailable")

    def _stderr_loop(self, process: subprocess.Popen[bytes]) -> None:
        stream = process.stderr
        if stream is None:
            return
        try:
            for line in iter(stream.readline, b""):
                text = line.decode("utf-8", "replace").rstrip()
                if text:
                    self._stderr.append(text)
                    del self._stderr[:-30]
        except (OSError, ValueError):
            pass

    def _stderr_tail(self) -> str:
        with self.lock:
            return " | ".join(self._stderr[-3:])[:400]

    def _read_loop(self, process: subprocess.Popen[bytes]) -> None:
        stream = process.stdout
        try:
            while stream is not None:
                header = _read_exact(stream, 4)
                if not header:
                    break
                length = struct.unpack("<I", header)[0]
                if length > MAX_FRAME:
                    with self.lock:
                        self._stderr.append(f"engine sent an oversized frame ({length} bytes)")
                    break
                body = _read_exact(stream, length) if length else b"{}"
                if body is None:
                    break
                try:
                    message = json.loads(body.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    continue
                if isinstance(message, dict):
                    self._dispatch(message)
        except (OSError, ValueError):
            pass
        finally:
            with self.lock:
                if self.process is process:
                    self.process = None
                self._ready.clear()
                pending = list(self._pending.values())
                subscribers = list(self._subscribers.values())
            for inbox in pending + subscribers:
                inbox.put(dict(_ENGINE_EXIT))

    def _dispatch(self, message: dict[str, Any]) -> None:
        kind = str(message.get("type") or "")
        identifier = message.get("id")
        with self.lock:
            if kind == "hello" and not identifier:
                self.version = str(message.get("version") or "")
                self._ready.set()
            inbox = self._pending.get(identifier) if isinstance(identifier, str) else None
            subscriber = self._subscribers.get(identifier) if isinstance(identifier, str) else None
        if inbox is not None:
            inbox.put(message)
        if subscriber is not None:
            subscriber.put(message)

    # -- sending -----------------------------------------------------------
    def _new_id(self, prefix: str) -> str:
        with self.lock:
            self._counter += 1
            return f"dsh-{prefix}-{self._counter}-{uuid.uuid4().hex[:6]}"

    def send(self, message: dict[str, Any]) -> bool:
        body = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(body) > MAX_FRAME:
            raise dshapi.DshError("LocalMaxxer 请求太大（超过 16MB 帧限制）", "localmax_error")
        with self.write_lock:
            process = self.process
            if process is None or process.poll() is not None or process.stdin is None:
                raise dshapi.DshError("LocalMaxxer 引擎没有在运行", "localmax_unavailable")
            try:
                process.stdin.write(struct.pack("<I", len(body)) + body)
                process.stdin.flush()
            except (OSError, ValueError) as exc:
                raise dshapi.DshError(f"LocalMaxxer 引擎写入失败: {type(exc).__name__}", "localmax_unavailable") from exc
        return True

    def request(self, message: dict[str, Any], types: set[str] | tuple[str, ...], timeout: float = 30.0) -> dict[str, Any]:
        """Send one request and wait for a response whose type is in *types*."""
        self.ensure_started()
        payload = dict(message)
        identifier = payload.get("id")
        if not isinstance(identifier, str) or not identifier:
            identifier = self._new_id("req")
            payload["id"] = identifier
        inbox: queue.Queue[dict[str, Any]] = queue.Queue()
        with self.lock:
            self._pending[identifier] = inbox
        try:
            self.send(payload)
            deadline = time.monotonic() + max(0.1, timeout)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise dshapi.DshError("LocalMaxxer 引擎响应超时", "localmax_unavailable")
                try:
                    reply = inbox.get(timeout=min(remaining, 0.5))
                except queue.Empty:
                    process = self.process
                    if process is None or process.poll() is not None:
                        raise dshapi.DshError("LocalMaxxer 引擎已退出", "localmax_unavailable") from None
                    continue
                kind = reply.get("type")
                if kind == "__engine_exit__":
                    raise dshapi.DshError("LocalMaxxer 引擎已退出", "localmax_unavailable")
                if kind in types:
                    return reply
                if kind == "error":
                    raise dshapi.DshError(str(reply.get("message") or "LocalMaxxer error"), "localmax_error")
        finally:
            with self.lock:
                self._pending.pop(identifier, None)

    def subscribe(self, identifier: str) -> queue.Queue[dict[str, Any]]:
        inbox: queue.Queue[dict[str, Any]] = queue.Queue()
        with self.lock:
            self._subscribers[identifier] = inbox
        return inbox

    def unsubscribe(self, identifier: str) -> None:
        with self.lock:
            self._subscribers.pop(identifier, None)

    def stop(self) -> None:
        with self.start_lock:
            process, self.process = self.process, None
            self._ready.clear()
        if process is None:
            return
        try:
            if process.poll() is None and process.stdin is not None:
                body = json.dumps({"type": "shutdown"}).encode("utf-8")
                process.stdin.write(struct.pack("<I", len(body)) + body)
                process.stdin.flush()
                process.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
        for stream in (process.stdout, process.stderr):
            try:
                if stream is not None:
                    stream.close()
            except (OSError, ValueError):
                pass


ENGINE = LocalMaxxEngine()
atexit.register(ENGINE.stop)


# ---------------------------------------------------------------------------
# Session store (JSON on disk, single process)
# ---------------------------------------------------------------------------

def _data_dir() -> Path:
    explicit = os.environ.get("LOCALMAX_DATA_DIR", "").strip()
    if explicit:
        return Path(explicit)
    configured = os.environ.get("DSH_DATA_DIR", "").strip()
    if configured:
        return Path(configured)
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        return Path(local) / "DSH-Remote"
    return Path.home() / ".dsh-remote"


STORE_FILE = _data_dir() / "localmax-sessions.json"

_LOCK = threading.RLock()
_SESSIONS: dict[str, dict[str, Any]] = {}
_RUNTIMES: dict[str, "_Runtime"] = {}
_LOADED = False
_ACTIVE: dict[str, str] = {}
_PERSIST_KEYS = ("id", "title", "cwd", "createdAt", "updatedAt", "model", "reasoningEffort", "permission",
                 "preset", "archived", "pinned", "messages", "nextSeq", "stats")


class _Runtime:
    """In-memory stream/state for one session (never persisted)."""

    __slots__ = ("cond", "running", "gen_id", "cancel_requested", "seq", "frames")

    def __init__(self) -> None:
        self.cond = threading.Condition()
        self.running = False
        self.gen_id: str | None = None
        self.cancel_requested = False
        self.seq = 0
        self.frames: list[dict[str, Any]] = []


def _now() -> int:
    return int(time.time() * 1000)


def _runtime(sid: str) -> _Runtime:
    with _LOCK:
        runtime = _RUNTIMES.get(sid)
        if runtime is None:
            runtime = _Runtime()
            _RUNTIMES[sid] = runtime
        return runtime


def _normalize_message(item: Any, fallback_seq: int) -> dict[str, Any] | None:
    if not isinstance(item, dict) or item.get("role") not in {"user", "assistant"}:
        return None
    try:
        seq = int(item.get("seq", fallback_seq))
    except (TypeError, ValueError):
        seq = fallback_seq
    row: dict[str, Any] = {
        "role": item["role"],
        "seq": seq,
        "messageId": str(item.get("messageId") or uuid.uuid4().hex),
        "text": str(item.get("text") or ""),
        "reasoning": str(item.get("reasoning") or ""),
        "images": item.get("images") if isinstance(item.get("images"), list) else [],
        "files": item.get("files") if isinstance(item.get("files"), list) else [],
        "tools": item.get("tools") if isinstance(item.get("tools"), list) else [],
        "createdAt": item.get("createdAt") if isinstance(item.get("createdAt"), (int, float)) else _now(),
    }
    if item.get("requestId"):
        row["requestId"] = str(item["requestId"])
    if item.get("cancelled"):
        row["cancelled"] = True
    if isinstance(item.get("stats"), dict):
        row["stats"] = item["stats"]
    if item.get("error"):
        row["error"] = str(item["error"])
    return row


def _normalize_session(item: Any) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    sid = str(item.get("id") or "")
    if not sid.startswith("localmax_"):
        return None
    messages = []
    for index, raw in enumerate(item.get("messages") or []):
        row = _normalize_message(raw, index + 1)
        if row is not None:
            messages.append(row)
    messages.sort(key=lambda row: row["seq"])
    next_seq = max([row["seq"] for row in messages] + [0]) + 1
    now = _now()
    return {
        "id": sid,
        "title": str(item.get("title") or "LocalMax 新会话"),
        "cwd": str(item.get("cwd") or ""),
        "createdAt": item.get("createdAt") if isinstance(item.get("createdAt"), (int, float)) else now,
        "updatedAt": item.get("updatedAt") if isinstance(item.get("updatedAt"), (int, float)) else now,
        "model": str(item.get("model") or ""),
        "reasoningEffort": str(item.get("reasoningEffort") or DEFAULT_EFFORT),
        "permission": str(item.get("permission") or "auto"),
        "preset": str(item.get("preset") or ""),
        "archived": bool(item.get("archived", False)),
        "pinned": bool(item.get("pinned", False)),
        "messages": messages,
        "nextSeq": next_seq,
        "stats": item.get("stats") if isinstance(item.get("stats"), dict) else {},
    }


def _load_locked() -> None:
    global _LOADED
    if _LOADED:
        return
    _LOADED = True
    try:
        raw = json.loads(STORE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    items: Any = raw.get("sessions") if isinstance(raw, dict) else raw
    if isinstance(items, dict):
        items = list(items.values())
    if not isinstance(items, list):
        return
    for item in items:
        session = _normalize_session(item)
        if session is not None:
            _SESSIONS[session["id"]] = session


def _save_locked() -> None:
    payload = {"version": 1, "sessions": {sid: {key: session.get(key) for key in _PERSIST_KEYS}
                                           for sid, session in _SESSIONS.items()}}
    try:
        STORE_FILE.parent.mkdir(parents=True, exist_ok=True)
        temporary = STORE_FILE.with_name(STORE_FILE.name + ".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, STORE_FILE)
    except OSError:
        pass


def reset_state() -> None:
    """Drop every in-memory session/cache. Tests call this after moving STORE_FILE."""
    global _LOADED
    with _LOCK:
        _SESSIONS.clear()
        _RUNTIMES.clear()
        _ACTIVE.clear()
        _LOADED = False
        _CATALOG["at"] = 0.0
        _CATALOG["value"] = None


def _require(sid: str) -> dict[str, Any]:
    with _LOCK:
        _load_locked()
        session = _SESSIONS.get(sid)
        if session is None:
            raise dshapi.DshError("LocalMax 会话不存在", "not_found")
        return session


def _row(session: dict[str, Any], runtime: _Runtime | None = None) -> dict[str, Any]:
    running = bool(runtime.running) if runtime is not None else False
    return {
        "id": session["id"],
        "title": session.get("title") or "LocalMax 新会话",
        "cwd": session.get("cwd") or "",
        "running": running,
        "updatedAt": session.get("updatedAt") or 0,
        "model": session.get("model") or "",
        "permission": session.get("permission") or "auto",
        "pinned": bool(session.get("pinned", False)),
        "archived": bool(session.get("archived", False)),
        "backend": BACKEND_ID,
    }


# ---------------------------------------------------------------------------
# Model catalog
# ---------------------------------------------------------------------------

_CATALOG: dict[str, Any] = {"at": 0.0, "value": None}
_CATALOG_TTL = 20.0


def _recommend_plan() -> dict[str, Any]:
    reply = ENGINE.request({"type": "recommend"}, {"plan"}, timeout=40)
    plan = reply.get("plan")
    if not isinstance(plan, dict):
        raise dshapi.DshError("LocalMaxxer 没有返回模型方案", "localmax_error")
    return plan


def _downloaded_ids(hello: dict[str, Any]) -> set[str]:
    result: set[str] = set()
    for item in hello.get("downloaded") or []:
        if isinstance(item, str):
            result.add(item)
        elif isinstance(item, dict):
            value = item.get("id") or item.get("model")
            if isinstance(value, str):
                result.add(value)
    return result


def _catalog(force: bool = False) -> dict[str, Any]:
    """Build (and cache) the catalog from engine ``recommend`` + ``hello``."""
    now = time.monotonic()
    with _LOCK:
        cached = _CATALOG["value"]
        if not force and isinstance(cached, dict) and now - float(_CATALOG["at"]) < _CATALOG_TTL:
            return cached
    plan = _recommend_plan()
    hello = ENGINE.request({"type": "hello"}, {"hello"}, timeout=20)
    downloaded = _downloaded_ids(hello)
    models: list[dict[str, Any]] = []
    for item in plan.get("models") or []:
        if not isinstance(item, dict) or not item.get("id") or item.get("runs") is False:
            continue
        model_id = str(item["id"])
        ready = model_id in downloaded
        try:
            context = int(item.get("context_max") or item.get("context_max_model") or DEFAULT_CONTEXT)
        except (TypeError, ValueError):
            context = DEFAULT_CONTEXT
        description = f"LocalMaxxer 本地模型 · 上下文 {context} tokens"
        if not ready:
            description += " · 尚未下载（请先在 LocalMaxxer 中下载）"
        reasoning_effort = "high"
        models.append({
            "id": model_id,
            "name": str(item.get("name") or item.get("short") or model_id),
            "description": description,
            "reasoning": {
                "efforts": [{"id": "high", "name": "思考"}, {"id": "off", "name": "直接回答"}],
                "defaultEffort": reasoning_effort,
            },
            "downloaded": ready,
            "context": context,
            "tools": False,
        })
    models.sort(key=lambda row: not row["downloaded"])
    value = {"groups": [{"id": GROUP_ID, "name": GROUP_NAME, "models": models}]}
    with _LOCK:
        _CATALOG["at"] = time.monotonic()
        _CATALOG["value"] = value
    return value


def model_catalog() -> dict[str, Any]:
    """Return the LocalMax group, in the same shape as kimibackend.model_catalog()."""
    try:
        return copy.deepcopy(_catalog())
    except dshapi.DshError:
        raise
    except Exception as exc:  # noqa: BLE001 - /api/dsh/context must keep working for other backends
        raise dshapi.DshError(f"LocalMaxxer 模型目录读取失败: {type(exc).__name__}", "localmax_unavailable") from exc


def _catalog_models() -> list[dict[str, Any]]:
    catalog = _catalog()
    groups = catalog.get("groups") or []
    if groups and isinstance(groups[0], dict):
        return list(groups[0].get("models") or [])
    return []


def _default_model() -> str:
    models = _catalog_models()
    if not models:
        raise dshapi.DshError("还没有可用的 LocalMax 模型；请先在 LocalMaxxer 中下载模型", "localmax_no_model")
    for model in models:
        if model.get("downloaded"):
            return str(model["id"])
    return str(models[0]["id"])


def _context_for(model: str) -> int:
    try:
        for item in _catalog_models():
            if item.get("id") == model:
                return int(item.get("context") or DEFAULT_CONTEXT)
    except (dshapi.DshError, TypeError, ValueError):
        pass
    return DEFAULT_CONTEXT


# ---------------------------------------------------------------------------
# Session API
# ---------------------------------------------------------------------------

def sessions(limit: int = 60, archived: str = "all") -> list[dict[str, Any]]:
    """LocalMax sessions from the JSON store (never starts the engine)."""
    with _LOCK:
        _load_locked()
        rows = []
        for session in _SESSIONS.values():
            if archived == "exclude" and session.get("archived"):
                continue
            if archived == "only" and not session.get("archived"):
                continue
            rows.append(_row(session, _RUNTIMES.get(session["id"])))
    rows.sort(key=lambda row: (not row["pinned"], -float(row.get("updatedAt") or 0)))
    return rows[:max(0, int(limit))]


def create(cwd: str = "", agent_preset: str = "") -> dict[str, Any]:
    sid = "localmax_" + uuid.uuid4().hex
    now = _now()
    session = {
        "id": sid,
        "title": "LocalMax 新会话",
        "cwd": (cwd or "").strip() or str(Path.home()),
        "createdAt": now,
        "updatedAt": now,
        "model": "",
        "reasoningEffort": DEFAULT_EFFORT,
        "permission": "auto",
        "preset": agent_preset or "",
        "archived": False,
        "pinned": False,
        "messages": [],
        "nextSeq": 1,
        "stats": {},
    }
    with _LOCK:
        _load_locked()
        _SESSIONS[sid] = session
        _save_locked()
    return _row(session)


def messages(sid: str, limit: int = 60, before: str | int | None = None) -> tuple[list[dict[str, Any]], bool]:
    session = _require(sid)
    with _LOCK:
        rows = list(session["messages"])
    if before not in (None, ""):
        try:
            cutoff = int(before)
        except (TypeError, ValueError):
            cutoff = None
        if cutoff is not None:
            rows = [row for row in rows if int(row.get("seq") or 0) < cutoff]
    limit = max(1, int(limit or 60))
    has_more = len(rows) > limit
    return copy.deepcopy(rows[-limit:]), has_more


def state(sid: str) -> dict[str, Any]:
    session = _require(sid)
    runtime = _runtime(sid)
    with runtime.cond:
        running = runtime.running
    return {"running": running, "active": running, "activity": "turn" if running else "idle",
            "model": session.get("model") or "", "reasoningEffort": session.get("reasoningEffort") or DEFAULT_EFFORT}


def stats(sid: str) -> dict[str, Any]:
    session = _require(sid)
    runtime = _runtime(sid)
    with runtime.cond:
        running = runtime.running
    result: dict[str, Any] = {}
    last = session.get("stats")
    if isinstance(last, dict):
        result.update(last)
    result.update({
        "backend": BACKEND_ID,
        "model": session.get("model") or "",
        "reasoningEffort": session.get("reasoningEffort") or DEFAULT_EFFORT,
        "messages": len(session["messages"]),
        "turns": sum(1 for row in session["messages"] if row.get("role") == "assistant"),
        "running": running,
    })
    return result


def _normalize_effort(value: str) -> str:
    value = (value or "").strip().lower()
    if value in {"off", "none", "minimal", "disabled"}:
        return "off"
    if value in {"high", "low", "medium", "max", "on"}:
        return "high"
    return ""


def select_model(sid: str, model: str, reasoning_effort: str = "") -> dict[str, Any]:
    session = _require(sid)
    model = (model or "").strip()
    if model.startswith(f"{GROUP_ID}/"):
        model = model[len(GROUP_ID) + 1:]
    with _LOCK:
        if model:
            session["model"] = model
        effort = _normalize_effort(reasoning_effort)
        if effort:
            session["reasoningEffort"] = effort
        session["updatedAt"] = _now()
        _save_locked()
    return {"backend": BACKEND_ID, "provider": GROUP_ID, "model": session.get("model") or "",
            "reasoningEffort": session.get("reasoningEffort") or DEFAULT_EFFORT, "appliesTo": "session"}


def select_permission(sid: str, preset: str) -> dict[str, Any]:
    if preset not in {"auto", "yolo", "manual"}:
        raise dshapi.DshError("LocalMax 权限只能是 auto", "rpc_error")
    session = _require(sid)
    with _LOCK:
        session["permission"] = preset
        _save_locked()
    return {"backend": BACKEND_ID, "permission": preset}


def rename(sid: str, title: str) -> dict[str, Any]:
    session = _require(sid)
    title = (title or "").strip()[:500] or "LocalMax 新会话"
    with _LOCK:
        session["title"] = title
        session["updatedAt"] = _now()
        _save_locked()
    return {"ok": True, "id": sid, "title": title}


def archive(sid: str, on: bool) -> dict[str, Any]:
    session = _require(sid)
    with _LOCK:
        session["archived"] = bool(on)
        session["updatedAt"] = _now()
        _save_locked()
    return {"ok": True, "id": sid, "archived": bool(on)}


def pin(sid: str, on: bool) -> dict[str, Any]:
    session = _require(sid)
    with _LOCK:
        session["pinned"] = bool(on)
        _save_locked()
    return {"ok": True, "id": sid, "pinned": bool(on)}


def search(query: str) -> list[dict[str, Any]]:
    needle = (query or "").strip().casefold()
    if not needle:
        return []
    result: list[dict[str, Any]] = []
    with _LOCK:
        _load_locked()
        for session in _SESSIONS.values():
            haystack = " ".join([session.get("title") or ""] + [str(row.get("text") or "") for row in session["messages"]])
            if needle in haystack.casefold():
                result.append(_row(session, _RUNTIMES.get(session["id"])))
    result.sort(key=lambda row: -float(row.get("updatedAt") or 0))
    return result[:100]


def last_user_text(sid: str) -> str:
    rows, _ = messages(sid, 500)
    for row in reversed(rows):
        if row.get("role") == "user" and row.get("text"):
            return str(row["text"])
    raise dshapi.DshError("No user message to retry", "no_user_message")


def export_conversation(sid: str) -> str:
    rows, _ = messages(sid, 500)
    lines: list[str] = []
    for row in rows:
        role = str(row.get("role") or "").upper()
        if row.get("reasoning"):
            lines.extend([f"[{role} THINKING]", str(row["reasoning"]), ""])
        lines.extend([f"[{role}]", str(row.get("text") or ""), ""])
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Prompt / streaming
# ---------------------------------------------------------------------------

def _emit(sid: str, frame: dict[str, Any]) -> None:
    runtime = _runtime(sid)
    with runtime.cond:
        runtime.seq += 1
        value = dict(frame)
        value["seq"] = runtime.seq
        runtime.frames.append(value)
        runtime.cond.notify_all()


def _title_from(text: str) -> str:
    title = " ".join(str(text or "").split())
    return title[:48] or "LocalMax 新会话"


def _history_for_engine(session: dict[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for row in session["messages"]:
        role = row.get("role")
        if role not in {"user", "assistant", "system"}:
            continue
        text = str(row.get("text") or "")
        if not text:
            continue
        result.append({"role": role, "content": text})
    return result


def prompt(sid: str, text: str, request_id: str = "", mode: str = "queue",
           images: list[Any] | None = None, files: list[Any] | None = None) -> dict[str, Any]:
    """Accept a user message, add it to history and start the engine thread."""
    text = str(text or "")
    with _LOCK:
        _load_locked()
        session = _SESSIONS.get(sid)
        if session is None:
            raise dshapi.DshError("LocalMax 会话不存在", "not_found")
        runtime = _runtime(sid)
        if runtime.running or _ACTIVE:
            raise dshapi.DshError("LocalMax 还在回答上一个问题，请稍候或先停止", "busy")
        if images or files:
            raise dshapi.DshError("LocalMax 后端暂不支持图片或文件附件", "attachment_not_supported")
        if not text.strip():
            raise dshapi.DshError("Message is empty", "rpc_error")
        if len(text) > PROMPT_CHARS_LIMIT:
            raise dshapi.DshError("Message is too long for LocalMax", "rpc_error")
        model = str(session.get("model") or "")
    if not model:
        model = _default_model()
    context = _context_for(model)
    with _LOCK:
        if runtime.running or _ACTIVE:
            raise dshapi.DshError("LocalMax 还在回答上一个问题，请稍候或先停止", "busy")
        now = _now()
        if not session["messages"] or session.get("title") in {"", "LocalMax 新会话", "LocalMax 会话"}:
            session["title"] = _title_from(text)
        session["model"] = model
        request_id = request_id or uuid.uuid4().hex
        message: dict[str, Any] = {
            "role": "user",
            "seq": session["nextSeq"],
            "messageId": request_id,
            "requestId": request_id,
            "text": text,
            "reasoning": "",
            "images": [],
            "files": [],
            "tools": [],
            "createdAt": now,
        }
        session["messages"].append(message)
        session["nextSeq"] += 1
        session["updatedAt"] = now
        gen_id = "lmx-" + uuid.uuid4().hex[:24]
        _ACTIVE["sid"] = sid
        _ACTIVE["gen"] = gen_id
        with runtime.cond:
            runtime.running = True
            runtime.gen_id = gen_id
            runtime.cancel_requested = False
            runtime.frames = []
        effort = _normalize_effort(str(session.get("reasoningEffort") or "")) or DEFAULT_EFFORT
        _save_locked()
    thread = threading.Thread(target=_generation, args=(sid, gen_id, model, effort, context),
                              name=f"localmax-gen-{sid[-8:]}", daemon=True)
    thread.start()
    return {"accepted": True, "requestId": request_id, "mode": mode or "queue"}


def _generation(sid: str, gen_id: str, model: str, effort: str, context: int) -> None:
    runtime = _runtime(sid)
    answer_parts: list[str] = []
    reasoning_parts: list[str] = []
    stats: dict[str, Any] = {}
    cancelled = False
    error = ""
    completed = False
    subscription: queue.Queue[dict[str, Any]] | None = None
    try:
        _emit(sid, {"type": "turn/start", "data": {"id": gen_id, "model": model}})
        ENGINE.ensure_started()
        subscription = ENGINE.subscribe(gen_id)
        session = _require(sid)
        request = {
            "type": "generate",
            "id": gen_id,
            "chat": sid,
            "messages": _history_for_engine(session),
            "effort": effort,
            "model": model,
            "context": context,
            "plain": True,
        }
        ENGINE.send(request)
        while True:
            try:
                message = subscription.get(timeout=0.5)
            except queue.Empty:
                continue
            kind = str(message.get("type") or "")
            if kind == "__engine_exit__":
                raise dshapi.DshError("LocalMaxxer 引擎已退出", "localmax_unavailable")
            if kind == "tokens":
                piece = str(message.get("text") or "")
                if message.get("think"):
                    if piece:
                        reasoning_parts.append(piece)
                        _emit(sid, {"type": "reasoning", "text": piece})
                elif piece:
                    answer_parts.append(piece)
                    _emit(sid, {"type": "delta", "text": piece})
            elif kind == "done":
                if isinstance(message.get("stats"), dict):
                    stats = message["stats"]
                cancelled = bool(message.get("cancelled"))
                completed = True
                break
            elif kind == "error":
                error = str(message.get("message") or "LocalMaxxer error")
                break
            elif kind in {"tool_prep", "tool_call", "tool_start", "tool_exec"}:
                data = {key: value for key, value in message.items() if key != "type"}
                _emit(sid, {"type": "tool/call", "data": data})
            elif kind == "tool_result":
                data = {key: value for key, value in message.items() if key != "type"}
                _emit(sid, {"type": "tool/result", "data": data})
            # gen_start / gen_progress / title / model_state / load_start: ignored
    except Exception as exc:  # noqa: BLE001 - surface every failure as an error frame
        error = str(exc) or type(exc).__name__
    finally:
        if subscription is not None:
            try:
                ENGINE.unsubscribe(gen_id)
            except Exception:  # noqa: BLE001
                pass
        answer = "".join(answer_parts)
        reasoning = "".join(reasoning_parts)
        with _LOCK:
            session = _SESSIONS.get(sid)
            if session is not None:
                now = _now()
                if completed or answer or reasoning or cancelled or error:
                    text = answer
                    if not text and error:
                        text = f"⚠ {error}"
                    row: dict[str, Any] = {
                        "role": "assistant",
                        "seq": session["nextSeq"],
                        "messageId": uuid.uuid4().hex,
                        "text": text,
                        "reasoning": reasoning,
                        "images": [],
                        "files": [],
                        "tools": [],
                        "createdAt": now,
                    }
                    if cancelled:
                        row["cancelled"] = True
                    if stats:
                        row["stats"] = stats
                    if error:
                        row["error"] = error
                    session["messages"].append(row)
                    session["nextSeq"] += 1
                session["updatedAt"] = now
                if stats:
                    session["stats"] = stats
                _save_locked()
            with runtime.cond:
                runtime.running = False
                runtime.gen_id = None
                runtime.cancel_requested = False
            if _ACTIVE.get("gen") == gen_id:
                _ACTIVE.clear()
        if error:
            _emit(sid, {"type": "error", "error": error})
        data: dict[str, Any] = {"cancelled": cancelled, "stats": stats, "model": model}
        if error:
            data["error"] = error
        _emit(sid, {"type": "turn/end", "data": data})


def cancel(sid: str) -> dict[str, Any]:
    _require(sid)
    runtime = _runtime(sid)
    with _LOCK:
        gen_id = runtime.gen_id if runtime.running else None
        if runtime.running:
            runtime.cancel_requested = True
    if not gen_id:
        return {"ok": True, "cancelled": False}
    ENGINE.send({"type": "cancel", "id": gen_id})
    return {"ok": True, "cancelled": True}


def follow(sid: str, stop: threading.Event | None = None) -> Iterator[dict[str, Any]]:
    """Yield DSH SSE frames until *stop* is set (or the generator is closed).

    A subscriber that arrives while a turn is running first receives that
    turn's frames from its ``turn/start`` (so reconnects do not lose text).
    When idle it waits for the next turn instead of returning: this matches
    Kimi's long-lived subscription and keeps the bridge's SSE reader alive.
    """
    _require(sid)
    runtime = _runtime(sid)
    with runtime.cond:
        if runtime.running and runtime.frames:
            last = int(runtime.frames[0]["seq"]) - 1
        else:
            last = runtime.seq
    while True:
        if stop is not None and stop.is_set():
            return
        with runtime.cond:
            pending = [frame for frame in runtime.frames if int(frame.get("seq") or 0) > last]
            if not pending:
                runtime.cond.wait(timeout=0.25)
                pending = [frame for frame in runtime.frames if int(frame.get("seq") or 0) > last]
            if pending:
                last = int(pending[-1]["seq"])
        for frame in pending:
            if stop is not None and stop.is_set():
                return
            yield copy.deepcopy(frame)


# ---------------------------------------------------------------------------
# Workspace browsing (same shape as kimibackend.ws_list/ws_read)
# ---------------------------------------------------------------------------

def _workspace_path(sid: str, path: str) -> Path:
    session = _require(sid)
    configured = str(session.get("cwd") or "").strip()
    root = Path(configured).resolve() if configured else Path.home().resolve()
    candidate = Path(path) if path else root
    if not candidate.is_absolute():
        candidate = root / candidate
    candidate = candidate.resolve()
    try:
        common = os.path.commonpath([str(root), str(candidate)])
    except ValueError:
        raise PermissionError("Path escapes the LocalMax workspace") from None
    if common != str(root):
        raise PermissionError("Path escapes the LocalMax workspace")
    return candidate


def ws_list(sid: str, path: str) -> dict[str, Any]:
    target = _workspace_path(sid, path)
    try:
        children = sorted(target.iterdir(), key=lambda item: (not item.is_dir(), item.name.casefold()))
    except OSError as exc:
        raise dshapi.DshError(f"Cannot read directory: {exc}", "not_found") from exc
    entries = []
    for child in children[:501]:
        try:
            stat = child.stat()
            is_dir = child.is_dir()
        except OSError:
            continue
        entries.append({"name": child.name, "path": str(child), "type": "directory" if is_dir else "file",
                        "directory": is_dir, "size": stat.st_size})
    return {"entries": entries[:500], "truncated": len(children) > 500}


def ws_read(sid: str, path: str) -> dict[str, Any]:
    target = _workspace_path(sid, path)
    try:
        size = target.stat().st_size
        with target.open("rb") as handle:
            raw = handle.read(200001)
    except OSError as exc:
        raise dshapi.DshError(f"Cannot read file: {exc}", "not_found") from exc
    text = raw[:200000].decode("utf-8", "replace")
    return {"text": text, "lines": text.count("\n") + bool(text), "bytes": len(raw[:200000]), "eof": size <= 200000}
