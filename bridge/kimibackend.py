# SPDX-License-Identifier: Apache-2.0
"""Kimi Code Web backend for DSH Remote."""
from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import queue
import socket
import subprocess
import threading
import time
from typing import Any, Iterator
from urllib import error, parse, request
import uuid

import dshapi
import dshstream

CREATE_NO_WINDOW = 0x08000000


class KimiWeb:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.process: subprocess.Popen[str] | None = None
        self.origin = os.environ.get("KIMI_WEB_ORIGIN", "").rstrip("/")
        self.token = os.environ.get("KIMI_WEB_TOKEN", "")
        self.ws_url = os.environ.get("KIMI_WEB_WS_URL", "")

    def ensure_started(self) -> None:
        with self.lock:
            if self.origin and self.token and (self.process is None or self.process.poll() is None):
                return
            if self.process is not None and self.process.poll() is None:
                return
            executable = shutil_which("kimi")
            if not executable:
                raise dshapi.DshError("Kimi Code CLI is not installed", "kimi_unavailable")
            arguments = [executable, "web", "--json", "--port", os.environ.get("KIMI_WEB_PORT", "58628")]
            if executable.casefold().endswith((".cmd", ".bat")):
                arguments = [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/s", "/c"] + arguments
            self.process = subprocess.Popen(
                arguments,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            lines: queue.Queue[str] = queue.Queue()
            def drain_stdout() -> None:
                if self.process and self.process.stdout:
                    for line in self.process.stdout:
                        lines.put(line)
            threading.Thread(target=drain_stdout, name="kimi-web-stdout", daemon=True).start()
            try:
                deadline = time.monotonic() + 25
                while True:
                    line = lines.get(timeout=max(.1, deadline - time.monotonic()))
                    try:
                        info = json.loads(line)
                    except ValueError:
                        continue
                    self.origin = info["origin"].rstrip("/")
                    self.token = info["token"]
                    self.ws_url = info.get("ws_url", "")
                    break
            except (queue.Empty, ValueError, KeyError) as exc:
                self.stop()
                raise dshapi.DshError("Kimi Web failed to start", "kimi_unavailable") from exc

    def stop(self) -> None:
        with self.lock:
            process, self.process = self.process, None
            self.origin = ""
            self.token = str()
            self.ws_url = ""
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()

    def request(self, method: str, path: str, body: Any = None, query: dict[str, Any] | None = None,
                timeout: float = 30) -> Any:
        self.ensure_started()
        if query:
            path += ("&" if "?" in path else "?") + parse.urlencode(query, doseq=True)
        req = request.Request(
            self.origin + path,
            method=method,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None,
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json", "X-DSH-Client": "dsh-remote"},
        )
        try:
            with request.urlopen(req, timeout=timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            try:
                parsed = json.loads(detail)
                detail = parsed.get("msg") or parsed.get("error", {}).get("message") or detail
            except ValueError:
                pass
            raise dshapi.DshError(f"Kimi Web: {detail}", "not_found" if exc.code == 404 else "rpc_error") from exc
        except (error.URLError, TimeoutError, OSError, ValueError) as exc:
            raise dshapi.DshError(f"Kimi Web connection failed: {type(exc).__name__}", "kimi_unavailable") from exc
        if result.get("code") not in (None, 0):
            raise dshapi.DshError(str(result.get("msg") or "Kimi Web request failed"), "rpc_error")
        return result.get("data", result)


def shutil_which(command: str) -> str | None:
    import shutil
    return shutil.which(command)


KIMI = KimiWeb()


def _timestamp(value: Any) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000
        except ValueError:
            return 0
    return 0


def _session(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item["id"],
        "title": item.get("title") or "Kimi Code 会话",
        "cwd": item.get("cwd") or item.get("workspace_root") or "",
        "running": item.get("activity") in {"turn", "background"},
        "updatedAt": _timestamp(item.get("updated_at")),
        "model": item.get("model") or item.get("metadata", {}).get("model", "kimi-code"),
        "permission": item.get("permission_mode", ""),
        "pinned": bool(item.get("pinned", False)),
        "archived": bool(item.get("archived", False)),
        "backend": "kimi",
    }


def sessions(limit: int = 60, archived: str = "all") -> list[dict[str, Any]]:
    data = KIMI.request("GET", "/api/v1/sessions", query={
        "has_prompt": "false",
        "busy": "false",
        "include_archive": "true",
        "exclude_empty": "false",
        "archived_only": "false",
        "archived": "all" if archived == "all" else "true" if archived == "only" else "false",
        "page_size": min(max(limit, 1), 200),
        "sort": "updated_at_desc",
    })
    rows = [_session(item) for item in data.get("items", []) if isinstance(item, dict) and item.get("id")]
    if archived == "exclude":
        rows = [row for row in rows if not row["archived"]]
    elif archived == "only":
        rows = [row for row in rows if row["archived"]]
    return rows[:limit]


def create(cwd: str = "", agent_preset: str = "") -> dict[str, Any]:
    body: dict[str, Any] = {
        "title": "Kimi Code 新会话",
        "workspace_root": cwd.strip() if cwd.strip() else str(Path.home()),
    }
    if agent_preset in {"manual", "yolo", "auto"}:
        body["agent_config"] = {"permission_mode": agent_preset}
    data = KIMI.request("POST", "/api/v1/sessions", body)
    return _session(data)


def messages(sid: str, limit: int = 60, before: str | int | None = None) -> tuple[list[dict[str, Any]], bool]:
    query: dict[str, Any] = {"page_size": max(1, min(limit, 200))}
    if before not in (None, ""):
        query["before_ordinal"] = int(before)
    data = KIMI.request("GET", f"/api/v1/sessions/{sid}/agents/main/turns", query=query)
    messages: list[dict[str, Any]] = []
    for turn in data.get("turns", []):
        ordinal = turn.get("ordinal", 0)
        previous_assistant: dict[str, Any] | None = None
        for index, item in enumerate(turn.get("items", [])):
            kind = item.get("type")
            if kind not in {"user_message", "assistant_message", "reasoning", "tool_call"}:
                continue
            role = "user" if kind == "user_message" else "assistant"
            if kind == "reasoning" and previous_assistant is not None:
                previous_assistant["reasoning"] += str(item.get("text", ""))
                previous_assistant["thinkMs"] = item.get("duration_ms", 0)
                continue
            if kind == "tool_call" and previous_assistant is not None:
                previous_assistant["tools"].append(item)
                continue
            message = {
                "role": role,
                "seq": ordinal * 1000 + index,
                "messageId": item.get("item_id", ""),
                "text": item.get("text", ""),
                "reasoning": "",
                "images": [attachment for attachment in item.get("attachments", []) if attachment.get("kind") == "image"],
                "files": [attachment for attachment in item.get("attachments", []) if attachment.get("kind") != "image"],
                "tools": [],
                "createdAt": _timestamp(item.get("created_at")),
                "turnOrdinal": ordinal,
            }
            messages.append(message)
            previous_assistant = message if role == "assistant" else None
    return messages[-limit:], bool(data.get("has_more", False))


def model_catalog() -> dict[str, Any]:
    data = KIMI.request("GET", "/api/v1/models")
    models = []
    for item in data.get("items", []):
        efforts = [{"id": effort, "name": effort.title()} for effort in item.get("support_efforts", [])]
        models.append({
            "id": item["model"],
            "name": item.get("display_name") or item["model"],
            "description": f"上下文 {item.get('max_context_size', 0)} tokens",
            "reasoning": {"efforts": efforts, "defaultEffort": item.get("default_effort", "high")},
        })
    return {"groups": [{"id": "kimi-code", "name": "Kimi Code", "models": models}]}


def select_model(sid: str, model: str, reasoning_effort: str = "") -> Any:
    config: dict[str, Any] = {"model": model}
    if reasoning_effort:
        config["thinking"] = reasoning_effort
    return KIMI.request("POST", f"/api/v1/sessions/{sid}/profile", {"agent_config": config})


def select_permission(sid: str, preset: str) -> Any:
    if preset not in {"manual", "yolo", "auto"}:
        raise dshapi.DshError("Kimi Code permission must be manual, yolo, or auto", "rpc_error")
    return KIMI.request("POST", f"/api/v1/sessions/{sid}/profile", {"agent_config": {"permission_mode": preset}})


def state(sid: str) -> dict[str, Any]:
    data = KIMI.request("GET", f"/api/v1/sessions/{sid}")
    return {"running": data.get("activity") in {"turn", "background"}, "active": data.get("activity") == "turn",
            "activity": data.get("activity"), "pendingInteraction": data.get("pending_interaction", "none")}


def prompt(sid: str, text: str, request_id: str, mode: str = "queue", images: list[Any] | None = None,
           files: list[Any] | None = None) -> Any:
    content: list[dict[str, Any]] = [{"type": "text", "text": text}] if text else []
    for image in images or []:
        if isinstance(image, dict) and "source" in image:
            content.append(image)
        else:
            content.append({"type": "image", "source": {"kind": "base64", "media_type": "image/jpeg", "data": image}})
    for file in files or []:
        if isinstance(file, dict):
            content.append(file)
    body: dict[str, Any] = {"content": content, "delivery": mode if mode in {"queue", "steer"} else "queue"}
    return KIMI.request("PUT", f"/api/v1/sessions/{sid}/prompts/{request_id}", body, timeout=60)


def cancel(sid: str) -> Any:
    return KIMI.request("POST", f"/api/v1/sessions/{sid}:cancel", {"include_background": True})


def rename(sid: str, title: str) -> Any:
    return KIMI.request("POST", f"/api/v1/sessions/{sid}/profile", {"title": title})


def archive(sid: str, on: bool) -> Any:
    action = "archive" if on else "restore"
    return KIMI.request("POST", f"/api/v1/sessions/{sid}:{action}", {})


def pin(_sid: str, _on: bool) -> bool:
    return False


def stats(sid: str) -> Any:
    return KIMI.request("GET", f"/api/v1/sessions/{sid}/context/summary")


def last_user_text(sid: str) -> str:
    rows, _ = messages(sid, 200)
    for row in reversed(rows):
        if row["role"] == "user" and row["text"]:
            return row["text"]
    raise dshapi.DshError("No user message to retry", "no_user_message")


def export_conversation(sid: str) -> str:
    rows, _ = messages(sid, 200)
    lines = []
    for row in rows:
        role = row["role"].upper()
        if row["reasoning"]:
            lines.extend([f"[{role} THINKING]", row["reasoning"], ""])
        lines.extend([f"[{role}]", row["text"], ""])
    return "\n".join(lines)


def _workspace_path(sid: str, path: str) -> Path:
    session = KIMI.request("GET", f"/api/v1/sessions/{sid}")
    root = Path(session.get("cwd") or session.get("workspace_root") or "").resolve()
    candidate = Path(path) if path else root
    if not candidate.is_absolute():
        candidate = root / candidate
    candidate = candidate.resolve()
    if not root or os.path.commonpath([str(root), str(candidate)]) != str(root):
        raise PermissionError("Path escapes the Kimi workspace")
    return candidate


def ws_list(sid: str, path: str) -> dict[str, Any]:
    target = _workspace_path(sid, path)
    entries = []
    children = sorted(target.iterdir(), key=lambda item: (not item.is_dir(), item.name.casefold()))
    for child in children[:501]:
        stat = child.stat()
        entries.append({"name": child.name, "path": str(child), "type": "directory" if child.is_dir() else "file",
                        "directory": child.is_dir(), "size": stat.st_size})
    return {"entries": entries[:500], "truncated": len(children) > 500}


def ws_read(sid: str, path: str) -> dict[str, Any]:
    target = _workspace_path(sid, path)
    size = target.stat().st_size
    with target.open("rb") as handle:
        raw = handle.read(200001)
    text = raw[:200000].decode("utf-8", "replace")
    return {"text": text, "lines": text.count("\n") + bool(text), "bytes": len(raw[:200000]), "eof": size <= 200000}


def search(query: str) -> list[dict[str, Any]]:
    data = KIMI.request("GET", "/api/v1/sessions", query={
        "query": query,
        "has_prompt": "false",
        "busy": "false",
        "include_archive": "true",
        "exclude_empty": "false",
        "archived_only": "false",
        "page_size": 100,
    })
    return [_session(item) for item in data.get("items", [])]


def _websocket() -> socket.socket:
    parsed = parse.urlparse(KIMI.origin)
    port = parsed.port or 80
    connection = socket.create_connection((parsed.hostname or "127.0.0.1", port), timeout=8)
    connection.settimeout(90)
    import base64
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    headers = [
        "GET /api/v1/ws HTTP/1.1",
        f"Host: {parsed.netloc}",
        "Upgrade: websocket",
        "Connection: Upgrade",
        f"Sec-WebSocket-Key: {key}",
        "Sec-WebSocket-Version: 13",
        f"Origin: {KIMI.origin}",
        f"Authorization: Bearer {KIMI.token}",
        "\r\n",
    ]
    connection.sendall("\r\n".join(headers).encode("ascii"))
    response = bytearray()
    while b"\r\n\r\n" not in response:
        chunk = connection.recv(4096)
        if not chunk or len(response) > 16384:
            connection.close()
            raise dshapi.DshError("Invalid Kimi WebSocket handshake", "kimi_unavailable")
        response.extend(chunk)
    status = bytes(response).split(b"\r\n", 1)[0]
    if b" 101 " not in status:
        connection.close()
        raise dshapi.DshError(f"Kimi WebSocket failed: {status.decode('latin1', 'replace')}", "kimi_unavailable")
    return connection


def follow(sid: str) -> Iterator[dict[str, Any]]:
    if dshstream.native_available():
        yield from _follow_native(sid)
        return
    KIMI.ensure_started()
    connection = _websocket()
    request_id = uuid.uuid4().hex
    item_types: dict[str, str] = {}
    seq = 0
    try:
        dshstream._send_ws(connection, {"type": "subscribe", "request_id": request_id, "session_id": sid, "agent_ids": ["main"]})
        while True:
            received = dshstream._recv_ws(connection)
            if received is None:
                break
            _, payload = received
            message = json.loads(payload.decode("utf-8"))
            kind = message.get("type")
            if kind == "response" and message.get("request_id") == request_id:
                if message.get("code") not in (None, 0):
                    raise dshapi.DshError(str(message.get("msg") or "Kimi subscription failed"), "rpc_error")
                continue
            if kind in {"turns", "turns.failed"}:
                continue
            if kind in {"turn.started", "turn.ended"}:
                seq += 1
                yield {"type": "turn/start" if kind == "turn.started" else "turn/end", "data": message.get("turn", {}), "seq": seq}
                continue
            if kind == "agent":
                seq += 1
                yield {"type": "state", "state": {"running": message.get("status") == "running", "active": message.get("status") == "running",
                                                     "model": message.get("model", ""), "thinking": message.get("thinking", "")}, "seq": seq}
                continue
            if kind in {"item.started", "item.ended"}:
                item = message.get("item", {})
                item_id = item.get("item_id", "")
                item_types[item_id] = item.get("type", "")
                if item.get("type") == "tool_call":
                    seq += 1
                    yield {"type": "tool/call" if kind == "item.started" else "tool/result", "data": item, "seq": seq}
                continue
            if kind == "item.updated":
                item_id = message.get("item_id", "")
                if item_types.get(item_id) == "tool_call":
                    seq += 1
                    yield {"type": "tool/result", "data": message.get("set", {}), "seq": seq}
                continue
            if kind == "item.delta":
                item_type = item_types.get(message.get("item_id", ""), "assistant_message")
                if message.get("field") != "text":
                    continue
                seq += 1
                yield {"type": "reasoning" if item_type == "reasoning" else "delta", "text": message.get("delta", ""), "seq": seq}
                continue
            if kind == "notice":
                seq += 1
                yield {"type": "state", "state": {"notice": message}, "seq": seq}
    finally:
        connection.close()


def _follow_native(sid: str) -> Iterator[dict[str, Any]]:
    KIMI.ensure_started()
    item_types: dict[str, str] = {}
    seq = 0
    for message in dshstream.native_events(sid, "kimi", KIMI.token, KIMI.origin):
        kind = message.get("type")
        if kind == "response":
            if message.get("code") not in (None, 0):
                raise dshapi.DshError(str(message.get("msg") or "Kimi subscription failed"), "rpc_error")
            continue
        if kind in {"turns", "turns.failed"}:
            continue
        if kind in {"turn.started", "turn.ended"}:
            seq += 1
            yield {"type": "turn/start" if kind == "turn.started" else "turn/end", "data": message.get("turn", {}), "seq": seq}
            continue
        if kind == "agent":
            seq += 1
            yield {"type": "state", "state": {"running": message.get("status") == "running", "active": message.get("status") == "running",
                                                 "model": message.get("model", ""), "thinking": message.get("thinking", "")}, "seq": seq}
            continue
        if kind in {"item.started", "item.ended"}:
            item = message.get("item", {})
            item_id = item.get("item_id", "")
            item_types[item_id] = item.get("type", "")
            if item.get("type") == "tool_call":
                seq += 1
                yield {"type": "tool/call" if kind == "item.started" else "tool/result", "data": item, "seq": seq}
            continue
        if kind == "item.updated":
            item_id = message.get("item_id", "")
            if item_types.get(item_id) == "tool_call":
                seq += 1
                yield {"type": "tool/result", "data": message.get("set", {}), "seq": seq}
            continue
        if kind == "item.delta":
            item_type = item_types.get(message.get("item_id", ""), "assistant_message")
            if message.get("field") != "text":
                continue
            seq += 1
            yield {"type": "reasoning" if item_type == "reasoning" else "delta", "text": message.get("delta", ""), "seq": seq}
            continue
        if kind == "notice":
            seq += 1
            yield {"type": "state", "state": {"notice": message}, "seq": seq}
