# SPDX-License-Identifier: Apache-2.0
"""Standard-library client for the local DeepSeek Harness/DSH NEXT RPC API."""
from __future__ import annotations

import base64
import csv
import difflib
import hashlib
import io
import http.client
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib import error, request
import uuid

DSH_HOME = Path.home() / ".dsh"
CREDENTIALS = DSH_HOME / ".credentials.yaml"
PROCESS_NAMES = ("DSH NEXT.exe", "DeepSeek Harness.exe")
CREATE_NO_WINDOW = 0x08000000


class DshError(RuntimeError):
    def __init__(self, message: str, code: str = "dsh_busy") -> None:
        super().__init__(message)
        self.code = code


class CircuitBreaker:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._states: dict[str, list[float | int]] = {}

    def before(self, method: str) -> None:
        with self._lock:
            failures, opened, probe = self._states.get(method, [0, 0.0, 0])
            if opened and time.monotonic() - float(opened) < 20:
                if probe:
                    raise DshError(f"Circuit open for {method}")
                self._states[method] = [failures, opened, 1]

    def success(self, method: str) -> None:
        with self._lock:
            self._states.pop(method, None)

    def failure(self, method: str) -> None:
        with self._lock:
            failures, _, _ = self._states.get(method, [0, 0.0, 0])
            failures = int(failures) + 1
            self._states[method] = [failures, time.monotonic() if failures >= 3 else 0.0, 0]


_RPC_SEMAPHORE = threading.BoundedSemaphore(2)
_BREAKER = CircuitBreaker()
_AUTH_LOCK = threading.Lock()
_AUTH_CACHE: tuple[float, str, int] | None = None
_CRED_CACHE: tuple[float, list[bytes]] | None = None
_ACTIVE_CREDENTIAL: bytes | None = None


def _run(args: list[str], timeout: float = 5) -> str:
    result = subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    return result.stdout


def dsh_pids() -> list[int]:
    if os.name != "nt":
        return []
    pids: set[int] = set()
    for name in PROCESS_NAMES:
        try:
            output = _run(["tasklist", "/FI", f"IMAGENAME eq {name}", "/FO", "CSV", "/NH"])
            for row in csv.reader(io.StringIO(output)):
                if len(row) > 1 and row[0].casefold() == name.casefold():
                    pids.add(int(row[1]))
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
    return sorted(pids)


def _credential_candidates() -> list[bytes]:
    global _CRED_CACHE
    if _CRED_CACHE and time.monotonic() - _CRED_CACHE[0] < 60:
        return _CRED_CACHE[1]
    try:
        text = CREDENTIALS.read_text(encoding="utf-8")
    except OSError as exc:
        raise DshError("DSH credentials are unavailable") from exc
    encoded_values = re.findall(r"secret:\s*['\"]?([^\s'\"]+)", text)
    if not encoded_values:
        raise DshError("DSH browser-session credential was not found")
    candidates: list[bytes] = []
    for encoded in encoded_values:
        current = encoded.strip()
        for _ in range(3):
            try:
                decoded = base64.urlsafe_b64decode(current + "=" * (-len(current) % 4))
            except ValueError:
                break
            if len(decoded) == 32 and decoded not in candidates:
                candidates.append(decoded)
            try:
                next_value = decoded.decode("utf-8").strip()
            except UnicodeDecodeError:
                break
            if not next_value or next_value == current:
                break
            current = next_value
        if len(current) == 32 and current.encode("ascii") not in candidates:
            candidates.append(current.encode("ascii"))
    _CRED_CACHE = (time.monotonic(), candidates)
    return candidates


def _credential() -> bytes:
    if _ACTIVE_CREDENTIAL:
        return _ACTIVE_CREDENTIAL
    return _credential_candidates()[0]


def _base64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _auth_cookie(port: int, credential: bytes | None = None) -> str:
    import hmac
    authority = f"127.0.0.1:{port}"
    name = "dsh-auth-" + _base64url(hashlib.sha256(authority.encode("ascii")).digest())
    issued = int(time.time() * 1000)
    payload = json.dumps({"version": 1, "authority": authority, "issuedAt": issued,
                          "expiresAt": issued + 30 * 24 * 3600 * 1000}, separators=(",", ":"))
    body = _base64url(payload.encode("utf-8"))
    signature = _base64url(hmac.new(credential or _credential(), body.encode("ascii"), hashlib.sha256).digest())
    return f"{name}=v1.{body}.{signature}"


def _candidate_ports() -> list[int]:
    if os.name != "nt":
        return []
    owned = {str(pid) for pid in dsh_pids()}
    if not owned:
        return []
    ports: set[int] = set()
    try:
        for line in _run(["netstat", "-ano", "-p", "TCP"], timeout=8).splitlines():
            fields = line.split()
            if len(fields) < 5 or fields[0].upper() != "TCP" or fields[3].upper() != "LISTENING":
                continue
            if fields[4] not in owned or not fields[1].startswith("127.0.0.1:"):
                continue
            try:
                ports.add(int(fields[1].rsplit(":", 1)[1]))
            except ValueError:
                pass
    except (OSError, subprocess.SubprocessError):
        pass
    return sorted(ports)


def _post(port: int, method: str, args: dict[str, Any], timeout: float, credential: bytes | None = None) -> dict[str, Any]:
    rpc_id = uuid.uuid4().hex
    envelope = {
        "type": "client-request",
        "rpcId": rpc_id,
        "method": method,
        "payload": {"args": args},
    }
    req = request.Request(
        f"http://127.0.0.1:{port}/api/{method}",
        data=json.dumps(envelope, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Cookie": _auth_cookie(port, credential),
            "X-Request-Id": rpc_id,
        },
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except error.HTTPError as exc:
        code = "not_found" if exc.code == 404 else "unauthorized" if exc.code == 401 else "dsh_busy"
        raise DshError(f"DSH RPC HTTP {exc.code}", code) from exc
    except (error.URLError, http.client.HTTPException, TimeoutError, socket.timeout, json.JSONDecodeError, OSError) as exc:
        raise DshError(f"DSH RPC connection failed: {type(exc).__name__}") from exc
    if body.get("rpcId") not in (None, rpc_id):
        raise DshError("DSH RPC response id mismatch")
    result = body.get("result")
    if not isinstance(result, dict):
        raise DshError("Invalid DSH RPC response")
    if not result.get("ok"):
        detail = result.get("error")
        if isinstance(detail, dict):
            detail = detail.get("message") or detail.get("code") or str(detail)
        raise DshError(str(detail or "DSH RPC failed"), "rpc_error")
    return result


def _probe_authority(port: int) -> bool:
    global _ACTIVE_CREDENTIAL
    for credential in _credential_candidates():
        try:
            try:
                _post(port, "session/list", {"_request": {}}, 15, credential)
            except DshError as exc:
                if exc.code != "rpc_error":
                    raise
                _post(port, "session/list", {"limit": 1}, 15, credential)
            _ACTIVE_CREDENTIAL = credential
            return True
        except DshError:
            continue
    return False


def discover_authority(force: bool = False) -> tuple[str, int]:
    global _AUTH_CACHE
    with _AUTH_LOCK:
        if not force and _AUTH_CACHE and time.monotonic() - _AUTH_CACHE[0] < 600:
            return _AUTH_CACHE[1], _AUTH_CACHE[2]
        ports = _candidate_ports()
        if not ports:
            raise DshError("No listening DSH RPC port found")
        with ThreadPoolExecutor(max_workers=min(4, len(ports))) as pool:
            results = list(pool.map(_probe_authority, ports))
        for port, valid in zip(ports, results):
            if valid:
                _AUTH_CACHE = (time.monotonic(), "127.0.0.1", port)
                return "127.0.0.1", port
        raise DshError("No DSH RPC authority responded")


def rpc(method: str, args: dict[str, Any] | None = None, timeout: float | None = None) -> Any:
    args = args or {}
    timeout = timeout or (40 if method == "session/events" else 20)
    idempotent = method not in {"session/prompt", "session/create"}
    last_error: DshError | None = None
    for attempt in range(2 if idempotent else 1):
        _BREAKER.before(method)
        try:
            host, port = discover_authority(force=attempt > 0)
            with _RPC_SEMAPHORE:
                result = _post(port, method, args, timeout)
            _BREAKER.success(method)
            return result.get("value")
        except DshError as exc:
            last_error = exc
            _BREAKER.failure(method)
    raise last_error or DshError("DSH RPC failed")


def _descriptor_error(exc: DshError) -> bool:
    """Whether an RPC error means this DSH does not accept the argument shape."""
    message = str(exc)
    return (exc.code == "not_found" or "args fields do not match" in message
            or "missing" in message and "unexpected" in message)


def _compat(method: str, modern: dict[str, Any], legacy: dict[str, Any] | None = None) -> Any:
    try:
        return rpc(method, modern)
    except DshError as exc:
        if legacy is None or not _descriptor_error(exc):
            raise
        return rpc(method, legacy)


def _projection_values(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    projections = value.get("projections")
    if isinstance(projections, dict) and isinstance(projections.get("values"), dict):
        return projections["values"]
    if isinstance(value.get("values"), dict):
        return value["values"]
    return {}


def _value(value: Any, *keys: str, default: Any = None) -> Any:
    if not isinstance(value, dict):
        return default
    for key in keys:
        if key in value:
            return value[key]
    return default


def _rows(value: Any, *keys: str) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, dict):
        for key in keys:
            candidate = value.get(key)
            if isinstance(candidate, list):
                return [item for item in candidate if isinstance(item, dict)]
            if isinstance(candidate, dict):
                return [
                    dict(item, id=item.get("id", key_name)) if isinstance(item, dict) else {"id": key_name, "name": item}
                    for key_name, item in candidate.items()
                ]
    return []


def _attachment_id(part: Any) -> str:
    if isinstance(part, str):
        return part
    if not isinstance(part, dict):
        return ""
    att = part.get("attachment")
    if isinstance(att, dict):
        value = att.get("attachmentId") or att.get("id") or att.get("sha256") or att.get("path") or ""
        return str(value)
    value = part.get("attachmentId") or part.get("id") or part.get("sha256") or part.get("path") or ""
    return str(value)


def _attachment_meta(part: Any) -> dict[str, Any] | None:
    if isinstance(part, dict):
        att = part.get("attachment") if isinstance(part.get("attachment"), dict) else part
        value = att.get("attachmentId") or att.get("id") or att.get("sha256") or ""
        if value:
            size = att.get("bytes") or att.get("size") or 0
            try:
                size = int(size)
            except (TypeError, ValueError):
                size = 0
            return {
                "id": str(value),
                "attachmentId": str(value),
                "name": str(att.get("name") or att.get("fileName") or ""),
                "size": size,
                "mediaType": str(att.get("mediaType") or att.get("mimeType") or ""),
            }
    if isinstance(part, str) and part:
        return {"id": part, "attachmentId": part, "name": "", "size": 0, "mediaType": ""}
    return None


def _workspace_session_sets() -> tuple[set[str], set[str]] | None:
    """Pinned/archived ids from DSH NEXT's workspace baseline (None when unavailable)."""
    try:
        import dshstream
        snapshot = dshstream.workspace_snapshot()
    except Exception:
        return None
    return set(snapshot.get("archived", [])), set(snapshot.get("pinned", []))


def sessions(limit: int = 60) -> list[dict[str, Any]]:
    value = _compat("session/list", {"_request": {}}, {"limit": max(1, min(int(limit), 200))})
    flags = _workspace_session_sets()
    result = []
    for item in _rows(value, "sessions", "items", "projects"):
        sid = str(_value(item, "id", "sessionId", "session_id", default=""))
        if not sid:
            continue
        projections = _projection_values(item)
        selection = projections.get("modelSelection") if isinstance(projections.get("modelSelection"), dict) else {}
        current_model = selection.get("next") or selection.get("lastUsed") or {}
        permissions = projections.get("permissions") if isinstance(projections.get("permissions"), dict) else {}
        row = {
            "id": sid,
            "title": str(_value(item, "title", "name", default=projections.get("title", "Untitled"))),
            "cwd": str(_value(item, "cwd", "workingDirectory", "workspace", default=projections.get("workingDirectory", ""))),
            "running": bool(_value(item, "running", "active", default=False)),
            "updatedAt": _value(item, "updatedAt", "updated_at", "timestamp", default=0),
            "model": str(_value(item, "model", "modelId", default=current_model.get("model", "") if isinstance(current_model, dict) else "")),
            "permission": str(_value(item, "permission", "permissionPreset", default=permissions.get("currentValue", ""))),
            "pinned": bool(_value(item, "pinned", "isPinned", default=projections.get("pinned", False))),
            "archived": bool(_value(item, "archived", "isArchived", default=projections.get("archived", False))),
        }
        if flags is not None:
            # DSH NEXT's session/list carries no pin/archive projection: the
            # workspace baseline is the authoritative source there.
            row["archived"] = sid in flags[0]
            row["pinned"] = sid in flags[1]
        result.append(row)
    return result[:max(1, min(int(limit), 200))]


def create(cwd: str = "", agent_preset: str = "") -> dict[str, Any]:
    args: dict[str, Any] = {}
    if cwd:
        args["cwd"] = cwd
    if agent_preset:
        args["agentPreset"] = agent_preset
    value = _compat("session/create", {"request": args}, args)
    if isinstance(value, str):
        return {"id": value, "title": "New session", "cwd": cwd}
    if not isinstance(value, dict):
        raise DshError("DSH did not return a session")
    session = dict(value)
    if "id" not in session:
        session["id"] = _value(value, "sessionId", "session_id", default="")
    if not session["id"]:
        nested = value.get("session")
        if isinstance(nested, dict):
            session = nested
    if not session.get("id"):
        raise DshError("DSH did not return a session id")
    return session


QUESTIONNAIRE_TOOLS = frozenset({"ask_user_question", "questionnaire"})


def _object(value: Any) -> dict[str, Any]:
    """Parse a JSON object from a tool argument (string or already decoded)."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            return {}
        if isinstance(parsed, dict):
            return parsed
    return {}


def questionnaire_questions(value: Any) -> list[dict[str, Any]]:
    """The ``questions`` list of an ask_user_question argument/payload."""
    if isinstance(value, list):
        questions = value
    else:
        questions = _object(value).get("questions")
    if not isinstance(questions, list):
        return []
    return [item for item in questions if isinstance(item, dict)]


def questionnaire_text(value: Any) -> str:
    """Render ask_user_question arguments as plain text for a phone transcript."""
    questions = questionnaire_questions(value)
    if not questions:
        return ""
    lines = ["📋 问卷"]
    for number, item in enumerate(questions, 1):
        header = str(item.get("header") or "").strip()
        prompt = str(item.get("question") or item.get("prompt") or "").strip()
        detail = str(item.get("detail") or "").strip()
        suffix = "（可多选）" if item.get("multiSelect") else ""
        lines.extend(["", f"{number}. {header or '问题 ' + str(number)}{suffix}"])
        if prompt:
            lines.append(prompt)
        if detail:
            lines.append(detail)
        options = item.get("options")
        if isinstance(options, list):
            for option in options:
                if not isinstance(option, dict):
                    continue
                label = str(option.get("label") or "").strip()
                if not label:
                    continue
                description = str(option.get("description") or "").strip()
                lines.append("   ○ " + label + (" — " + description if description else ""))
    return "\n".join(lines)


def questionnaire_answer_text(questions: Any, answers: Any) -> str:
    """Render an ask_user_question answer batch as readable text."""
    if isinstance(answers, dict):
        answers = answers.get("answers")
    items = [item for item in answers if isinstance(item, dict)] if isinstance(answers, list) else []
    if not items:
        return ""
    labels: dict[str, str] = {}
    known = questions if isinstance(questions, list) else questionnaire_questions(questions)
    for item in known:
        if not isinstance(item, dict):
            continue
        key = str(item.get("id") or "")
        if not key:
            continue
        label = str(item.get("header") or "").strip() or str(item.get("question") or "").strip() or key
        labels[key] = label
    lines = ["✅ 问卷已提交"]
    for item in items:
        key = str(item.get("id") or "")
        selected = [str(choice).strip() for choice in item.get("selected") or [] if str(choice).strip()]
        custom = str(item.get("custom") or "").strip()
        value = "；".join(part for part in ["、".join(selected), custom] if part) or "（已跳过）"
        lines.append(f"· {labels.get(key, key or '问题')}：{value}")
    return "\n".join(lines)


def _content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            str(part.get("text", ""))
            for part in content
            if isinstance(part, dict) and part.get("type") in (None, "text", "input_text", "output_text")
        )
    return ""


def questionnaire_tool_result(data: Any, questions: Any = None) -> tuple[str, str]:
    """Classify a questionnaire tool/result event.

    Returns ``(outcome, text)`` where outcome is ``answered``, ``pending``,
    ``failed`` or ``""`` when the result is not a questionnaire result.
    """
    if not isinstance(data, dict):
        return "", ""
    message = data.get("message") if isinstance(data.get("message"), dict) else data
    raw = _content_text(message.get("content"))
    payload = _object(raw)
    if payload.get("pending") is True:
        return "pending", ""
    answers = payload.get("answers")
    if isinstance(answers, list):
        rendered = questionnaire_answer_text(
            questions if questions is not None else payload.get("questions") or [], answers,
        )
        if rendered:
            return "answered", rendered
    if message.get("isError") is True:
        detail = str(raw or "").strip().splitlines()[0][:200] if str(raw or "").strip() else "工具返回错误"
        return "failed", "⚠️ 问卷未提交：" + detail
    return "", ""


def answer_question(sid: str, call_id: str, answers: list[dict[str, Any]]) -> bool:
    """Answer a timed (``continued``) ask_user_question via DSH's Remote RPC.

    DSH only accepts this for questions whose foreground wait already ended;
    a blocking question (the ordinary desktop card) returns ``False`` and can
    only be answered through that UI's waterfall.  No answer is fabricated.
    """
    if not isinstance(answers, list):
        raise ValueError("answers must be a list")
    return bool(rpc("userQuestions/answer", {
        "agentId": sid, "callId": call_id, "answer": {"answers": answers},
    }))


def _message(item: dict[str, Any], index: int) -> dict[str, Any]:
    event = item.get("event") if isinstance(item.get("event"), dict) else None
    if event is not None:
        event_type = str(event.get("type", ""))
        data = event.get("data") if isinstance(event.get("data"), dict) else {}
        nested = data.get("message") if isinstance(data.get("message"), dict) else data
        item = dict(nested)
        item.setdefault("seq", event.get("seq", index))
        item.setdefault("createdAt", event.get("time", 0))
        if event_type.endswith("/message"):
            item.setdefault("role", "user" if event_type.startswith("user/") else "assistant")
        else:
            item["role"] = ""
        source = nested.get("source") if isinstance(nested.get("source"), dict) else {}
        source_kind = str(source.get("kind", ""))
        if event_type == "system/message" or event_type == "user/message" and source_kind not in {"", "user"}:
            item["role"] = ""
        item.setdefault("id", data.get("id", ""))
    content = _value(item, "text", "content", "message", default="")
    reasoning = str(_value(item, "reasoning", "thinking", "reasoningContent", default="") or "")
    tools = list(_value(item, "tools", "toolCalls", default=[]) or [])
    images = list(_value(item, "images", "attachments", default=[]) or [])
    files = list(item.get("files") or [])
    if isinstance(content, list):
        parts = []
        reasoning_parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                kind = part.get("type")
                if kind in (None, "text", "input_text", "output_text"):
                    parts.append(str(part.get("text", "")))
                elif kind in {"reasoning", "thinking"}:
                    reasoning_parts.append(str(part.get("text", "")))
                elif kind in {"tool-call", "tool_use"}:
                    tools.append(part)
                elif kind == "image":
                    images.append(part)
                elif kind == "file":
                    files.append(part)
        content = "".join(parts)
        if reasoning_parts:
            reasoning = "\n".join(reasoning_parts)
    if event is not None and str(event.get("type", "")) == "user/message" and str(content or "").startswith(("Time sampled while preparing turn ", "<system-reminder>")):
        item["role"] = ""
    questionnaire_notes: list[str] = []
    for tool in tools:
        if isinstance(tool, dict) and str(tool.get("name") or tool.get("tool") or "") in QUESTIONNAIRE_TOOLS:
            arguments = tool.get("arguments") if tool.get("arguments") is not None else tool.get("args")
            note = questionnaire_text(arguments)
            if note:
                questionnaire_notes.append(note)
    if questionnaire_notes:
        content = "\n\n".join(part for part in [str(content or "").strip(), *questionnaire_notes] if part)
    image_ids: list[str] = []
    for part in images:
        value = _attachment_id(part)
        if value and value not in image_ids:
            image_ids.append(value)
    file_rows: list[dict[str, Any]] = []
    seen_files: set[str] = set()
    for part in files:
        meta = _attachment_meta(part)
        if meta and meta["id"] not in seen_files:
            seen_files.add(meta["id"])
            file_rows.append(meta)
    return {
        "role": str(_value(item, "role", "type", default="assistant")).replace("human", "user"),
        "seq": _value(item, "seq", "sequence", "index", default=index),
        "messageId": str(_value(item, "messageId", "id", default="")),
        "requestId": str(_value(item.get("source", {}) if isinstance(item.get("source"), dict) else {}, "rpcId", "requestId", default=_value(item, "requestId", default=""))),
        "text": str(content or ""),
        "reasoning": reasoning,
        "images": image_ids,
        "files": file_rows,
        "tools": tools,
        "createdAt": _value(item, "createdAt", "timestamp", default=0),
    }


def messages(sid: str, limit: int = 60, before: str | int | None = None) -> tuple[list[dict[str, Any]], bool]:
    limit = max(1, min(int(limit), 200))
    modern: dict[str, Any] = {"address": {"kind": "session", "sessionId": sid}, "maxMessages": limit}
    legacy: dict[str, Any] = {"sessionId": sid, "sid": sid, "limit": limit}
    if before not in (None, ""):
        modern["beforeSeq"] = int(before)
        legacy["before"] = before
    value = _compat("session/events", {"request": modern}, legacy)
    rows = _rows(value, "messages", "events", "items", "records")
    normalized = [_message(item, index + 1) for index, item in enumerate(rows)]
    normalized = [item for item in normalized if item["role"] in {"user", "assistant", "system", "tool"}]
    normalized.extend(_questionnaire_replies(rows, normalized))
    def sort_key(item: dict[str, Any]) -> tuple[float, float]:
        try:
            sequence = float(item["seq"])
        except (TypeError, ValueError):
            sequence = 0
        try:
            created = float(item["createdAt"] or 0)
        except (TypeError, ValueError):
            created = 0
        return sequence, created
    normalized.sort(key=sort_key)
    has_more = bool(isinstance(value, dict) and _value(value, "hasMore", "has_more", default=len(rows) >= limit))
    return normalized[-limit:], has_more


def _questionnaire_replies(rows: list[dict[str, Any]],
                           normalized: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Surface questionnaire answers that the generic transcriber drops.

    A blocking ``ask_user_question`` answer is only a ``tool/result`` event
    (which has no message role); a late/timed answer is a
    ``user-question-reply`` user message (hidden as an internal source).  The
    first is folded into the assistant message that asked the questions, the
    second becomes a visible user message.
    """
    questions: dict[str, list[dict[str, Any]]] = {}
    owners: dict[str, dict[str, Any]] = {}
    for item in normalized:
        for tool in item.get("tools") or []:
            if not isinstance(tool, dict) or str(tool.get("name") or tool.get("tool") or "") not in QUESTIONNAIRE_TOOLS:
                continue
            call_id = str(tool.get("id") or tool.get("callId") or tool.get("toolCallId") or "")
            if not call_id:
                continue
            arguments = tool.get("arguments") if tool.get("arguments") is not None else tool.get("args")
            questions[call_id] = questionnaire_questions(arguments)
            owners[call_id] = item
    replies: list[dict[str, Any]] = []
    for row in rows:
        event = row.get("event") if isinstance(row.get("event"), dict) else row
        kind = str(event.get("type") or "")
        data = event.get("data") if isinstance(event.get("data"), dict) else {}
        if kind == "tool/result":
            message = data.get("message") if isinstance(data.get("message"), dict) else data
            source = message.get("source") if isinstance(message.get("source"), dict) else {}
            call_id = str(message.get("toolCallId") or message.get("callId") or source.get("callId") or "")
            if call_id and call_id in owners:
                outcome, note = questionnaire_tool_result(data, questions.get(call_id))
                if outcome == "answered" and note:
                    owner = owners[call_id]
                    existing = str(owner.get("text") or "").strip()
                    owner["text"] = "\n\n".join(part for part in (existing, note) if part)
        elif kind == "user/message":
            source = data.get("source") if isinstance(data.get("source"), dict) else {}
            if str(source.get("kind") or "") != "user-question-reply":
                continue
            payload = _object(_content_text(data.get("content")))
            if payload.get("kind") != "answer_to_pending_question":
                continue
            note = questionnaire_answer_text(payload.get("questions") or [], payload.get("answers") or [])
            if not note:
                continue
            replies.append({
                "role": "user",
                "seq": event.get("seq", 0),
                "messageId": str(data.get("id") or ""),
                "requestId": "",
                "text": note,
                "reasoning": "",
                "images": [],
                "files": [],
                "tools": [],
                "createdAt": event.get("time", 0),
            })
    return replies


def prompt(sid: str, text: str, request_id: str = "", mode: str = "", images: list[Any] | None = None,
           files: list[Any] | None = None, provider: str = "", model: str = "", reasoning_effort: str = "") -> Any:
    args: dict[str, Any] = {"sessionId": sid, "sid": sid, "text": text, "prompt": text}
    if request_id:
        args["requestId"] = request_id
        args["request_id"] = request_id
    if mode in {"queue", "steer"}:
        args["mode"] = mode
    if images:
        args["images"] = images
    if files:
        args["files"] = files
    if provider:
        args["provider"] = provider
    if model:
        args["model"] = model
    if reasoning_effort:
        args["reasoningEffort"] = reasoning_effort
    content: list[dict[str, Any]] = [{"type": "text", "text": text}] if text else []
    for image in images or []:
        if isinstance(image, dict):
            content.append(image)
        else:
            content.append({"type": "image", "mediaType": "image/jpeg", "data": image})
    for receipt in files or []:
        if isinstance(receipt, dict) and receipt.get("receiptId"):
            content.append({"type": "file", "receiptId": receipt["receiptId"]})
    modern = {"sessionId": sid, "requestId": request_id or uuid.uuid4().hex, "mode": mode or "queue", "content": content}
    return _compat("session/prompt", {"request": modern}, args)


def rename(sid: str, title: str) -> Any:
    args = {"sessionId": sid, "title": title}
    return _compat("session/rename", {"request": args}, dict(args, sid=sid))


def pin(sid: str, on: bool) -> Any:
    args = {"sessionId": sid, "pinned": on}
    try:
        return _compat("session/pin", {"request": args}, dict(args, sid=sid, on=on))
    except DshError as exc:
        if exc.code != "not_found":
            raise
    return _workspace_session_action("workspace/pinSession" if on else "workspace/unpinSession", sid, "pin")


def archive(sid: str, on: bool) -> Any:
    args = {"sessionId": sid, "archived": on}
    try:
        return _compat("session/archive", {"request": args}, dict(args, sid=sid, on=on))
    except DshError as exc:
        if exc.code != "not_found":
            raise
    return _workspace_session_action("workspace/archiveSession" if on else "workspace/unarchiveSession", sid, "archive")


def _workspace_session_action(method: str, sid: str, action: str) -> Any:
    """DSH NEXT exposes pin/archive on the workspace controller, not session/*."""
    try:
        return rpc(method, {"request": {"sessionId": sid}})
    except DshError as exc:
        if exc.code != "not_found":
            raise
        raise DshError(f"Session {action} is not supported by this DSH version", f"{action}_not_supported") from exc


def cancel(sid: str) -> Any:
    args = {"sessionId": sid}
    return _compat("session/cancel", {"request": args}, dict(args, sid=sid))


def select_model(sid: str, provider: str, model: str, reasoning_effort: str = "") -> Any:
    args = {"sessionId": sid, "provider": provider, "model": model}
    if reasoning_effort:
        args["reasoningEffort"] = reasoning_effort
    return _compat("session/selectModel", {"request": args}, dict(args, sid=sid))


def projections(sid: str = "") -> Any:
    args = {"sessionId": sid}
    return _compat("session/projections", {"request": args}, dict(args, sid=sid)) if sid else rpc("session/projections", {})


def model_catalog() -> Any:
    try:
        return rpc("models/catalog")
    except DshError:
        return rpc("session/modelCatalog")


def permission_catalog() -> Any:
    return rpc("permissionPresets/catalog")


def select_permission(sid: str, preset: str) -> Any:
    """Switch the permission preset of a live session.

    DSH NEXT 2.0.28-next exposes ``permissionPresets/set``. Older builds take
    the ``/permission`` slash command through ``commands/execute``; their
    argument shape was ``{sessionId, sid, command}`` while the agent-scoped
    descriptor now requires ``{agentId, line, submittedAttachments}`` with the
    live session id as ``agentId``.
    """
    try:
        return rpc("permissionPresets/set", {"request": {"sessionId": sid, "preset": preset}})
    except DshError as exc:
        if not _descriptor_error(exc):
            raise
    try:
        return rpc("commands/execute", {"agentId": sid, "line": f"/permission {preset}", "submittedAttachments": []})
    except DshError as exc:
        if not _descriptor_error(exc):
            raise
    return rpc("commands/execute", {"sessionId": sid, "sid": sid, "command": f"/permission {preset}"})


# Chinese labels shown by DSH NEXT's own preset picker (agent preset page).
# The RPC only returns id/order/isDefault, so the bridge carries the copy.
AGENT_PRESET_INFO: dict[str, tuple[str, str]] = {
    "standard": ("标准模式", "处理代码、文件和资料，适合大多数任务。Agent 会按需使用检索、编辑和终端等工具。"),
    "chat": ("聊天模式", "接近 DeepSeek 网页端的对话体验：按需联网搜索、阅读链接后作答。不读写文件，也不运行命令。"),
    "ptc": ("PTC 模式", "包含标准模式的所有能力，更适合批量调用工具，并对结果进行筛选、整理、去重、统计或汇总的任务。"),
    "minimal": ("极简模式", "Agent 使用终端和图片读取工具，并支持上下文压缩，适合测试和对比其基础表现。"),
    "cordis": ("创造模式", "用对话定制 DSH：让 Agent 编写插件，添加新功能或界面；也能组合工具和提示词，创建自己的模式。"),
}


def describe_presets(value: Any) -> Any:
    """Add the Chinese ``name``/``description`` fields to an agent preset list."""
    items = value["presets"] if isinstance(value, dict) and "presets" in value else value
    if not isinstance(items, list):
        return items
    for item in items:
        if not isinstance(item, dict):
            continue
        preset_id = str(item.get("id", ""))
        info = AGENT_PRESET_INFO.get(preset_id)
        item["name"] = info[0] if info else preset_id
        item["description"] = info[1] if info else str(item.get("description") or "")
    return items


def agent_presets() -> Any:
    try:
        value = rpc("agentPresets/list", {})
    except DshError as exc:
        if exc.code != "not_found":
            raise
        value = rpc("agent/presets", {})
    return describe_presets(value)


def select_preset(sid: str, preset: str) -> Any:
    """Switch the Agent preset (标准/聊天/PTC/极简/创造) of a session.

    DSH NEXT's ``agentPresets/select`` is agent-scoped: its wire argument is
    ``agentId`` plus ``agentPreset`` (not ``agent``). Older builds may take
    the legacy session-shaped argument, so fall back only on descriptor
    mismatches; a real refusal (``agent-preset/locked``) is surfaced as-is.
    """
    shapes = (
        {"agentId": sid, "agentPreset": preset},
        {"agent": sid, "agentPreset": preset},
        {"sessionId": sid, "sid": sid, "preset": preset, "agentPreset": preset},
    )
    last_error: DshError | None = None
    for shape in shapes:
        try:
            return rpc("agentPresets/select", shape)
        except DshError as exc:
            last_error = exc
            if not _descriptor_error(exc):
                raise
    raise last_error or DshError("DSH did not accept agentPresets/select")


def state(sid: str) -> dict[str, Any]:
    args = {"sessionId": sid}
    try:
        value = _compat("session/state", {"request": args}, dict(args, sid=sid))
    except DshError as exc:
        if exc.code != "not_found":
            raise
        value = projections(sid)
    if isinstance(value, dict):
        nested = value.get("state")
        if isinstance(nested, dict):
            value = nested
        return dict(value)
    return {"running": False, "active": False}


def session_stats(sid: str) -> Any:
    args = {"sessionId": sid}
    try:
        return _compat("session/stats", {"request": args}, dict(args, sid=sid))
    except DshError as exc:
        if exc.code != "not_found":
            raise
        projected = projections(sid)
        values = _projection_values(projected)
        return {"tokenUsage": values.get("tokenUsage", {}), "state": state(sid)}


def generated_files(sid: str) -> list[dict[str, Any]]:
    try:
        value = rpc("session/generatedFiles", {"sessionId": sid, "sid": sid})
    except DshError as exc:
        if exc.code != "not_found":
            raise
        raise DshError("Generated files are not supported by this DSH version", "generated_not_supported") from exc
    return _rows(value, "files", "items")


def trajectory(sid: str, limit: int = 160) -> list[dict[str, Any]]:
    try:
        value = rpc("session/trajectory", {"sessionId": sid, "sid": sid, "limit": limit})
    except DshError as exc:
        if exc.code != "not_found":
            raise
        request = {"address": {"kind": "session", "sessionId": sid}, "maxMessages": limit}
        value = rpc("session/events", {"request": request})
    return _rows(value, "turns", "items", "events", "records")[-limit:]


def search_sessions(query: str, scan: int = 0) -> list[dict[str, Any]]:
    value = _compat("session/search", {"request": {"query": query}}, {"query": query, "q": query, "scan": scan})
    return _rows(value, "items", "sessions", "results")


def feedback_put(sid: str, message_id: str, rating: str, note: str = "") -> Any:
    return rpc("session/feedback", {
        "sessionId": sid, "sid": sid, "messageId": message_id, "rating": rating, "note": note,
    })


def plugin_bundles() -> Any:
    try:
        return rpc("pluginManager/listBundles", {})
    except DshError as exc:
        if exc.code != "not_found":
            raise
        return rpc("plugins/bundles")


def plugin_set_bundle(name: str, on: bool) -> Any:
    try:
        return rpc("pluginManager/setBundleEnabled", {"name": name, "enabled": on})
    except DshError as exc:
        if exc.code != "not_found":
            raise
        return rpc("plugins/setBundle", {"name": name, "enabled": on, "on": on})


def ws_list(sid: str, path: str) -> Any:
    try:
        return rpc("workspace/list", {"sessionId": sid, "sid": sid, "path": path})
    except DshError as exc:
        if exc.code != "not_found":
            raise
        return rpc("workspaceFiles/list", {"workspaceFileScopeId": sid, "path": path or "."})


def list_directories(path: str = "") -> dict[str, Any]:
    raw = str(path or "").strip()
    dirs: list[dict[str, str]] = []
    if not raw:
        if os.name == "nt":
            for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
                drive = Path(f"{letter}:\\")
                try:
                    if drive.is_dir():
                        dirs.append({"name": f"{letter}:\\", "path": str(drive)})
                except OSError:
                    continue
            return {"path": "", "parent": "", "dirs": dirs}
        raw = "/"
    try:
        current = Path(raw).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise DshError("Folder not found", "not_found") from exc
    if not current.is_dir():
        raise DshError("Not a folder", "not_directory")
    try:
        with os.scandir(current) as entries:
            for entry in entries:
                try:
                    if entry.is_dir():
                        dirs.append({"name": entry.name, "path": str(Path(entry.path))})
                except OSError:
                    continue
    except OSError as exc:
        raise DshError("Cannot read folder", "permission_denied") from exc
    dirs.sort(key=lambda item: item["name"].casefold())
    parent = str(current.parent) if current.parent != current else ""
    return {"path": str(current), "parent": parent, "dirs": dirs}


def ws_read(sid: str, path: str) -> Any:
    try:
        return rpc("workspace/read", {"sessionId": sid, "sid": sid, "path": path, "maxBytes": 200000})
    except DshError as exc:
        if exc.code != "not_found":
            raise
        return rpc("workspaceFiles/read", {"workspaceFileScopeId": sid, "path": path,
                                           "range": {"offset": 1, "limit": 5000}})


def upload_file(sid: str, name: str, data: bytes) -> Any:
    return rpc("workspace/upload", {
        "sessionId": sid,
        "sid": sid,
        "name": name,
        "data": base64.b64encode(data).decode("ascii"),
    })


def last_user_text(sid: str) -> str:
    rows, _ = messages(sid, 200)
    for row in reversed(rows):
        if row.get("role") == "user" and row.get("text"):
            return str(row["text"])
    raise DshError("No user message to retry", "no_user_message")


def export_conversation(sid: str) -> str:
    rows, _ = messages(sid, 200)
    lines = []
    for row in rows:
        role = str(row.get("role", "assistant")).upper()
        if row.get("reasoning"):
            lines.extend([f"[{role} THINKING]", str(row["reasoning"]), ""])
        lines.extend([f"[{role}]", str(row.get("text", "")), ""])
    return "\n".join(lines)


def attachment_path(attachment_id: str) -> Path:
    match = re.fullmatch(r"sha256:([0-9a-fA-F]{64})", attachment_id)
    if not match:
        raise DshError("Invalid attachment id", "invalid_attachment")
    digest = match.group(1).lower()
    path = DSH_HOME / "attachments" / "v1" / "objects" / digest[:2] / digest
    if not path.is_file():
        raise DshError("Attachment not found", "not_found")
    return path


def _meme_flat_roots() -> list[Path]:
    configured = os.environ.get("DSH_MEME_DIR", "")
    roots = [Path(item) for item in configured.split(os.pathsep) if item]
    roots.extend([DSH_HOME / "memes", DSH_HOME / "meme", DSH_HOME / "stickers"])
    return [root for root in roots if root.is_dir()]


def _meme_pack_root() -> Path:
    return DSH_HOME / "meme-packs"


def _meme_roots() -> list[Path]:
    roots = _meme_flat_roots()
    packs = _meme_pack_root()
    if packs.is_dir():
        roots.append(packs)
    return roots


def _pack_meme_items() -> list[dict[str, Any]]:
    root = _meme_pack_root()
    if not root.is_dir():
        return []
    items: list[dict[str, Any]] = []
    for db_path in sorted(root.glob("*/index.db")):
        pack_root = db_path.parent.resolve()
        try:
            con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
            rows = con.execute("select path, tag, caption, keywords, mtime from memes").fetchall()
            con.close()
        except sqlite3.Error:
            continue
        for relative_path, tag, caption, keywords, mtime in rows:
            path = (pack_root / str(relative_path)).resolve()
            try:
                path.relative_to(pack_root)
            except ValueError:
                continue
            if not path.is_file():
                continue
            desc = str(caption or "").strip() or path.stem.replace("_", " ").replace("-", " ")
            stat = path.stat()
            items.append({"desc": desc, "path": str(path), "size": stat.st_size,
                          "mtime": mtime or stat.st_mtime, "tag": str(tag or ""),
                          "keywords": str(keywords or "")})
    return items


def _all_meme_items() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for root in _meme_flat_roots():
        for path in root.rglob("*"):
            if path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
                continue
            desc = path.stem.replace("_", " ").replace("-", " ")
            stat = path.stat()
            item = {"desc": desc, "path": str(path), "size": stat.st_size, "mtime": stat.st_mtime,
                    "tag": "", "keywords": ""}
            if item["path"] not in seen:
                seen.add(item["path"])
                items.append(item)
    for item in _pack_meme_items():
        if item["path"] not in seen:
            seen.add(item["path"])
            items.append(item)
    return items


def meme_list(query: str = "", limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
    items = _all_meme_items()
    needle = query.casefold().strip()
    if needle:
        items = [item for item in items if needle in item["desc"].casefold()
                 or needle in str(item["path"]).casefold()
                 or needle in str(item.get("keywords", "")).casefold()
                 or needle in str(item.get("tag", "")).casefold()]
    items.sort(key=lambda item: (item["desc"].casefold(), item["path"]))
    return items[max(0, offset):max(0, offset) + max(1, min(limit, 200))]


def match_meme(desc: str = "", path: str = "") -> Path:
    if path:
        candidate = Path(path).resolve()
        if any(candidate.is_relative_to(root.resolve()) for root in _meme_roots()) and candidate.is_file():
            return candidate
        raise DshError("Meme not found", "not_found")
    needle = desc.casefold().strip()
    if not needle:
        raise DshError("Meme not found", "not_found")
    best: dict[str, Any] | None = None
    best_score = 0.0
    needle_words = set(needle.replace("，", " ").replace(",", " ").split())
    for item in _all_meme_items():
        caption = item["desc"].casefold()
        keywords = str(item.get("keywords", "")).casefold()
        score = 0.0
        if needle == caption:
            score = 1.0
        elif needle in caption or caption in needle:
            score = 0.9
        elif needle in keywords:
            score = 0.85
        else:
            score = difflib.SequenceMatcher(None, needle, caption).ratio()
            words = set((keywords + " " + caption).replace("，", " ").replace(",", " ").split())
            if needle_words and words:
                overlap = len(needle_words & words) / len(needle_words)
                score = max(score, 0.5 + 0.4 * overlap)
        if score > best_score:
            best_score, best = score, item
    if best and best_score >= 0.42:
        return Path(best["path"])
    raise DshError("Meme not found", "not_found")


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()
