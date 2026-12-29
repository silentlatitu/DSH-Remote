# SPDX-License-Identifier: Apache-2.0
"""Adapt DSH session/follow events to the mobile SSE protocol."""
from __future__ import annotations

import base64
import http.client
import json
import os
from pathlib import Path
import queue
import socket
import struct
import subprocess
import threading
from typing import Any, Iterator
import uuid

import dshapi


_QUESTION_CACHE: dict[str, list[dict[str, Any]]] = {}
_QUESTION_CACHE_LOCK = threading.Lock()


def _frame(event: dict[str, Any], seq: int) -> dict[str, Any] | None:
    if event.get("type") == "assistant-stream" and isinstance(event.get("frame"), dict):
        stream = event["frame"]
        kind = str(stream.get("type", ""))
        if kind == "start":
            return {"type": "turn/start", "data": stream, "seq": seq}
        if kind == "end":
            return {"type": "turn/end", "data": stream, "seq": seq}
        chunk = stream.get("chunk") if isinstance(stream.get("chunk"), dict) else {}
        chunk_type = str(chunk.get("type", "")).casefold().replace("_", "/").replace("-", "/")
        text = str(chunk.get("text") or chunk.get("delta") or "")
        if chunk_type in {"reasoning", "reasoning/delta", "thinking"}:
            return {"type": "reasoning", "text": text, "seq": seq}
        if chunk_type in {"text", "text/delta", "delta", "content/delta"}:
            return {"type": "delta", "text": text, "seq": seq}
        if chunk_type in {"tool/call", "toolcall"}:
            return {"type": "tool/call", "data": chunk, "seq": seq}
        if chunk_type in {"tool/result", "toolresult"}:
            return {"type": "tool/result", "data": chunk, "seq": seq}
        return None
    if event.get("type") == "event" and isinstance(event.get("event"), dict):
        durable = event["event"]
        kind = str(durable.get("type", ""))
        data = durable.get("data") if isinstance(durable.get("data"), dict) else {}
    else:
        kind = str(event.get("type") or event.get("kind") or event.get("event") or "")
        data = event.get("data") if isinstance(event.get("data"), dict) else event
    lowered = kind.casefold().replace("_", "/").replace("-", "/")
    frame: dict[str, Any] | None = None
    if lowered in {"reasoning", "thinking", "reasoning/delta", "message/reasoning"}:
        frame = {"type": "reasoning", "text": str(data.get("text") or data.get("delta") or "")}
    elif lowered in {"delta", "text", "text/delta", "message/delta", "content/delta"}:
        frame = {"type": "delta", "text": str(data.get("text") or data.get("delta") or "")}
    elif lowered in {"turn/start", "turnstart", "start", "message/start"}:
        frame = {"type": "turn/start", "data": data}
    elif lowered in {"turn/end", "turnend", "done", "complete", "message/end", "finished"}:
        frame = {"type": "turn/end", "data": data}
    elif lowered in {"tool/call", "toolcall", "tool/start", "function/call"}:
        name = str(data.get("name") or data.get("tool") or "")
        arguments = data.get("arguments") if data.get("arguments") is not None else data.get("args")
        note = dshapi.questionnaire_text(arguments) if name in dshapi.QUESTIONNAIRE_TOOLS else ""
        if note:
            call_id = str(data.get("callId") or data.get("toolCallId") or data.get("id") or "")
            if call_id:
                with _QUESTION_CACHE_LOCK:
                    if len(_QUESTION_CACHE) > 512:
                        _QUESTION_CACHE.clear()
                    _QUESTION_CACHE[call_id] = dshapi.questionnaire_questions(arguments)
            frame = {"type": "delta", "text": "\n\n" + note + "\n\n", "questionnaire": "call"}
        else:
            frame = {"type": "tool/call", "data": data}
    elif lowered in {"tool/result", "toolresult", "tool/end", "function/result"}:
        message = data.get("message") if isinstance(data.get("message"), dict) else data
        source = message.get("source") if isinstance(message.get("source"), dict) else {}
        call_id = str(message.get("toolCallId") or message.get("callId") or source.get("callId") or "")
        with _QUESTION_CACHE_LOCK:
            known = call_id in _QUESTION_CACHE
            questions = _QUESTION_CACHE.get(call_id)
        outcome, note = dshapi.questionnaire_tool_result(data, questions) if known else ("", "")
        if outcome == "answered" and note:
            frame = {"type": "delta", "text": "\n\n" + note + "\n\n", "questionnaire": "result"}
        else:
            frame = {"type": "tool/result", "data": data}
    elif lowered in {"state", "session/state", "status"}:
        frame = {"type": "state", "state": data.get("state") if isinstance(data.get("state"), dict) else data}
    elif lowered in {"error", "failed", "failure"}:
        frame = {"type": "error", "error": str(data.get("message") or data.get("error") or kind)}
    if frame is not None:
        frame["seq"] = seq
    return frame


def _events_from_value(value: Any) -> Iterator[dict[str, Any]]:
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                yield item
    elif isinstance(value, dict):
        nested = value.get("events") or value.get("items")
        if isinstance(nested, list):
            for item in nested:
                if isinstance(item, dict):
                    yield item
        else:
            yield value


def _follow_http(sid: str) -> Iterator[dict[str, Any]]:
    host, port = dshapi.discover_authority()
    rpc_id = uuid.uuid4().hex
    payload = json.dumps({
        "type": "client-request",
        "rpcId": rpc_id,
        "method": "session/follow",
        "payload": {"args": {"sessionId": sid, "sid": sid}},
    }).encode("utf-8")
    connection = http.client.HTTPConnection(host, port, timeout=90)
    connection.request("POST", "/api/session/follow", body=payload, headers={
        "Content-Type": "application/json",
        "Cookie": dshapi._auth_cookie(port),
        "X-Request-Id": rpc_id,
    })
    response = connection.getresponse()
    if response.status != 200:
        detail = response.read(4096).decode("utf-8", "replace")
        connection.close()
        raise dshapi.DshError(f"DSH follow failed ({response.status}): {detail[:200]}")
    seq = 0
    buffered = b""
    try:
        while True:
            chunk = response.read1(65536) if hasattr(response, "read1") else response.read(65536)
            if not chunk:
                break
            buffered += chunk
            if len(buffered) > 262144:
                raise dshapi.DshError("DSH stream frame exceeds 256KB")
            while b"\n" in buffered:
                line, buffered = buffered.split(b"\n", 1)
                line = line.strip()
                if not line or line.startswith(b":"):
                    continue
                if line.startswith(b"data:"):
                    line = line[5:].strip()
                try:
                    body = json.loads(line.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    continue
                if isinstance(body, dict) and isinstance(body.get("result"), dict):
                    result = body["result"]
                    if not result.get("ok"):
                        yield {"type": "error", "error": str(result.get("error") or "DSH stream error"), "seq": seq}
                        continue
                    body = result.get("value")
                for event in _events_from_value(body):
                    seq += 1
                    frame = _frame(event, seq)
                    if frame:
                        yield frame
    finally:
        connection.close()


def _recv_exact(connection: socket.socket, length: int) -> bytes:
    data = bytearray()
    while len(data) < length:
        chunk = connection.recv(length - len(data))
        if not chunk:
            raise dshapi.DshError("DSH WebSocket closed")
        data.extend(chunk)
    return bytes(data)


def _send_ws(connection: socket.socket, value: dict[str, Any], opcode: int = 1) -> None:
    payload = json.dumps(value, separators=(",", ":")).encode("utf-8") if opcode == 1 else value
    mask = os.urandom(4)
    length = len(payload)
    header = bytearray([0x80 | opcode])
    if length < 126:
        header.append(0x80 | length)
    elif length <= 65535:
        header.append(0x80 | 126)
        header.extend(struct.pack(">H", length))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack(">Q", length))
    header.extend(mask)
    masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    connection.sendall(bytes(header) + masked)


def _recv_ws(connection: socket.socket) -> tuple[int, bytes] | None:
    fragments = bytearray()
    message_opcode = 0
    while True:
        first, second = _recv_exact(connection, 2)
        final, opcode = bool(first & 0x80), first & 0x0F
        masked, length = bool(second & 0x80), second & 0x7F
        if length == 126:
            length = struct.unpack(">H", _recv_exact(connection, 2))[0]
        elif length == 127:
            length = struct.unpack(">Q", _recv_exact(connection, 8))[0]
        if length > 1048576:
            raise dshapi.DshError("DSH WebSocket frame is too large")
        mask = _recv_exact(connection, 4) if masked else b""
        payload = _recv_exact(connection, length)
        if masked:
            payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
        if opcode == 8:
            return None
        if opcode == 9:
            _send_ws(connection, payload, 10)
            continue
        if opcode == 10:
            continue
        if opcode in (1, 2):
            message_opcode = opcode
            fragments.extend(payload)
        elif opcode == 0 and message_opcode:
            fragments.extend(payload)
        else:
            raise dshapi.DshError("Unsupported DSH WebSocket frame")
        if final:
            return message_opcode, bytes(fragments)


def _websocket(port: int) -> socket.socket:
    connection = socket.create_connection(("127.0.0.1", port), timeout=8)
    connection.settimeout(90)
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    authority = f"127.0.0.1:{port}"
    headers = [
        "GET /api/remote.mux HTTP/1.1",
        f"Host: {authority}",
        "Upgrade: websocket",
        "Connection: Upgrade",
        f"Sec-WebSocket-Key: {key}",
        "Sec-WebSocket-Version: 13",
        f"Origin: http://{authority}",
        f"Cookie: {dshapi._auth_cookie(port)}",
        "\r\n",
    ]
    connection.sendall("\r\n".join(headers).encode("ascii"))
    response = bytearray()
    while b"\r\n\r\n" not in response:
        chunk = connection.recv(4096)
        if not chunk or len(response) > 16384:
            connection.close()
            raise dshapi.DshError("Invalid DSH WebSocket handshake")
        response.extend(chunk)
    status = bytes(response).split(b"\r\n", 1)[0]
    if b" 101 " not in status:
        connection.close()
        code = "not_found" if b" 404 " in status else "dsh_busy"
        raise dshapi.DshError(f"DSH WebSocket handshake failed: {status.decode('latin1', 'replace')}", code)
    return connection


def _follow_websocket(sid: str) -> Iterator[dict[str, Any]]:
    _, port = dshapi.discover_authority()
    connection = _websocket(port)
    stream_id = uuid.uuid4().hex
    try:
        _send_ws(connection, {
            "type": "open",
            "streamId": stream_id,
            "endpoint": "session/follow",
            "payload": {"args": {"request": {"address": {"kind": "session", "sessionId": sid},
                                               "assistantStream": True, "maxMessages": 20}}},
        })
        seq = 0
        while True:
            received = _recv_ws(connection)
            if received is None:
                break
            _, payload = received
            message = json.loads(payload.decode("utf-8"))
            if message.get("streamId") != stream_id:
                continue
            kind = message.get("type")
            if kind == "error":
                detail = message.get("error") if isinstance(message.get("error"), dict) else {}
                raise dshapi.DshError(str(detail.get("message") or "DSH stream error"))
            if kind == "end":
                break
            if kind != "item":
                continue
            for event in _events_from_value(message.get("value")):
                seq += 1
                frame = _frame(event, seq)
                if frame:
                    yield frame
    finally:
        try:
            _send_ws(connection, {"type": "cancel", "streamId": stream_id}, 1)
        except OSError:
            pass
        connection.close()


def follow(sid: str, stop: threading.Event | None = None) -> Iterator[dict[str, Any]]:
    if native_available():
        yield from _follow_native(sid, stop)
        return
    try:
        yield from _follow_websocket(sid)
    except dshapi.DshError as exc:
        if exc.code != "not_found":
            raise
        yield from _follow_http(sid)


_NATIVE_BASE = Path(__file__).resolve().parent.parent / "native" / "dsh-remote-native.exe"
NATIVE_EXE = Path(os.environ.get("DSH_NATIVE_EXE", str(_NATIVE_BASE.with_name("dsh-remote-native-new.exe") if _NATIVE_BASE.with_name("dsh-remote-native-new.exe").is_file() else _NATIVE_BASE)))


def native_available() -> bool:
    return os.environ.get("DSH_NATIVE_DISABLE") != "1" and NATIVE_EXE.is_file()


def native_events(sid: str, kind: str, cookie: str, origin: str,
                  stop: threading.Event | None = None) -> Iterator[dict[str, Any]]:
    """Yield the native reader's JSON lines until it exits or ``stop`` is set.

    A blocked ``stdout.readline`` cannot observe a stop flag, so the pipe is
    drained by a helper thread and this generator polls a bounded queue.
    Bridging the SSE close/shutdown signal into ``stop`` therefore terminates
    the child promptly instead of waiting for its next output frame.
    """
    if stop is not None and stop.is_set():
        return
    environment = os.environ.copy()
    environment.update({"DSH_NATIVE_KIND": kind, "DSH_NATIVE_SID": sid, "DSH_NATIVE_COOKIE": cookie, "DSH_NATIVE_ORIGIN": origin})
    process = subprocess.Popen([str(NATIVE_EXE), "stream"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               text=True, encoding="utf-8", errors="replace", env=environment,
                               creationflags=0x08000000 if os.name == "nt" else 0)
    lines: queue.Queue[str | None] = queue.Queue()

    def pump() -> None:
        try:
            if process.stdout is not None:
                for line in process.stdout:
                    lines.put(line)
        except (OSError, ValueError):
            pass
        finally:
            lines.put(None)

    threading.Thread(target=pump, name=f"native-stream-{sid}", daemon=True).start()
    try:
        while True:
            if stop is not None and stop.is_set():
                break
            try:
                line = lines.get(timeout=0.2)
            except queue.Empty:
                continue
            if line is None:
                break
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                yield value
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
        if process.stdout is not None:
            try:
                process.stdout.close()
            except (OSError, ValueError):
                pass


def _follow_native(sid: str, stop: threading.Event | None = None) -> Iterator[dict[str, Any]]:
    _, port = dshapi.discover_authority()
    seq = 0
    for message in native_events(sid, "dsh", dshapi._auth_cookie(port), f"http://127.0.0.1:{port}", stop):
        kind = message.get("type")
        if kind == "error":
            error = message.get("error")
            if isinstance(error, dict):
                raise dshapi.DshError(str(error.get("message") or error.get("error") or "DSH native stream error"), str(error.get("code") or "dsh_busy"))
            raise dshapi.DshError(str(error or "DSH native stream error"))
        if kind == "end":
            break
        if kind != "item":
            continue
        for event in _events_from_value(message.get("value")):
            seq += 1
            frame = _frame(event, seq)
            if frame:
                yield frame


def workspace_snapshot(timeout: float = 10.0) -> dict[str, list[str]]:
    """Read DSH NEXT's workspace baseline (global pinned/archived session ids).

    DSH NEXT has no ``session/pin`` or ``session/archive`` RPC: the state lives
    on the workspace controller and is only exposed as the first frame of the
    ``workspace/follow`` stream.  Open it briefly, take the baseline and cancel.
    """
    _, port = dshapi.discover_authority()
    connection = _websocket(port)
    connection.settimeout(timeout)
    stream_id = uuid.uuid4().hex
    try:
        _send_ws(connection, {
            "type": "open",
            "streamId": stream_id,
            "endpoint": "workspace/follow",
            "payload": {"args": {}},
        })
        while True:
            received = _recv_ws(connection)
            if received is None:
                break
            try:
                message = json.loads(received[1].decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                continue
            if message.get("streamId") != stream_id:
                continue
            kind = message.get("type")
            if kind == "error":
                detail = message.get("error") if isinstance(message.get("error"), dict) else {}
                raise dshapi.DshError(str(detail.get("message") or "DSH workspace stream error"))
            if kind != "item":
                continue
            value = message.get("value")
            if isinstance(value, dict) and value.get("type") == "baseline" and isinstance(value.get("value"), dict):
                baseline = value["value"]
                return {
                    "archived": [str(item) for item in baseline.get("archivedSessionIds") or []],
                    "pinned": [str(item) for item in baseline.get("pinnedSessionIds") or []],
                }
    finally:
        try:
            _send_ws(connection, {"type": "cancel", "streamId": stream_id}, 1)
        except OSError:
            pass
        connection.close()
    raise dshapi.DshError("DSH workspace stream ended before the baseline")
