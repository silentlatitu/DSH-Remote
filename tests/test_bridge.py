# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import http.client
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
from urllib import request, error

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bridge"))
import bridge
import dshapi
import dshstream
import kimibackend
import qrcodegen


class QrTests(unittest.TestCase):
    def test_qr_versions_and_svg(self) -> None:
        for size in (1, 20, 100, 250):
            code = qrcodegen.QrCode("DSH Remote " + "x" * size)
            self.assertEqual(code.size, code.version * 4 + 17)
            self.assertIn("<svg", code.svg())
            self.assertEqual(len(code.modules), code.size)

    def test_reed_solomon_interleaving(self) -> None:
        code = qrcodegen.QrCode("x" * 250)
        self.assertGreaterEqual(code.version, 5)
        self.assertEqual(len(code._make_codewords()), qrcodegen._raw_modules(code.version) // 8)


class DshApiTests(unittest.TestCase):
    def test_sessions_normalization(self) -> None:
        value = {"sessions": [{"sessionId": "session-123", "name": "Demo", "workingDirectory": "C:/work", "isPinned": True}]}
        with mock.patch.object(dshapi, "rpc", return_value=value):
            rows = dshapi.sessions()
        self.assertEqual(rows[0]["id"], "session-123")
        self.assertEqual(rows[0]["title"], "Demo")
        self.assertTrue(rows[0]["pinned"])

    def test_messages_content_blocks(self) -> None:
        value = {"events": [{"id": "m1", "role": "assistant", "content": [{"type": "text", "text": "hello"}], "seq": 2}]}
        with mock.patch.object(dshapi, "rpc", return_value=value):
            rows, more = dshapi.messages("session-123")
        self.assertEqual(rows[0]["text"], "hello")
        self.assertFalse(more)

    def test_messages_ignore_non_message_and_internal_events(self) -> None:
        value = {"records": [
            {"type": "event", "event": {"type": "permission/preset", "seq": 0, "data": {"preset": "danger-full-access"}}},
            {"type": "event", "event": {"type": "turn/start", "seq": 1, "data": {"turn": 1}}},
            {"type": "event", "event": {"type": "system/message", "seq": 2, "data": {"message": {
                "id": "s1", "role": "system", "content": [{"type": "text", "text": "system prompt"}],
            }}}},
            {"type": "event", "event": {"type": "user/message", "seq": 3, "data": {
                "id": "r1", "role": "user", "source": {"kind": "runtime-context"},
                "content": [{"type": "text", "text": "runtime context"}],
            }}},
            {"type": "event", "event": {"type": "user/message", "seq": 4, "data": {
                "id": "t1", "role": "user", "source": {"kind": "time-context"},
                "content": [{"type": "text", "text": "time context"}],
            }}},
            {"type": "event", "event": {"type": "user/message", "seq": 5, "data": {
                "id": "t2", "role": "user", "source": {"kind": "user"},
                "content": [{"type": "text", "text": "Time sampled while preparing turn 2, step 1: 2026-12-20"}],
            }}},
            {"type": "event", "event": {"type": "user/message", "seq": 6, "data": {
                "id": "u1", "role": "user", "source": {"kind": "user"}, "content": [{"type": "text", "text": "hi"}],
            }}},
            {"type": "event", "event": {"type": "assistant/message", "seq": 7, "data": {"message": {
                "id": "a1", "role": "assistant", "content": [{"type": "text", "text": "hello"}],
            }}}},
        ]}
        with mock.patch.object(dshapi, "rpc", return_value=value):
            rows, _ = dshapi.messages("session-123")
        self.assertEqual([(row["role"], row["text"]) for row in rows], [("user", "hi"), ("assistant", "hello")])

    def test_rpc_envelope_and_error(self) -> None:
        with mock.patch.object(dshapi, "_credential", return_value="secret"), \
             mock.patch.object(dshapi, "discover_authority", return_value=("127.0.0.1", 1234)), \
             mock.patch.object(dshapi, "_post", return_value={"ok": True, "value": {"answer": 42}}) as post:
            self.assertEqual(dshapi.rpc("session/list"), {"answer": 42})
        self.assertEqual(post.call_args.args[1], "session/list")

    def test_attachment_validation(self) -> None:
        with self.assertRaises(dshapi.DshError):
            dshapi.attachment_path("../secret")


class ScreenshotTests(unittest.TestCase):
    def test_crop_bounds(self) -> None:
        self.assertEqual(bridge._crop_bounds(-1920, 0, 5120, 1440, 0, 100, 800, 600), (0, 100, 800, 600))
        self.assertEqual(bridge._crop_bounds(0, 0, 1920, 1080, 5000, -20, 800, 600), (1919, 0, 1, 600))
        self.assertEqual(bridge._crop_bounds(0, 0, 1920, 1080, None, None, None, None), (0, 0, 1920, 1080))
        with self.assertRaises(ValueError):
            bridge._crop_bounds(0, 0, 1920, 1080, 0, None, 800, 600)


class KimiBackendTests(unittest.TestCase):
    def test_session_normalization(self) -> None:
        value = {"items": [{"id": "session_abc", "title": "Kimi", "cwd": "C:/work", "activity": "turn",
                            "updated_at": "2026-12-17T00:00:00Z", "archived": False}]}
        with mock.patch.object(kimibackend.KIMI, "request", return_value=value):
            rows = kimibackend.sessions()
        self.assertEqual(rows[0]["id"], "session_abc")
        self.assertTrue(rows[0]["running"])
        self.assertEqual(rows[0]["backend"], "kimi")

    def test_create_uses_home_when_workspace_is_empty(self) -> None:
        value = {"id": "session_abc", "workspace_root": str(Path.home())}
        with mock.patch.object(kimibackend.KIMI, "request", return_value=value) as request:
            kimibackend.create("  ")
        self.assertEqual(request.call_args.args[2]["workspace_root"], str(Path.home()))

    def test_turns_to_messages(self) -> None:
        value = {"turns": [{"ordinal": 2, "items": [
            {"type": "user_message", "item_id": "u1", "text": "hello", "attachments": []},
            {"type": "assistant_message", "item_id": "a1", "text": "answer"},
            {"type": "reasoning", "item_id": "r1", "text": "think", "duration_ms": 5},
            {"type": "tool_call", "item_id": "t1", "name": "bash", "input_text": "pwd"},
        ]}], "has_more": False}
        with mock.patch.object(kimibackend.KIMI, "request", return_value=value):
            rows, more = kimibackend.messages("session_abc")
        self.assertEqual([row["role"] for row in rows], ["user", "assistant"])
        self.assertEqual(rows[1]["reasoning"], "think")
        self.assertEqual(rows[1]["tools"][0]["name"], "bash")

    def test_model_catalog(self) -> None:
        value = {"items": [{"provider": "managed:kimi-code", "model": "kimi-code/k3.1-pro", "display_name": "K3.1 Pro",
                            "max_context_size": 1000, "support_efforts": ["high"], "default_effort": "high"}]}
        with mock.patch.object(kimibackend.KIMI, "request", return_value=value):
            catalog = kimibackend.model_catalog()
        self.assertEqual(catalog["groups"][0]["id"], "kimi-code")
        self.assertEqual(catalog["groups"][0]["models"][0]["id"], "kimi-code/k3.1-pro")


class CacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cache = bridge.RpcCache()

    def test_fresh_value_and_expiry(self) -> None:
        calls = []
        def fetch():
            calls.append(1)
            return len(calls)
        self.assertEqual(self.cache.get("key", .01, fetch), 1)
        self.assertEqual(self.cache.get("key", .01, fetch), 1)
        time.sleep(.02)
        self.assertEqual(self.cache.get("key", .01, fetch), 2)

    def test_stale_on_failure(self) -> None:
        cache = self.cache
        cache.values["key"] = (time.monotonic() - 10, "old")
        self.assertEqual(cache.get("key", 1, lambda: (_ for _ in ()).throw(RuntimeError("offline"))), "old")

    def test_singleflight(self) -> None:
        calls = []
        barrier = threading.Barrier(5)
        def fetch():
            calls.append(1)
            time.sleep(.05)
            return "value"
        results = []
        def worker():
            barrier.wait()
            results.append(self.cache.get("key", 10, fetch))
        threads = [threading.Thread(target=worker) for _ in range(5)]
        for thread in threads: thread.start()
        for thread in threads: thread.join()
        self.assertEqual(results, ["value"] * 5)
        self.assertEqual(len(calls), 1)

    def test_atomic_disk_load(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cache.json"
            bridge._atomic_json(path, {"created": time.time(), "value": {"ok": True}})
            self.assertTrue(path.is_file())
            self.assertEqual(json.loads(path.read_text())["value"], {"ok": True})

    def test_history_cache_ignores_legacy_entries(self) -> None:
        cache = bridge.RpcCache()
        cache.values["history:session-123:60:latest"] = (time.monotonic(), {"ok": True, "messages": [{"role": "system", "text": "old"}]})
        fresh = ([{"role": "user", "text": "fresh", "seq": 1}], False)
        with mock.patch.object(bridge, "CACHE", cache), mock.patch.dict(bridge._PENDING, {}, clear=True), \
             mock.patch.object(dshapi, "messages", return_value=fresh):
            result = bridge._history_cached("session-123", 60)
        self.assertEqual(result["messages"][0]["text"], "fresh")
        self.assertIn("history:v2:session-123:60:latest", cache.values)


class BridgeIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        bridge.TOKEN = "0123456789abcdef"
        bridge.CACHE = bridge.RpcCache()
        bridge.LIMITER = bridge.RateLimiter()
        cls.server = bridge.BridgeServer(("127.0.0.1", 0), bridge.Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self) -> None:
        bridge.LIMITER = bridge.RateLimiter()
        bridge.CACHE.invalidate()
        bridge._PENDING.clear()
        bridge._BACKEND_REGISTRY.clear()

    def call(self, path: str, data: dict | None = None, token: str = "0123456789abcdef") -> tuple[int, dict]:
        req = request.Request(f"http://127.0.0.1:{self.port}{path}", headers={"X-Bridge-Token": token})
        if data is not None:
            req.data = json.dumps(data).encode()
            req.add_header("Content-Type", "application/json")
        try:
            with request.urlopen(req, timeout=5) as response:
                return response.status, json.loads(response.read())
        except error.HTTPError as exc:
            try:
                return exc.code, json.loads(exc.read())
            finally:
                exc.close()

    def test_ping_auth_and_platform(self) -> None:
        status, body = self.call("/api/ping")
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        self.assertEqual(self.call("/api/ping", token="bad")[0], 401)

    def test_sessions_history_and_invalidation(self) -> None:
        session = {"id": "session-123", "title": "Demo", "cwd": "C:/work", "running": False,
                   "updatedAt": 1, "model": "m", "permission": "p", "pinned": False, "archived": False}
        with mock.patch.object(dshapi, "sessions", return_value=[session]), \
             mock.patch.object(kimibackend, "sessions", return_value=[]), \
             mock.patch.object(dshapi, "messages", return_value=([{"role": "user", "seq": 1, "text": "hello"}], False)):
            self.assertEqual(self.call("/api/dsh/sessions?archived=all")[1]["sessions"][0]["id"], "session-123")
            self.assertEqual(self.call("/api/dsh/history?sid=session-123")[1]["messages"][0]["text"], "hello")

    def test_send_and_deduplicate(self) -> None:
        with mock.patch.object(dshapi, "state", return_value={"running": False}), \
             mock.patch.object(dshapi, "prompt", return_value=True) as prompt:
            payload = {"sid": "session-123", "text": "hello", "requestId": "request-1", "mode": "auto"}
            first = self.call("/api/dsh/send", payload)
            second = self.call("/api/dsh/send", payload)
        self.assertEqual(first[0], 200)
        self.assertEqual(first[1], second[1])
        prompt.assert_called_once()

    def test_pair_is_local_and_contains_payload(self) -> None:
        status, body = self.call("/pair?data=1")
        self.assertEqual(status, 200)
        self.assertTrue(body["qr"].startswith("data:image/svg+xml;base64,"))
        payload = json.loads(body["payload"])
        self.assertEqual(payload["type"], "dsh-remote-pair")

    def test_path_traversal_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            status, body = self.call(f"/api/files/raw?root={root}&path=../outside.txt")
        self.assertIn(status, (403, 404))

    def test_apk_range(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.apk"
            path.write_bytes(b"0123456789")
            req = request.Request(f"http://127.0.0.1:{self.port}/api/apk", headers={"X-Bridge-Token": bridge.TOKEN, "Range": "bytes=2-5"})
            with mock.patch.object(bridge, "APK", path), request.urlopen(req) as response:
                self.assertEqual(response.status, 206)
                self.assertEqual(response.read(), b"2345")
                self.assertEqual(response.headers["Content-Range"], "bytes 2-5/10")

    def test_pair_rejects_proxy_headers(self) -> None:
        req = request.Request(f"http://127.0.0.1:{self.port}/pair?data=1", headers={"CF-Connecting-IP": "203.0.113.10"})
        with self.assertRaises(error.HTTPError) as caught:
            request.urlopen(req, timeout=5)
        self.assertEqual(caught.exception.code, 403)
        self.assertNotIn(bridge.TOKEN, caught.exception.read().decode())

    def test_pair_rejects_empty_proxy_header(self) -> None:
        req = request.Request(f"http://127.0.0.1:{self.port}/pair?data=1", headers={"CF-Connecting-IP": ""})
        with self.assertRaises(error.HTTPError) as caught:
            request.urlopen(req, timeout=5)
        self.assertEqual(caught.exception.code, 403)

    def test_tunnel_client_keys_use_validated_cf_ip(self) -> None:
        handler = object.__new__(bridge.Handler)
        handler.client_address = ("127.0.0.1", 12345)
        handler.headers = {"Host": "demo.trycloudflare.com", "CF-Connecting-IP": "203.0.113.10"}
        with mock.patch.object(bridge, "TUNNEL_HOST", "demo.trycloudflare.com"):
            self.assertEqual(handler.client_key(), "tunnel:203.0.113.10")
            handler.headers["CF-Connecting-IP"] = "not-an-ip"
            self.assertEqual(handler.client_key(), "tunnel:invalid")
            handler.headers["Host"] = "127.0.0.1"
            self.assertEqual(handler.client_key(), "127.0.0.1")

    def test_pending_lifecycle(self) -> None:
        with mock.patch.object(dshapi, "state", return_value={"running": False}), \
             mock.patch.object(dshapi, "prompt", return_value=True):
            status, _ = self.call("/api/dsh/send", {"sid": "session-123", "text": "queued", "requestId": "q1", "mode": "queue"})
        self.assertEqual(status, 200)
        self.assertEqual(len(bridge._PENDING["session-123"]), 1)
        with mock.patch.object(dshapi, "state", return_value={"running": False}), \
             mock.patch.object(dshapi, "prompt", return_value=True):
            self.call("/api/dsh/send", {"sid": "session-123", "text": "queued-2", "requestId": "q2", "mode": "queue"})
        self.assertEqual(len(bridge._PENDING["session-123"]), 2)
        with mock.patch.object(dshstream, "follow", return_value=iter([{"type": "turn/end", "seq": 1}])):
            connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            connection.request("GET", "/api/dsh/stream?sid=session-123", headers={"X-Bridge-Token": bridge.TOKEN})
            response = connection.getresponse()
            for _ in range(3):
                response.fp.readline()
            connection.close()
        self.assertEqual(len(bridge._PENDING["session-123"]), 1)
        self.assertEqual(bridge._PENDING["session-123"][0]["requestId"], "q2")

    def test_rejected_prompt_does_not_create_pending(self) -> None:
        with mock.patch.object(dshapi, "state", return_value={"running": False}), \
             mock.patch.object(dshapi, "prompt", return_value=False):
            self.call("/api/dsh/send", {"sid": "session-123", "text": "rejected", "requestId": "r1", "mode": "queue"})
        self.assertNotIn("session-123", bridge._PENDING)

    def test_terminal_incremental_utf8_decoder(self) -> None:
        shell = bridge._Shell()
        process = type("Process", (), {})()
        process.stdout = io.BytesIO("中文终端输出".encode("utf-8"))
        shell._reader(process)
        self.assertIn("中文终端输出", shell.buf)
        self.assertNotIn("�", shell.buf)

    def test_explicit_backend_registry_overrides_prefix(self) -> None:
        bridge._register_backend("session_shared", "dsh")
        self.assertEqual(bridge._backend("session_shared"), "dsh")
        bridge._register_backend("session_shared", "kimi")
        self.assertEqual(bridge._backend("session_shared"), "kimi")

    def test_kimi_pin_is_explicitly_unsupported(self) -> None:
        status, body = self.call("/api/dsh/pin", {"sid": "session_abc", "on": True})
        self.assertEqual(status, 400)
        self.assertEqual(body["error"], "pin_not_supported")

    def test_metrics(self) -> None:
        self.call("/api/ping")
        status, body = self.call("/api/metrics")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(body["counters"]["requests_total"], 1)

    def test_sse(self) -> None:
        frames = [{"type": "delta", "text": "hello", "seq": 1}, {"type": "turn/end", "seq": 2}]
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        with mock.patch.object(dshstream, "follow", return_value=iter(frames)):
            connection.request("GET", "/api/dsh/stream?sid=session-123", headers={"X-Bridge-Token": bridge.TOKEN})
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            lines = []
            for _ in range(4):
                line = response.fp.readline().decode().strip()
                if line: lines.append(line)
            self.assertTrue(any('"delta"' in line for line in lines))
        connection.close()


if __name__ == "__main__":
    unittest.main()
