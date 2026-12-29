# SPDX-License-Identifier: Apache-2.0
"""Hermetic tests for the LocalMaxxer backend.

There is no HTTP API to mock: LocalMaxxer's engine speaks length-prefixed JSON
frames over stdin/stdout.  These tests run a tiny fake ``lmx-engine`` as a
real child process (so framing, the reader thread and request/response ids
are exercised) and drive the public module API exactly like bridge.py would.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "bridge"
if str(BRIDGE) not in sys.path:
    sys.path.insert(0, str(BRIDGE))

_RUNTIME = tempfile.TemporaryDirectory(prefix="dsh-remote-localmax-tests-")
os.environ.setdefault("DSH_DATA_DIR", _RUNTIME.name)

import dshapi  # noqa: E402
import localmaxbackend  # noqa: E402

ORIGINAL_ENGINE = localmaxbackend.ENGINE

FAKE_ENGINE = r'''
import json
import struct
import sys
import threading

_write_lock = threading.Lock()
_cancels = {}
_cancels_lock = threading.Lock()


def send(message):
    data = json.dumps(message, ensure_ascii=False).encode("utf-8")
    with _write_lock:
        sys.stdout.buffer.write(struct.pack("<I", len(data)) + data)
        sys.stdout.buffer.flush()


def generate(message):
    gen_id = message["id"]
    messages = message.get("messages") or []
    last = ""
    for item in reversed(messages):
        if item.get("role") == "user":
            last = str(item.get("content") or "")
            break
    send({"type": "gen_start", "id": gen_id, "prompt_tokens": 10, "prefilled_tokens": 0})
    if "slow" in last:
        with _cancels_lock:
            event = _cancels.setdefault(gen_id, threading.Event())
        send({"type": "tokens", "id": gen_id, "text": "部分", "count": 1})
        cancelled = event.wait(8)
        if cancelled:
            send({"type": "done", "id": gen_id, "cancelled": True, "stats": {}})
        else:
            send({"type": "tokens", "id": gen_id, "text": "完成", "count": 1})
            send({"type": "done", "id": gen_id, "cancelled": False,
                  "stats": {"prompt_tokens": 10, "tokens": 2}})
        return
    send({"type": "tokens", "id": gen_id, "text": "想一下", "count": 1, "think": True})
    send({"type": "tokens", "id": gen_id, "text": "", "count": 1, "think": True, "think_done": True})
    for piece in ["你", "好"]:
        send({"type": "tokens", "id": gen_id, "text": piece, "count": 1})
    send({"type": "done", "id": gen_id, "cancelled": False,
          "stats": {"prompt_tokens": 10, "tokens": 3, "context_used": 13,
                    "model": message.get("model", "")}})


def main():
    send({"type": "hello", "engine": "lmx-engine", "version": "0.3.0", "protocol": 1,
          "phase": 1, "inference": True})
    stream = sys.stdin.buffer
    while True:
        header = stream.read(4)
        if len(header) < 4:
            return
        size = struct.unpack("<I", header)[0]
        body = stream.read(size)
        if len(body) < size:
            return
        message = json.loads(body.decode("utf-8"))
        kind = message.get("type")
        mid = message.get("id")
        if kind == "hello":
            send({"type": "hello", "engine": "lmx-engine", "version": "0.3.0", "protocol": 1,
                  "phase": 1, "inference": True, "id": mid, "downloaded": ["qwen4-35b-a3b"]})
        elif kind == "recommend":
            send({"type": "plan", "id": mid, "plan": {"models": [
                {"id": "qwen4-35b-a3b", "name": "Qwen4 35B-A3B", "context_max": 4096,
                 "runs": True, "tools": True, "variants": [{"id": "ud_q5_k_m", "label": "High 5-bit"}]},
                {"id": "lfm2.5-8b-a1b", "name": "LFM2.5 8B-A1B", "context_max": 65536,
                 "runs": True, "tools": True, "variants": []},
            ]}})
        elif kind == "memory":
            send({"type": "memory", "id": mid, "ram_mb": 0, "vram_mb": 0,
                  "loaded": False, "model": None})
        elif kind == "generate":
            threading.Thread(target=generate, args=(message,), daemon=True).start()
        elif kind == "cancel":
            with _cancels_lock:
                event = _cancels.get(mid)
            if event is not None:
                event.set()
        elif kind == "shutdown":
            return


if __name__ == "__main__":
    main()
'''


class Collector:
    """Consume follow() on a worker thread so tests can observe frames live."""

    def __init__(self, sid: str) -> None:
        self.frames: list[dict] = []
        self.errors: list[BaseException] = []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(sid,), daemon=True)
        self.thread.start()

    def _run(self, sid: str) -> None:
        try:
            for frame in localmaxbackend.follow(sid, self.stop):
                self.frames.append(frame)
        except BaseException as exc:  # noqa: BLE001
            self.errors.append(exc)

    def wait_for(self, predicate, timeout: float = 10.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate(list(self.frames)):
                return True
            if self.errors:
                raise AssertionError(f"follow raised: {self.errors[0]!r}")
            time.sleep(0.02)
        return False

    def close(self) -> None:
        self.stop.set()
        self.thread.join(timeout=4)
        if self.thread.is_alive():
            raise AssertionError("follow() did not stop after its stop event was set")


def texts(frames: list[dict], kind: str) -> str:
    return "".join(str(frame.get("text") or "") for frame in frames if frame.get("type") == kind)


class LocalMaxBackendTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="dsh-remote-localmax-")
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name) / "work"
        self.work.mkdir()
        self.script = Path(self.tmp.name) / "fake_engine.py"
        self.script.write_text(FAKE_ENGINE, encoding="utf-8")
        localmaxbackend.STORE_FILE = Path(self.tmp.name) / "data" / "localmax-sessions.json"
        localmaxbackend.reset_state()
        self.engine = localmaxbackend.LocalMaxxEngine(argv=[sys.executable, str(self.script)])
        localmaxbackend.ENGINE = self.engine
        self.addCleanup(self._cleanup)

    def _cleanup(self) -> None:
        localmaxbackend.ENGINE = ORIGINAL_ENGINE
        try:
            self.engine.stop()
        finally:
            localmaxbackend.reset_state()

    def new_session(self) -> str:
        created = localmaxbackend.create(str(self.work), "auto")
        return str(created["id"])

    # -- transport ---------------------------------------------------------
    def test_transport_request_and_hello(self) -> None:
        reply = self.engine.request({"type": "hello"}, {"hello"}, timeout=5)
        self.assertEqual(reply.get("version"), "0.3.0")
        plan = self.engine.request({"type": "recommend"}, {"plan"}, timeout=5)
        self.assertEqual(plan["plan"]["models"][0]["id"], "qwen4-35b-a3b")
        # the same process answers a second request (reader thread + id routing work)
        again = self.engine.request({"type": "memory"}, {"memory"}, timeout=5)
        self.assertIn("ram_mb", again)

    # -- catalog / sessions ------------------------------------------------
    def test_model_catalog_and_group(self) -> None:
        catalog = localmaxbackend.model_catalog()
        self.assertEqual(len(catalog["groups"]), 1)
        group = catalog["groups"][0]
        self.assertEqual(group["id"], "localmax")
        self.assertEqual(group["name"], "LocalMax / 本地 AI")
        models = group["models"]
        self.assertEqual([row["id"] for row in models], ["qwen4-35b-a3b", "lfm2.5-8b-a1b"])
        self.assertTrue(models[0]["downloaded"])
        self.assertEqual(models[0]["context"], 4096)
        self.assertFalse(models[1]["downloaded"])
        self.assertEqual(models[0]["reasoning"]["defaultEffort"], "high")
        self.assertEqual([item["id"] for item in models[0]["reasoning"]["efforts"]], ["high", "off"])

    def test_create_sessions_and_persistence(self) -> None:
        created = localmaxbackend.create(str(self.work), "auto")
        sid = created["id"]
        self.assertTrue(sid.startswith("localmax_"))
        self.assertEqual(created["backend"], "localmax")
        self.assertEqual(created["cwd"], str(self.work))
        self.assertFalse(created["running"])
        rows = localmaxbackend.sessions(50, "all")
        self.assertEqual([row["id"] for row in rows], [sid])
        self.assertEqual(localmaxbackend.state(sid)["running"], False)

        # reload from disk: the session survives a fresh in-memory state
        localmaxbackend.reset_state()
        rows = localmaxbackend.sessions(50, "all")
        self.assertEqual([row["id"] for row in rows], [sid])
        self.assertEqual(localmaxbackend.messages(sid)[0], [])

    # -- prompt / follow ---------------------------------------------------
    def test_prompt_streams_delta_reasoning_and_turn_end(self) -> None:
        sid = self.new_session()
        collector = Collector(sid)
        accepted = localmaxbackend.prompt(sid, "hello", "req-1", "queue")
        self.assertEqual(accepted["requestId"], "req-1")
        self.assertTrue(accepted["accepted"])
        self.assertTrue(collector.wait_for(
            lambda frames: any(frame.get("type") == "turn/end" for frame in frames)))
        collector.close()
        self.assertEqual(collector.errors, [])
        frames = collector.frames
        kinds = [frame["type"] for frame in frames]
        self.assertEqual(kinds[0], "turn/start")
        self.assertEqual(kinds[-1], "turn/end")
        self.assertEqual(texts(frames, "delta"), "你好")
        self.assertEqual(texts(frames, "reasoning"), "想一下")
        seqs = [int(frame["seq"]) for frame in frames]
        self.assertEqual(seqs, sorted(seqs))
        self.assertEqual(len(set(seqs)), len(seqs))
        end = frames[-1]
        self.assertFalse(end["data"]["cancelled"])
        self.assertEqual(end["data"]["stats"].get("tokens"), 3)
        self.assertEqual(end["data"]["model"], "qwen4-35b-a3b")

        self.assertFalse(localmaxbackend.state(sid)["running"])
        rows, more = localmaxbackend.messages(sid, 50)
        self.assertFalse(more)
        self.assertEqual([row["role"] for row in rows], ["user", "assistant"])
        self.assertEqual(rows[0]["text"], "hello")
        self.assertEqual(rows[0]["requestId"], "req-1")
        self.assertEqual(rows[1]["text"], "你好")
        self.assertEqual(rows[1]["reasoning"], "想一下")
        self.assertEqual(rows[1]["stats"]["tokens"], 3)
        stats = localmaxbackend.stats(sid)
        self.assertEqual(stats["model"], "qwen4-35b-a3b")
        self.assertEqual(stats["turns"], 1)
        self.assertEqual(stats["tokens"], 3)

    def test_follow_while_idle_waits_for_next_turn(self) -> None:
        sid = self.new_session()
        collector = Collector(sid)
        time.sleep(0.35)
        self.assertEqual(collector.frames, [])
        self.assertTrue(collector.thread.is_alive(), "idle follow() must not end")
        localmaxbackend.prompt(sid, "hello", "req-idle", "queue")
        self.assertTrue(collector.wait_for(
            lambda frames: any(frame.get("type") == "turn/end" for frame in frames)))
        collector.close()
        self.assertEqual(texts(collector.frames, "delta"), "你好")
        # a follow() that connects after the turn has finished does not replay old frames
        late = Collector(sid)
        time.sleep(0.35)
        self.assertEqual(late.frames, [])
        late.close()

    def test_reconnect_replays_the_running_turn(self) -> None:
        sid = self.new_session()
        first = Collector(sid)
        localmaxbackend.prompt(sid, "slow please", "req-slow", "queue")
        self.assertTrue(first.wait_for(lambda frames: texts(frames, "delta") == "部分"))
        # a second SSE reader attaches mid-turn: it must get turn/start .. current deltas
        second = Collector(sid)
        self.assertTrue(second.wait_for(lambda frames: texts(frames, "delta") == "部分"))
        self.assertEqual(second.frames[0]["type"], "turn/start")
        self.assertTrue(localmaxbackend.cancel(sid)["cancelled"])
        self.assertTrue(first.wait_for(lambda frames: any(f.get("type") == "turn/end" for f in frames)))
        self.assertTrue(second.wait_for(lambda frames: any(f.get("type") == "turn/end" for f in frames)))
        first.close()
        second.close()
        self.assertTrue(first.frames[-1]["data"]["cancelled"])
        self.assertTrue(second.frames[-1]["data"]["cancelled"])
        rows, _ = localmaxbackend.messages(sid, 50)
        self.assertEqual(rows[-1]["role"], "assistant")
        self.assertEqual(rows[-1]["text"], "部分")
        self.assertTrue(rows[-1].get("cancelled"))
        self.assertFalse(localmaxbackend.state(sid)["running"])

    def test_second_prompt_while_running_is_rejected(self) -> None:
        sid = self.new_session()
        collector = Collector(sid)
        localmaxbackend.prompt(sid, "slow please", "req-slow", "queue")
        self.assertTrue(collector.wait_for(lambda frames: texts(frames, "delta") == "部分"))
        with self.assertRaises(dshapi.DshError) as caught:
            localmaxbackend.prompt(sid, "hello", "req-2", "queue")
        self.assertEqual(caught.exception.code, "busy")
        self.assertTrue(localmaxbackend.state(sid)["running"])
        localmaxbackend.cancel(sid)
        self.assertTrue(collector.wait_for(lambda frames: any(f.get("type") == "turn/end" for f in frames)))
        collector.close()
        # after the cancellation the next prompt is accepted again
        again = Collector(sid)
        localmaxbackend.prompt(sid, "hello", "req-3", "queue")
        self.assertTrue(again.wait_for(lambda frames: any(f.get("type") == "turn/end" for f in frames)))
        again.close()
        self.assertEqual(texts(again.frames, "delta"), "你好")

    def test_select_model_and_effort_apply_to_prompt(self) -> None:
        sid = self.new_session()
        selected = localmaxbackend.select_model(sid, "lfm2.5-8b-a1b", "off")
        self.assertEqual(selected["model"], "lfm2.5-8b-a1b")
        self.assertEqual(selected["reasoningEffort"], "off")
        self.assertEqual(localmaxbackend.state(sid)["model"], "lfm2.5-8b-a1b")
        collector = Collector(sid)
        localmaxbackend.prompt(sid, "hello", "req-model", "queue")
        self.assertTrue(collector.wait_for(lambda frames: any(f.get("type") == "turn/end" for f in frames)))
        collector.close()
        start = collector.frames[0]
        self.assertEqual(start["type"], "turn/start")
        self.assertEqual(start["data"]["model"], "lfm2.5-8b-a1b")
        # empty model keeps the current selection; a localmax/ prefix is stripped
        self.assertEqual(localmaxbackend.select_model(sid, "", "")["model"], "lfm2.5-8b-a1b")
        self.assertEqual(localmaxbackend.select_model(sid, "localmax/qwen4-35b-a3b")["model"], "qwen4-35b-a3b")

    # -- history / session management --------------------------------------
    def test_history_pagination_and_session_operations(self) -> None:
        sid = self.new_session()
        for index in range(2):
            collector = Collector(sid)
            localmaxbackend.prompt(sid, f"hello {index}", f"req-{index}", "queue")
            self.assertTrue(collector.wait_for(lambda frames: any(f.get("type") == "turn/end" for f in frames)))
            collector.close()
        rows, more = localmaxbackend.messages(sid, 50)
        self.assertEqual([row["role"] for row in rows], ["user", "assistant", "user", "assistant"])
        self.assertFalse(more)
        latest, more = localmaxbackend.messages(sid, 1)
        self.assertEqual(len(latest), 1)
        self.assertTrue(more)
        self.assertEqual(latest[0]["role"], "assistant")
        older, more = localmaxbackend.messages(sid, 10, before=str(latest[0]["seq"]))
        self.assertEqual([row["seq"] for row in older], [1, 2, 3])
        self.assertFalse(more)

        self.assertEqual(localmaxbackend.last_user_text(sid), "hello 1")
        self.assertIn("[USER]", localmaxbackend.export_conversation(sid))
        self.assertEqual([row["id"] for row in localmaxbackend.search("hello 0")], [sid])
        self.assertEqual(localmaxbackend.search("nothing matches this"), [])

        localmaxbackend.rename(sid, "我的本地会话")
        localmaxbackend.pin(sid, True)
        rows = localmaxbackend.sessions(50, "all")
        self.assertEqual(rows[0]["title"], "我的本地会话")
        self.assertTrue(rows[0]["pinned"])
        localmaxbackend.archive(sid, True)
        self.assertEqual(localmaxbackend.sessions(50, "exclude"), [])
        self.assertEqual([row["id"] for row in localmaxbackend.sessions(50, "only")], [sid])
        localmaxbackend.archive(sid, False)
        self.assertEqual([row["id"] for row in localmaxbackend.sessions(50, "exclude")], [sid])
        self.assertTrue(localmaxbackend.messages(sid)[0][0]["text"])

    def test_store_survives_reload(self) -> None:
        sid = self.new_session()
        collector = Collector(sid)
        localmaxbackend.prompt(sid, "hello", "req-persist", "queue")
        self.assertTrue(collector.wait_for(lambda frames: any(f.get("type") == "turn/end" for f in frames)))
        collector.close()
        localmaxbackend.reset_state()
        rows, _ = localmaxbackend.messages(sid, 50)
        self.assertEqual([row["text"] for row in rows], ["hello", "你好"])
        self.assertEqual(localmaxbackend.state(sid)["running"], False)
        self.assertEqual([row["id"] for row in localmaxbackend.sessions(50, "all")], [sid])

    # -- workspace ---------------------------------------------------------
    def test_workspace_list_and_read(self) -> None:
        sid = self.new_session()
        (self.work / "note.txt").write_text("本地文件", encoding="utf-8")
        listing = localmaxbackend.ws_list(sid, "")
        names = [entry["name"] for entry in listing["entries"]]
        self.assertIn("note.txt", names)
        value = localmaxbackend.ws_read(sid, "note.txt")
        self.assertEqual(value["text"], "本地文件")
        self.assertTrue(value["eof"])
        outside = Path(self.tmp.name) / "outside.txt"
        outside.write_text("secret", encoding="utf-8")
        with self.assertRaises(PermissionError):
            localmaxbackend.ws_read(sid, str(outside))

    # -- error paths -------------------------------------------------------
    def test_missing_engine_is_unavailable(self) -> None:
        sid = self.new_session()
        missing = localmaxbackend.LocalMaxxEngine(executable=Path(self.tmp.name) / "nope" / "lmx-engine.exe")
        localmaxbackend.ENGINE = missing
        self.assertFalse(missing.available())
        self.assertFalse(missing.engine_exe() is not None)
        with self.assertRaises(dshapi.DshError) as caught:
            localmaxbackend.model_catalog()
        self.assertEqual(caught.exception.code, "localmax_unavailable")
        with self.assertRaises(dshapi.DshError) as caught:
            localmaxbackend.prompt(sid, "hello", "req-missing", "queue")
        self.assertEqual(caught.exception.code, "localmax_unavailable")
        self.assertFalse(localmaxbackend.state(sid)["running"])
        # the store is local: sessions still list without the engine
        self.assertEqual([row["id"] for row in localmaxbackend.sessions(50, "all")], [sid])

    def test_unknown_sid_and_attachments(self) -> None:
        with self.assertRaises(dshapi.DshError) as caught:
            localmaxbackend.state("localmax_doesnotexist")
        self.assertEqual(caught.exception.code, "not_found")
        sid = self.new_session()
        with self.assertRaises(dshapi.DshError) as caught:
            localmaxbackend.prompt(sid, "hello", "req-attachment", "queue",
                                   images=[{"source": {"kind": "base64"}}])
        self.assertEqual(caught.exception.code, "attachment_not_supported")
        self.assertFalse(localmaxbackend.state(sid)["running"])


if __name__ == "__main__":
    unittest.main()
