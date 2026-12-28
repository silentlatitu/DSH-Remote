# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bridge"))

import phonecontrol

PHONE_CLI = Path(__file__).resolve().parents[1] / "bridge" / "phone.py"


class PhoneControlTests(unittest.TestCase):
    def setUp(self) -> None:
        self.phone = phonecontrol.PhoneControl()

    def test_enqueue_poll_result_roundtrip(self) -> None:
        queued = self.phone.enqueue("tap", {"x": 120, "y": 800})
        self.assertEqual(queued, {"id": "c1", "status": "pending"})
        before = self.phone.status()
        self.assertEqual((before["pending"], before["dispatched"], before["done"]), (1, 0, 0))
        self.assertFalse(before["online"])
        self.assertIsNone(before["lastSeen"])
        self.assertIsNone(before["lastResult"])

        commands = self.phone.poll(device="Pixel 8")
        self.assertEqual(commands, [{"id": "c1", "action": "tap", "x": 120, "y": 800}])
        self.assertEqual(self.phone.poll(), [])  # 已下发的命令不会重复返回
        during = self.phone.status()
        self.assertEqual((during["pending"], during["dispatched"], during["done"]), (0, 1, 0))
        self.assertTrue(during["online"])
        self.assertEqual(during["device"], "Pixel 8")
        self.assertIsNotNone(during["lastSeen"])

        self.assertTrue(self.phone.result("c1", True, {"accepted": True}))
        answer = self.phone.wait_result("c1", 1)
        self.assertEqual(answer["id"], "c1")
        self.assertEqual(answer["action"], "tap")
        self.assertEqual(answer["status"], "done")
        self.assertTrue(answer["ok"])
        self.assertEqual(answer["result"], {"accepted": True})
        self.assertEqual(answer["error"], "")

        after = self.phone.status()
        self.assertEqual((after["pending"], after["dispatched"], after["done"]), (0, 0, 1))
        self.assertEqual(after["lastResult"], answer)

    def test_ids_increment_and_payload_is_copied(self) -> None:
        params = {"message": "hello", "action": "evil", "id": "forged"}
        self.assertEqual(self.phone.enqueue("toast", params)["id"], "c1")
        self.assertEqual(self.phone.enqueue("toast", {"message": "second"})["id"], "c2")
        params["message"] = "mutated"
        commands = self.phone.poll()
        self.assertEqual(commands, [
            {"id": "c1", "action": "toast", "message": "hello"},
            {"id": "c2", "action": "toast", "message": "second"},
        ])
        result = {"nested": [1, 2]}
        self.assertTrue(self.phone.result("c1", True, result))
        result["nested"].append(3)
        self.assertEqual(self.phone.wait_result("c1")["result"], {"nested": [1, 2]})
        with self.assertRaises(ValueError):
            self.phone.enqueue("", {})

    def test_result_records_failure_and_unknown_ids(self) -> None:
        self.phone.enqueue("key", {"key": "back"})
        self.phone.poll()
        self.assertTrue(self.phone.result("c1", False, None, "accessibility_not_enabled"))
        answer = self.phone.wait_result("c1")
        self.assertFalse(answer["ok"])
        self.assertEqual(answer["error"], "accessibility_not_enabled")
        self.assertIsNone(answer["result"])
        # 重复回传不会覆盖第一次结果，未知 id 也不会新建记录
        self.assertFalse(self.phone.result("c1", True, True))
        self.assertFalse(self.phone.result("missing", True))
        self.assertFalse(self.phone.wait_result("c1")["ok"])
        self.assertEqual(self.phone.wait_result("missing")["status"], "unknown")

    def test_wait_result_blocks_until_result_arrives(self) -> None:
        self.phone.enqueue("toast", {"message": "hi"})
        self.assertEqual(self.phone.wait_result("c1", 0.02)["status"], "pending")
        self.phone.poll()

        def reply() -> None:
            time.sleep(0.12)
            self.phone.result("c1", True, "shown")

        worker = threading.Thread(target=reply)
        worker.start()
        try:
            started = time.monotonic()
            answer = self.phone.wait_result("c1", 2)
            elapsed = time.monotonic() - started
        finally:
            worker.join()
        self.assertEqual(answer["status"], "done")
        self.assertTrue(answer["ok"])
        self.assertEqual(answer["result"], "shown")
        self.assertGreaterEqual(elapsed, 0.05)
        self.assertLess(elapsed, 1.8)

    def test_queue_is_bounded_and_prunes_old_results(self) -> None:
        phone = phonecontrol.PhoneControl(max_commands=3)
        for index in range(3):
            phone.enqueue("toast", {"message": f"m{index}"})
        with self.assertRaises(ValueError):
            phone.enqueue("toast", {"message": "overflow"})
        self.assertEqual(len(phone.poll()), 3)
        for command_id in ("c1", "c2", "c3"):
            self.assertTrue(phone.result(command_id, True, True))

        phone.enqueue("toast", {"message": "new"})  # 队列已满时挤掉最老的结果
        status = phone.status()
        self.assertEqual((status["pending"], status["dispatched"], status["done"]), (1, 0, 2))
        self.assertEqual(phone.wait_result("c1")["status"], "unknown")
        self.assertEqual(phone.wait_result("c3")["status"], "done")
        self.assertEqual(phone.wait_result("c4")["status"], "pending")
        self.assertEqual(phone.poll(), [{"id": "c4", "action": "toast", "message": "new"}])
        self.assertLessEqual(len(phone._commands), 3)

    def test_default_buffer_is_bounded(self) -> None:
        phone = phonecontrol.PhoneControl()
        self.assertEqual(phonecontrol.MAX_COMMANDS, 200)
        for index in range(200):
            phone.enqueue("toast", {"message": str(index)})
        with self.assertRaises(ValueError):
            phone.enqueue("toast", {"message": "overflow"})
        self.assertEqual(len(phone.poll()), 200)
        self.assertEqual(phone.poll(), [])


class PhoneCliTests(unittest.TestCase):
    """bridge/phone.py 与“要接进 bridge.py 的片段”之间的 HTTP 契约测试。"""

    def _serve(self) -> tuple[ThreadingHTTPServer, phonecontrol.PhoneControl, str]:
        phone = phonecontrol.PhoneControl()
        token = "0123456789abcdef0123456789abcdef"

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:
                return

            def _send(self, value: dict, status: int = 200) -> None:
                body = json.dumps(value).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _allowed(self) -> bool:
                if self.headers.get("X-Bridge-Token") != token:
                    self._send({"ok": False, "error": "unauthorized"}, 401)
                    return False
                return True

            def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
                if not self._allowed():
                    return
                parsed = urlparse(self.path)
                query = parse_qs(parsed.query)
                if parsed.path == "/api/phone/commands":
                    self._send({"ok": True, "commands": phone.poll(device=query.get("device", [""])[0])})
                elif parsed.path == "/api/phone/status":
                    self._send({"ok": True, **phone.status()})
                elif parsed.path == "/api/phone/result":
                    self._send({"ok": True, "result": phone.wait_result(query.get("id", [""])[0], query.get("wait", ["0"])[0])})
                else:
                    self._send({"ok": False, "error": "not_found"}, 404)

            def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
                if not self._allowed():
                    return
                length = int(self.headers.get("Content-Length", "0"))
                data = json.loads(self.rfile.read(length) or b"{}")
                path = urlparse(self.path).path
                if path == "/api/phone/command":
                    try:
                        self._send({"ok": True, **phone.enqueue(str(data.get("action", "")), data)})
                    except ValueError as exc:
                        self._send({"ok": False, "error": str(exc)}, 400)
                elif path == "/api/phone/result":
                    phone.result(str(data.get("id", "")), bool(data.get("ok")), data.get("result"), str(data.get("error", "")))
                    self._send({"ok": True})
                else:
                    self._send({"ok": False, "error": "not_found"}, 404)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server, phone, token

    def _run_cli(self, server: ThreadingHTTPServer, token_dir: str, *args: str) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env["DSH_DATA_DIR"] = token_dir
        env["DSH_BRIDGE_URL"] = f"http://127.0.0.1:{server.server_address[1]}"
        env.pop("DSH_BRIDGE_TOKEN", None)
        env.pop("DSH_2FA_TOTP_SECRET", None)
        return subprocess.run([sys.executable, str(PHONE_CLI), *args], capture_output=True, text=True,
                              encoding="utf-8", env=env, timeout=30)

    @staticmethod
    def _phone_answers(phone: phonecontrol.PhoneControl, ok: bool = True, error: str = "") -> threading.Thread:
        def worker() -> None:
            deadline = time.time() + 8
            while time.time() < deadline:
                commands = phone.poll(device="Test Phone")
                if commands:
                    for command in commands:
                        if ok:
                            phone.result(command["id"], True, {"echo": command["action"]})
                        else:
                            phone.result(command["id"], False, None, error)
                    return
                time.sleep(0.02)

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        return thread

    def test_cli_status_and_command_roundtrip(self) -> None:
        server, phone, token = self._serve()
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "bridge-token.txt").write_text(token + "\n", encoding="utf-8")
            status = self._run_cli(server, directory, "status")
            self.assertEqual(status.returncode, 0, status.stderr)
            payload = json.loads(status.stdout)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["pending"], 0)
            self.assertFalse(payload["online"])

            thread = self._phone_answers(phone)
            tap = self._run_cli(server, directory, "tap", "540", "1200")
            thread.join(8)
            self.assertEqual(tap.returncode, 0, tap.stdout + tap.stderr)
            payload = json.loads(tap.stdout)
            self.assertEqual(payload, {"ok": True, "id": "c1", "action": "tap", "result": {"echo": "tap"}})
            self.assertEqual(phone.status()["device"], "Test Phone")
            self.assertTrue(phone.status()["online"])

            thread = self._phone_answers(phone)
            raw = self._run_cli(server, directory, "raw", "clipboard_set", '{"text":"hello"}')
            thread.join(8)
            self.assertEqual(raw.returncode, 0, raw.stdout + raw.stderr)
            self.assertEqual(json.loads(raw.stdout)["result"], {"echo": "clipboard_set"})

    def test_cli_reports_phone_error_and_timeout(self) -> None:
        server, phone, token = self._serve()
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "bridge-token.txt").write_text(token + "\n", encoding="utf-8")
            thread = self._phone_answers(phone, ok=False, error="accessibility_not_enabled")
            failed = self._run_cli(server, directory, "key", "back")
            thread.join(8)
            self.assertEqual(failed.returncode, 1, failed.stderr)
            self.assertEqual(json.loads(failed.stdout),
                             {"ok": False, "id": "c1", "action": "key", "error": "accessibility_not_enabled"})

            # 没有手机来取命令：--wait 0 立即返回 pending，CLI 以非零码报超时。
            pending = self._run_cli(server, directory, "--wait", "0", "tap", "1", "2")
            self.assertEqual(pending.returncode, 1, pending.stderr)
            payload = json.loads(pending.stdout)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"], "timed_out_waiting_for_phone")
            self.assertEqual(payload["status"], "pending")

    def test_cli_reports_missing_token_as_json(self) -> None:
        server, _phone, _token = self._serve()
        with tempfile.TemporaryDirectory() as directory:
            result = self._run_cli(server, directory, "status")
            self.assertEqual(result.returncode, 1, result.stderr)
            payload = json.loads(result.stdout)
            self.assertFalse(payload["ok"])
            self.assertTrue(payload["error"].startswith("bridge_token_missing"))


if __name__ == "__main__":
    unittest.main()
