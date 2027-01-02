# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
from urllib import request, error
from urllib.parse import quote
import wave

_TEST_RUNTIME = tempfile.TemporaryDirectory(prefix="dsh-remote-tests-")
TEST_RUNTIME = Path(_TEST_RUNTIME.name).resolve()
os.environ["DSH_DATA_DIR"] = str(TEST_RUNTIME / "data")
os.environ["DSH_CACHE_DIR"] = str(TEST_RUNTIME / "cache")
os.environ["DSH_LOG_FILE"] = str(TEST_RUNTIME / "logs" / "bridge.log")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bridge"))
import content
import mdns
import system
import bridge
import dshapi
import dshstream
import kimibackend
import notifications
import otpdelivery
import qrcodegen
import security
import terminal
import transfers
import tray
import udpdiscovery


class SystemTests(unittest.TestCase):
    def test_mdns_and_diagnostics_zip(self) -> None:
        query = struct.pack(">HHHHHH", 1234, 0, 1, 0, 0, 0) + mdns._name(mdns.SERVICE) + struct.pack(">HH", 12, 1)
        packet = mdns.response(query, "test.local", 8770, "127.0.0.1", "1.0")
        self.assertIn(mdns._name(mdns.SERVICE), packet)
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "bridge.log"
            log.write_text("ok", encoding="utf-8")
            data = system.diagnostics_zip({"ok": True}, [log], Path(directory) / "audit.jsonl")
            import zipfile
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                self.assertEqual(archive.read("logs/bridge.log"), b"ok")

    @unittest.skipUnless(os.name == "nt", "Windows tray")
    def test_tray_start_stop(self) -> None:
        icon = tray.TrayIcon("http://127.0.0.1:8770/pair")
        icon.start()
        self.assertTrue(icon.running)
        icon.stop()
        self.assertFalse(icon.running)


class ContentTests(unittest.TestCase):
    def test_templates_diff_and_stt_chunks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = content.TemplateStore(Path(directory) / "templates.json")
            item = store.add("测试", "hello")
            store.delete(item["id"])
        self.assertIn("-old", content.unified_diff("old\n", "new\n"))
        sessions = content.SttSessions(lambda audio: "recognized" if audio else "")
        first = sessions.accept("voice", b"chunk", False)
        second = sessions.accept("voice", b"chunk", True)
        self.assertEqual(first["done"], False)
        self.assertEqual(first["delta"], "")
        self.assertEqual(second["text"], "recognized")

    def test_stt_sessions_accumulate_and_recognize_once(self) -> None:
        calls = []
        def recognizer(audio: bytes) -> str:
            calls.append(audio)
            return "OK"
        sessions = content.SttSessions(recognizer)
        sessions.accept("s", b"\x01\x02\x03\x04", False)
        sessions.accept("s", b"\x05\x06\x07\x08", False)
        result = sessions.accept("s", b"", True)
        self.assertEqual(result["text"], "OK")
        self.assertEqual(result["delta"], "OK")
        self.assertEqual(len(calls), 1)
        with wave.open(io.BytesIO(calls[0]), "rb") as handle:
            self.assertEqual(handle.getframerate(), 16000)
            self.assertEqual(handle.getnframes() * handle.getsampwidth(), 8)

    @unittest.skipUnless(os.name == "nt", "Windows media APIs")
    def test_pdf_and_tts_media(self) -> None:
        self.assertTrue(content.export_pdf("# DSH Remote").startswith(b"%PDF"))
        self.assertTrue(content.tts_wav("DSH Remote").startswith(b"RIFF"))


class NotificationTests(unittest.TestCase):
    def test_long_poll_receives_event(self) -> None:
        events = notifications.Notifications()
        timer = threading.Timer(.05, lambda: events.add("task_done", "完成", {"id": 1}))
        timer.start()
        result = events.read(0, 1)
        timer.join()
        self.assertEqual(result["items"][0]["title"], "完成")
        self.assertEqual(result["pos"], 1)


class SecurityTests(unittest.TestCase):
    def test_device_roles_revoke_and_totp(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = security.SecurityStore(Path(directory), "admin-token")
            self.assertEqual(store.authenticate("admin-token"), "admin")
            device = store.create("Readonly phone", True)
            self.assertEqual(store.authenticate(device["token"]), "readonly")
            self.assertEqual(store.authenticate(store.create("Admin phone", False, admin=True)["token"]), "admin")
            self.assertNotIn("sha256", store.devices()[0])
            secret = store.set_totp(True, "JBSWY3DPEHPK3PXP")
            self.assertEqual(store.totp_secret(), secret)
            store.set_totp(False)
            self.assertFalse(store.totp_secret())
            store.revoke(device["id"])
            self.assertFalse(store.authenticate(device["token"]))

    def test_pairing_token_is_single_use_and_expires(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = security.SecurityStore(Path(directory), "admin-token")
            pairing = store.create_pairing(60)
            self.assertTrue(store.consume_pairing(pairing["token"]))
            self.assertFalse(store.consume_pairing(pairing["token"]))
            self.assertFalse(store.consume_pairing("not-a-token"))
            expired = store.create_pairing(-1)
            self.assertFalse(store.consume_pairing(expired["token"]))


class TerminalTests(unittest.TestCase):
    def test_multiple_sessions_resize_ansi_and_history(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manager = terminal.TerminalManager(Path(directory))
            try:
                manager.start("cmd" if os.name == "nt" else "bash", "one")
                manager.start("cmd" if os.name == "nt" else "bash", "two")
                if os.name == "nt":
                    # Emit SGR from a program: ConPTY consumes typed ESC input as a
                    # control sequence but passes program output through unchanged.
                    manager.get("one").write(f'"{sys.executable}" -c "print(\'DSH\' + \'_TERMINAL_OK\' + chr(27) + \'[31mRED\')"\r\n')
                else:
                    manager.get("one").write("printf 'DSH_TERMINAL_OK\\033[31m\\n'\n")
                manager.get("one").resize(100, 40)
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    result = manager.get("one").read(0)
                    if "DSH_TERMINAL_OK" in result["data"]:
                        break
                    time.sleep(.02)
                self.assertIn("DSH_TERMINAL_OK", result["data"])
                self.assertIn("\x1b[31m", result["data"])
                self.assertEqual((result["cols"], result["rows"]), (100, 40))
                self.assertEqual(len(manager.list()), 2)
                self.assertEqual(len(manager.history("one")), 1)
            finally:
                manager.close_all()

    @unittest.skipUnless(os.name == "nt", "Windows backend selection")
    def test_conpty_is_default_and_pipe_can_be_forced(self) -> None:
        if not terminal.conpty_available():
            self.skipTest("ConPTY is not available on this host")
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(os.environ):
            os.environ.pop("DSH_TERMINAL_BACKEND", None)
            manager = terminal.TerminalManager(Path(directory))
            try:
                manager.start("cmd", "modern")
                self.assertEqual(manager.get("modern").backend.name, "conpty")
                self.assertEqual(manager.get("modern").public()["backend"], "conpty")
                with mock.patch.dict(os.environ, {"DSH_TERMINAL_BACKEND": "pipe"}):
                    manager.start("cmd", "legacy")
                    self.assertEqual(manager.get("legacy").backend.name, "pipe")
            finally:
                manager.close_all()

    @unittest.skipUnless(os.name == "nt", "Windows backend fallback")
    def test_conpty_failure_falls_back_to_pipe_unless_forced(self) -> None:
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(os.environ):
            os.environ.pop("DSH_TERMINAL_BACKEND", None)
            manager = terminal.TerminalManager(Path(directory))
            try:
                with mock.patch.object(terminal, "ConPTY", side_effect=RuntimeError("conpty_unavailable_test")):
                    manager.start("cmd", "fallback")
                    session = manager.get("fallback")
                    self.assertEqual(session.backend.name, "pipe")
                    self.assertEqual(session.fallback_reason, "conpty_unavailable_test")
                    self.assertEqual(session.public()["fallbackReason"], "conpty_unavailable_test")
                with mock.patch.dict(os.environ, {"DSH_TERMINAL_BACKEND": "conpty"}):
                    with mock.patch.object(terminal, "ConPTY", side_effect=RuntimeError("conpty_unavailable_test")):
                        with self.assertRaises(RuntimeError):
                            manager.start("cmd", "forced")
            finally:
                manager.close_all()

    @staticmethod
    def _wait_terminal(session, needle: str, timeout: float = 30.0) -> str:
        deadline = time.monotonic() + timeout
        data = ""
        while time.monotonic() < deadline:
            data = session.read(0)["data"]
            if needle in data:
                return data
            time.sleep(.05)
        raise AssertionError(f"timed out waiting for {needle!r}; tail={data[-500:]!r}")

    @unittest.skipUnless(os.name == "nt", "Windows ConPTY")
    def test_conpty_python_is_interactive_in_cmd_and_powershell(self) -> None:
        if not terminal.conpty_available():
            self.skipTest("ConPTY is not available on this host")
        # Build the marker at runtime so the echoed command line cannot match.
        program = sys.executable
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(os.environ):
            os.environ.pop("DSH_TERMINAL_BACKEND", None)
            manager = terminal.TerminalManager(Path(directory))
            try:
                manager.start("cmd", "conpty-cmd")
                session = manager.get("conpty-cmd")
                self.assertEqual(session.backend.name, "conpty")
                session.resize(100, 40)
                session.write(f'"{program}" -c "import sys; print(\'ISA\' + \'TTY=\' + str(sys.stdout.isatty()))"\r\n')
                self._wait_terminal(session, "ISATTY=True")
                session.write(f'"{program}" -c "import shutil; s=shutil.get_terminal_size(); print(\'SIZE\' + \'=\' + str(s.columns) + \'x\' + str(s.lines))"\r\n')
                self._wait_terminal(session, "SIZE=100x40")
                session.write(f'"{program}"\r\n')
                self._wait_terminal(session, ">>>")
                session.write("print('PYS' + 'UM=' + str(1+1))\r\n")
                self._wait_terminal(session, "PYSUM=2")
                session.write("exit()\r\n")

                manager.start("powershell", "conpty-powershell")
                other = manager.get("conpty-powershell")
                self.assertEqual(other.backend.name, "conpty")
                other.write(f"& '{program}' -c \"import sys; print('PSISA' + 'TTY=' + str(sys.stdout.isatty()))\"\r\n")
                self._wait_terminal(other, "PSISATTY=True")
                other.write(f"& '{program}'\r\n")
                self._wait_terminal(other, ">>>")
                other.write("print('PS' + 'UM=' + str(40+2))\r\n")
                self._wait_terminal(other, "PSUM=42")
                other.write("exit()\r\n")
            finally:
                manager.close_all()
        self.assertFalse(session.reader.is_alive())

    def test_available_shells_and_dynamic_conpty_capability(self) -> None:
        if os.name == "nt":
            shells = terminal.available_shells()
            self.assertIn("cmd", shells)
            self.assertIn("powershell", shells)
        with mock.patch.object(terminal, "conpty_available", return_value=False):
            snapshot = system.diagnostics("test", 1, [], lambda: None)
            self.assertIs(snapshot["capabilities"]["conpty"], False)
        with mock.patch.object(terminal, "conpty_available", return_value=True):
            snapshot = system.diagnostics("test", 1, [], lambda: None)
            self.assertIs(snapshot["capabilities"]["conpty"], True)
        self.assertIsInstance(snapshot["capabilities"]["terminalShells"], list)

    def test_android_terminal_shell_picker(self) -> None:
        source = (Path(__file__).resolve().parents[1] / "android" / "java" / "com" / "dsh" / "remote" / "MainActivity.java").read_text(encoding="utf-8")
        self.assertIn("/api/terminal/shells", source)
        self.assertIn('"选择 shell"', source)
        self.assertIn("shell：", source)
        self.assertIn("▾", source)
        self.assertIn('prefs.getString("terminalShell", "cmd")', source)
        self.assertIn('putString("terminalShell", terminalShell)', source)
        self.assertIn('json("shell", terminalShell)', source)
        self.assertIn("/api/shell/open", source)
        self.assertIn("/api/shell/write", source)
        self.assertIn("/api/shell/read?since=", source)
        self.assertIn("/api/shell/close", source)


class TransferTests(unittest.TestCase):
    def wait_done(self, queue, task_id):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            task = queue.get(task_id)
            if task["status"] == "done":
                return task
            if task["status"] == "error":
                self.fail(task["error"])
            time.sleep(.01)
        self.fail("Transfer timed out")

    def test_upload_download_and_persistent_queue(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            queue = transfers.TransferQueue(root / "queue")
            uploaded = queue.add_upload("手机.txt", "DSH_UPLOAD_OK".encode())
            uploaded = self.wait_done(queue, uploaded["id"])
            self.assertEqual(Path(uploaded["path"]).read_text(), "DSH_UPLOAD_OK")
            source = root / "电脑.txt"
            source.write_text("DSH_DOWNLOAD_OK", encoding="utf-8")
            downloaded = queue.add_download(str(source))
            downloaded = self.wait_done(queue, downloaded["id"])
            self.assertEqual(queue.file(downloaded["id"]).read_text(), "DSH_DOWNLOAD_OK")
            restored = transfers.TransferQueue(root / "queue")
            self.assertEqual(len(restored.list()), 2)
            self.assertTrue(all(task["status"] == "done" for task in restored.list()))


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
    def test_agent_presets_get_chinese_names_and_unknown_fallback(self) -> None:
        raw = [{"id": "standard", "order": 1, "isDefault": True}, {"id": "chat", "order": 2, "isDefault": False},
               {"id": "ptc", "order": 3, "isDefault": False}, {"id": "minimal", "order": 4, "isDefault": False},
               {"id": "cordis", "order": 5, "isDefault": False}, {"id": "custom-x", "order": 6, "isDefault": False}]
        with mock.patch.object(dshapi, "rpc", return_value={"presets": raw}) as rpc:
            rows = dshapi.agent_presets()
        self.assertEqual(rpc.call_args.args, ("agentPresets/list", {}))
        by_id = {row["id"]: row for row in rows}
        self.assertEqual(by_id["standard"]["name"], "标准模式")
        self.assertEqual(by_id["standard"]["description"],
                         "处理代码、文件和资料，适合大多数任务。Agent 会按需使用检索、编辑和终端等工具。")
        self.assertEqual(by_id["chat"]["name"], "聊天模式")
        self.assertIn("按需联网搜索", by_id["chat"]["description"])
        self.assertEqual(by_id["ptc"]["name"], "PTC 模式")
        self.assertEqual(by_id["minimal"]["name"], "极简模式")
        self.assertEqual(by_id["cordis"]["name"], "创造模式")
        self.assertIn("编写插件", by_id["cordis"]["description"])
        self.assertEqual(by_id["custom-x"]["name"], "custom-x")
        self.assertTrue(by_id["standard"]["isDefault"])
        self.assertEqual(by_id["standard"]["order"], 1)
        # Legacy RPC shape returns the list directly; it gets names as well.
        with mock.patch.object(dshapi, "rpc", return_value=[{"id": "standard"}]):
            legacy = dshapi.agent_presets()
        self.assertEqual(legacy[0]["name"], "标准模式")
        self.assertIn("description", legacy[0])

    def test_sessions_normalization(self) -> None:
        value = {"sessions": [{"sessionId": "session-123", "name": "Demo", "workingDirectory": "C:/work", "isPinned": True}]}
        with mock.patch.object(dshapi, "rpc", return_value=value), \
             mock.patch.object(dshapi, "_workspace_session_sets", return_value=None):
            rows = dshapi.sessions()
        self.assertEqual(rows[0]["id"], "session-123")
        self.assertEqual(rows[0]["title"], "Demo")
        self.assertTrue(rows[0]["pinned"])

    def test_sessions_prefer_dsh_next_workspace_pin_and_archive_state(self) -> None:
        value = {"items": [{"sessionId": "session-a"}, {"sessionId": "session-b"}]}
        with mock.patch.object(dshapi, "rpc", return_value=value), \
             mock.patch.object(dshapi, "_workspace_session_sets", return_value=({"session-b"}, {"session-a"})):
            rows = dshapi.sessions()
        self.assertEqual([row["id"] for row in rows], ["session-a", "session-b"])
        self.assertTrue(rows[0]["pinned"])
        self.assertFalse(rows[0]["archived"])
        self.assertFalse(rows[1]["pinned"])
        self.assertTrue(rows[1]["archived"])

    def test_pin_and_archive_fall_back_to_dsh_next_workspace_rpcs(self) -> None:
        missing = dshapi.DshError("DSH RPC HTTP 404", "not_found")
        cases = [("pin", True, "workspace/pinSession"), ("pin", False, "workspace/unpinSession"),
                 ("archive", True, "workspace/archiveSession"), ("archive", False, "workspace/unarchiveSession")]
        for name, on, method in cases:
            with self.subTest(method=method):
                with mock.patch.object(dshapi, "_compat", side_effect=missing), \
                     mock.patch.object(dshapi, "rpc", return_value={}) as rpc:
                    getattr(dshapi, name)("session-123", on)
                rpc.assert_called_once_with(method, {"request": {"sessionId": "session-123"}})

    def test_pin_and_archive_use_legacy_rpc_when_available(self) -> None:
        with mock.patch.object(dshapi, "rpc", return_value={"ok": True}) as rpc:
            dshapi.pin("session-123", True)
            dshapi.archive("session-123", False)
        self.assertEqual(rpc.call_count, 2)
        self.assertEqual(rpc.call_args_list[0], mock.call("session/pin", {"request": {"sessionId": "session-123", "pinned": True}}))
        self.assertEqual(rpc.call_args_list[1], mock.call("session/archive", {"request": {"sessionId": "session-123", "archived": False}}))

    def test_missing_pin_and_archive_are_structured_errors(self) -> None:
        missing = dshapi.DshError("DSH RPC HTTP 404", "not_found")
        for name in ("pin", "archive"):
            with self.subTest(name=name):
                with mock.patch.object(dshapi, "_compat", side_effect=missing), \
                     mock.patch.object(dshapi, "rpc", side_effect=missing):
                    with self.assertRaises(dshapi.DshError) as caught:
                        getattr(dshapi, name)("session-123", True)
                self.assertEqual(caught.exception.code, f"{name}_not_supported")
                self.assertIn("not supported", str(caught.exception))

    def test_pin_and_archive_do_not_hide_other_rpc_errors(self) -> None:
        error = dshapi.DshError("cannot archive a running session", "rpc_error")
        with mock.patch.object(dshapi, "_compat", side_effect=error), \
             mock.patch.object(dshapi, "rpc") as rpc:
            with self.assertRaises(dshapi.DshError) as caught:
                dshapi.archive("session-123", True)
        rpc.assert_not_called()
        self.assertIs(caught.exception, error)

    def test_select_permission_prefers_permission_presets_set_rpc(self) -> None:
        with mock.patch.object(dshapi, "rpc", return_value={"currentValue": "workspace-write"}) as rpc:
            value = dshapi.select_permission("session-123", "workspace-write")
        self.assertEqual(value, {"currentValue": "workspace-write"})
        rpc.assert_called_once_with("permissionPresets/set", {
            "request": {"sessionId": "session-123", "preset": "workspace-write"},
        })

    def test_select_permission_falls_back_to_agent_scoped_command(self) -> None:
        missing = dshapi.DshError("DSH RPC HTTP 404", "not_found")
        result = {"commandId": "cmd-1", "result": {"kind": "success", "text": "preset workspace-write"}}
        with mock.patch.object(dshapi, "rpc", side_effect=[missing, result]) as rpc:
            self.assertEqual(dshapi.select_permission("session-123", "workspace-write"), result)
        self.assertEqual(rpc.call_args_list, [
            mock.call("permissionPresets/set", {"request": {"sessionId": "session-123", "preset": "workspace-write"}}),
            mock.call("commands/execute", {
                "agentId": "session-123", "line": "/permission workspace-write", "submittedAttachments": [],
            }),
        ])

    def test_select_permission_falls_back_to_legacy_command_shape(self) -> None:
        missing = dshapi.DshError("DSH RPC HTTP 404", "not_found")
        shape = dshapi.DshError('typert gateway: commands/execute: args fields do not match the descriptor: '
                                'missing "command"; unexpected "agentId", "line", "submittedAttachments"', "rpc_error")
        result = {"commandId": "cmd-2", "result": {"kind": "success", "text": "preset workspace-write"}}
        with mock.patch.object(dshapi, "rpc", side_effect=[missing, shape, result]) as rpc:
            self.assertEqual(dshapi.select_permission("session-123", "workspace-write"), result)
        self.assertEqual(rpc.call_args, mock.call("commands/execute", {
            "sessionId": "session-123", "sid": "session-123", "command": "/permission workspace-write",
        }))

    def test_select_permission_does_not_swallow_real_errors(self) -> None:
        error = dshapi.DshError('permission: no live session "session-123"', "rpc_error")
        with mock.patch.object(dshapi, "rpc", side_effect=error) as rpc:
            with self.assertRaises(dshapi.DshError) as caught:
                dshapi.select_permission("session-123", "workspace-write")
        self.assertIs(caught.exception, error)
        rpc.assert_called_once()

    def test_select_preset_uses_agent_scoped_rpc(self) -> None:
        with mock.patch.object(dshapi, "rpc", return_value="chat") as rpc:
            value = dshapi.select_preset("session-123", "chat")
        self.assertEqual(value, "chat")
        rpc.assert_called_once_with("agentPresets/select", {
            "agentId": "session-123", "agentPreset": "chat",
        })

    def test_select_preset_falls_back_through_legacy_shapes(self) -> None:
        mismatch = dshapi.DshError(
            'typert gateway: agentPresets/select: args fields do not match the descriptor: '
            'missing "agentId"; unexpected "agent", "agentPreset"', "rpc_error")
        with mock.patch.object(dshapi, "rpc", side_effect=[mismatch, mismatch, "standard"]) as rpc:
            value = dshapi.select_preset("session-123", "standard")
        self.assertEqual(value, "standard")
        self.assertEqual(rpc.call_args_list, [
            mock.call("agentPresets/select", {"agentId": "session-123", "agentPreset": "standard"}),
            mock.call("agentPresets/select", {"agent": "session-123", "agentPreset": "standard"}),
            mock.call("agentPresets/select", {
                "sessionId": "session-123", "sid": "session-123",
                "preset": "standard", "agentPreset": "standard",
            }),
        ])

    def test_select_preset_surfaces_locked_refusal(self) -> None:
        error = dshapi.DshError("agent-preset/locked: the session already ran under standard", "rpc_error")
        with mock.patch.object(dshapi, "rpc", side_effect=error) as rpc:
            with self.assertRaises(dshapi.DshError) as caught:
                dshapi.select_preset("session-123", "chat")
        self.assertIs(caught.exception, error)
        rpc.assert_called_once()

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

    @staticmethod
    def _questionnaire_events(answer: dict | None = None, *, pending: bool = False) -> list[dict]:
        questions = [
            {"id": "deepseek", "header": "DeepSeek 与显卡", "question": "仍要下载吗？",
             "options": [{"label": "仍下载（推荐）", "description": "照原话拉下来"},
                         {"label": "只下 Qwen 4", "description": "跳过 DeepSeek"}]},
            {"id": "location", "header": "模型存放位置", "question": "放哪里？", "multiSelect": True,
             "options": [{"label": "全部放 F:"}, {"label": "放 NVMe"}]},
        ]
        arguments = json.dumps({"questions": questions}, ensure_ascii=False)
        events = [
            {"type": "event", "event": {"type": "assistant/message", "seq": 10, "time": 1000, "data": {"message": {
                "role": "assistant", "id": "a1",
                "content": [{"type": "reasoning", "text": "need to ask"},
                            {"type": "tool-call", "id": "call_q", "name": "ask_user_question", "arguments": arguments}],
            }}}},
            {"type": "event", "event": {"type": "tool/call", "seq": 11, "time": 1001, "data": {
                "callId": "call_q", "name": "ask_user_question", "arguments": arguments}}},
        ]
        if pending:
            content = json.dumps({"pending": True, "callId": "call_q"})
        elif answer is not None:
            content = json.dumps(answer, ensure_ascii=False)
        else:
            return events
        events.append({"type": "event", "event": {"type": "tool/result", "seq": 12, "time": 1002, "data": {"message": {
            "role": "tool", "toolCallId": "call_q", "source": {"kind": "tool", "callId": "call_q"},
            "content": [{"type": "text", "text": content}], "isError": False,
        }}}})
        return events

    def test_messages_render_questionnaire_questions_options_and_answers(self) -> None:
        events = self._questionnaire_events({"answers": [
            {"id": "deepseek", "selected": ["只下 Qwen 4"]},
            {"id": "location", "selected": ["全部放 F:"], "custom": "也放 D 盘？"},
        ]})
        with mock.patch.object(dshapi, "rpc", return_value={"records": events}):
            rows, _ = dshapi.messages("session-123")
        self.assertEqual(len(rows), 1)
        message = rows[0]
        self.assertEqual(message["role"], "assistant")
        self.assertEqual([tool["name"] for tool in message["tools"]], ["ask_user_question"])
        self.assertIn("📋 问卷", message["text"])
        self.assertIn("DeepSeek 与显卡", message["text"])
        self.assertIn("仍要下载吗？", message["text"])
        self.assertIn("○ 仍下载（推荐） — 照原话拉下来", message["text"])
        self.assertIn("（可多选）", message["text"])
        self.assertIn("✅ 问卷已提交", message["text"])
        self.assertIn("· DeepSeek 与显卡：只下 Qwen 4", message["text"])
        self.assertIn("· 模型存放位置：全部放 F:；也放 D 盘？", message["text"])

    def test_messages_render_questionnaire_late_reply_as_user_message(self) -> None:
        events = self._questionnaire_events()
        payload = {
            "kind": "answer_to_pending_question", "tool": "ask_user_question", "callId": "call_q",
            "questions": json.loads(events[1]["event"]["data"]["arguments"])["questions"],
            "answers": [{"id": "deepseek", "selected": ["只下 Qwen 4"]},
                        {"id": "location", "selected": [], "custom": "放 NVMe"}],
        }
        events.append({"type": "event", "event": {"type": "user/message", "seq": 20, "time": 2000, "data": {
            "id": "u-reply", "role": "user", "source": {"kind": "user-question-reply", "callId": "call_q", "outcome": "answered"},
            "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
        }}})
        with mock.patch.object(dshapi, "rpc", return_value={"records": events}):
            rows, _ = dshapi.messages("session-123")
        self.assertEqual([row["role"] for row in rows], ["assistant", "user"])
        self.assertIn("📋 问卷", rows[0]["text"])
        self.assertIn("✅ 问卷已提交", rows[1]["text"])
        self.assertIn("· DeepSeek 与显卡：只下 Qwen 4", rows[1]["text"])
        self.assertIn("· 模型存放位置：放 NVMe", rows[1]["text"])
        self.assertNotIn("answer_to_pending_question", rows[1]["text"])

    def test_messages_questionnaire_pending_result_is_not_reported_as_answered(self) -> None:
        events = self._questionnaire_events(pending=True)
        with mock.patch.object(dshapi, "rpc", return_value={"records": events}):
            rows, _ = dshapi.messages("session-123")
        self.assertEqual(len(rows), 1)
        self.assertIn("📋 问卷", rows[0]["text"])
        self.assertNotIn("✅ 问卷已提交", rows[0]["text"])

    def test_answer_question_uses_the_user_questions_remote(self) -> None:
        answers = [{"id": "q1", "selected": ["A"]}]
        with mock.patch.object(dshapi, "rpc", return_value=True) as rpc:
            self.assertTrue(dshapi.answer_question("session-123", "call-1", answers))
        rpc.assert_called_once_with("userQuestions/answer", {
            "agentId": "session-123", "callId": "call-1", "answer": {"answers": answers},
        })
        with self.assertRaises(ValueError):
            dshapi.answer_question("session-123", "call-1", "not-a-list")

    def test_rpc_envelope_and_error(self) -> None:
        with mock.patch.object(dshapi, "_credential", return_value="secret"), \
             mock.patch.object(dshapi, "discover_authority", return_value=("127.0.0.1", 1234)), \
             mock.patch.object(dshapi, "_post", return_value={"ok": True, "value": {"answer": 42}}) as post:
            self.assertEqual(dshapi.rpc("session/list"), {"answer": 42})
        self.assertEqual(post.call_args.args[1], "session/list")

    def test_attachment_validation(self) -> None:
        with self.assertRaises(dshapi.DshError):
            dshapi.attachment_path("../secret")

    def test_message_normalizes_image_and_file_attachments(self) -> None:
        item = {"role": "user", "seq": 1, "content": [
            {"type": "text", "text": "看这个"},
            {"type": "image", "attachment": {"attachmentId": "sha256:aaaa", "mediaType": "image/jpeg", "bytes": 123}},
            {"type": "file", "attachment": {"attachmentId": "sha256:bbbb", "name": "计算机基础.docx", "bytes": 99}},
        ]}
        row = dshapi._message(item, 0)
        self.assertEqual(row["images"], ["sha256:aaaa"])
        self.assertEqual(row["files"][0]["id"], "sha256:bbbb")
        self.assertEqual(row["files"][0]["name"], "计算机基础.docx")
        self.assertEqual(row["files"][0]["size"], 99)

    def test_workspace_list_falls_back_to_next_rpc(self) -> None:
        missing = dshapi.DshError("DSH RPC HTTP 404", "not_found")
        with mock.patch.object(dshapi, "rpc", side_effect=[missing, {"entries": [], "truncated": False}]) as rpc:
            value = dshapi.ws_list("session-123", "")
        self.assertEqual(value["entries"], [])
        self.assertEqual(rpc.call_args.args, ("workspaceFiles/list", {"workspaceFileScopeId": "session-123", "path": "."}))

    def test_workspace_read_falls_back_to_next_rpc(self) -> None:
        missing = dshapi.DshError("DSH RPC HTTP 404", "not_found")
        with mock.patch.object(dshapi, "rpc", side_effect=[missing, {"text": "hello", "eof": True}]) as rpc:
            value = dshapi.ws_read("session-123", "README.md")
        self.assertEqual(value["text"], "hello")
        self.assertEqual(rpc.call_args.args, ("workspaceFiles/read", {
            "workspaceFileScopeId": "session-123", "path": "README.md", "range": {"offset": 1, "limit": 5000},
        }))

    def test_trajectory_falls_back_to_event_records(self) -> None:
        missing = dshapi.DshError("DSH RPC HTTP 404", "not_found")
        records = [{"event": {"type": "turn/start", "seq": 1}}, {"event": {"type": "turn/end", "seq": 2}}]
        with mock.patch.object(dshapi, "rpc", side_effect=[missing, {"records": records}]) as rpc:
            self.assertEqual(dshapi.trajectory("session-123", 2), records)
        self.assertEqual(rpc.call_args.args[0], "session/events")
        self.assertEqual(rpc.call_args.args[1]["request"]["maxMessages"], 2)

    def test_generated_files_reports_unsupported(self) -> None:
        with mock.patch.object(dshapi, "rpc", side_effect=dshapi.DshError("DSH RPC HTTP 404", "not_found")):
            with self.assertRaises(dshapi.DshError) as caught:
                dshapi.generated_files("session-123")
        self.assertEqual(caught.exception.code, "generated_not_supported")


class KeyboardTests(unittest.TestCase):
    def type_text(self, text: str) -> mock.Mock:
        with mock.patch.object(bridge.os, "name", "nt"), mock.patch.object(bridge.ctypes, "windll", create=True) as windll:
            windll.user32.VkKeyScanW.side_effect = lambda char: char if char <= 0x7F else -1
            bridge.keyboard_action({"action": "type", "text": text})
            return windll.user32

    def test_empty_and_ascii_input(self) -> None:
        user32 = self.type_text("")
        user32.SendInput.assert_not_called()
        user32 = self.type_text("Az!")
        self.assertEqual(user32.keybd_event.call_count, 6)
        user32.SendInput.assert_not_called()

    def test_unicode_input_including_surrogate_pair(self) -> None:
        user32 = self.type_text("中文😀")
        self.assertEqual(user32.SendInput.call_count, 4)
        self.assertNotIn("ULONG_PTR", str(user32.SendInput.call_args))

    def test_paste_shortcut_sets_clipboard(self) -> None:
        with mock.patch.object(bridge.os, "name", "nt"), mock.patch.object(bridge.ctypes, "windll", create=True) as windll, \
             mock.patch.object(bridge.CLIPBOARD, "set") as set_clipboard:
            bridge.keyboard_action({"action": "paste", "text": "DSH_PASTE_OK"})
        set_clipboard.assert_called_once_with("DSH_PASTE_OK")
        self.assertEqual(windll.user32.keybd_event.call_count, 4)

    def test_mouse_drag(self) -> None:
        with mock.patch.object(bridge.os, "name", "nt"), mock.patch.object(bridge.ctypes, "windll", create=True) as windll:
            bridge.mouse_action({"action": "drag", "points": [[1, 2], [3, 4]]})
        self.assertEqual(windll.user32.SetCursorPos.call_count, 2)
        self.assertEqual(windll.user32.mouse_event.call_count, 2)

    def test_mouse_relative_move(self) -> None:
        def cursor_at(pointer):
            pointer._obj.x = 100
            pointer._obj.y = 200
            return 1
        with mock.patch.object(bridge.os, "name", "nt"), mock.patch.object(bridge.ctypes, "windll", create=True) as windll:
            windll.user32.GetCursorPos.side_effect = cursor_at
            bridge.mouse_action({"action": "move", "dx": 15, "dy": -8})
            bridge.mouse_action({"action": "move", "dx": -5})
        self.assertEqual(windll.user32.GetCursorPos.call_count, 2)
        self.assertEqual([call.args for call in windll.user32.SetCursorPos.call_args_list], [(115, 192), (95, 200)])
        windll.user32.mouse_event.assert_not_called()

    def test_extended_shortcut_keys(self) -> None:
        with mock.patch.object(bridge.os, "name", "nt"), mock.patch.object(bridge.ctypes, "windll", create=True) as windll:
            bridge.keyboard_action({"action": "shortcut", "keys": ["CTRL", "INSERT", "PAGEDOWN", "VOLUMEUP", "F12"]})
        self.assertEqual(windll.user32.keybd_event.call_count, 10)
        self.assertEqual([call.args[0] for call in windll.user32.keybd_event.call_args_list],
                         [0x11, 0x2D, 0x22, 0xAF, 0x7B, 0x7B, 0xAF, 0x22, 0x2D, 0x11])


class CameraProviderTests(unittest.TestCase):
    def test_camera_output_supports_create_write_and_truncate(self) -> None:
        source = (Path(__file__).resolve().parents[1] / "android" / "java" / "com" / "dsh" / "remote" / "CameraProvider.java").read_text(encoding="utf-8")
        self.assertIn('if ("w".equals(mode) || "wt".equals(mode)) return ParcelFileDescriptor.MODE_WRITE_ONLY | ParcelFileDescriptor.MODE_CREATE | ParcelFileDescriptor.MODE_TRUNCATE;', source)
        self.assertIn('if ("rwt".equals(mode)) return ParcelFileDescriptor.MODE_READ_WRITE | ParcelFileDescriptor.MODE_CREATE | ParcelFileDescriptor.MODE_TRUNCATE;', source)
        self.assertIn("ParcelFileDescriptor.open(resolve(uri), modeToMode(mode))", source)


class ReleaseTests(unittest.TestCase):
    def test_versions_and_artifact_hashes_match(self) -> None:
        root = Path(__file__).resolve().parents[1]
        records = dict(line.split("=", 1) for line in (root / "VERSION.txt").read_text(encoding="utf-8").splitlines()[1:] if "=" in line)
        version = (root / "VERSION.txt").read_text(encoding="utf-8").splitlines()[0].strip()
        manifest = (root / "android" / "AndroidManifest.xml").read_text(encoding="utf-8")
        harmony = (root / "harmony" / "AppScope" / "app.json5").read_text(encoding="utf-8")
        cargo = (root / "rust" / "Cargo.toml").read_text(encoding="utf-8")
        self.assertIn(f'versionName="{version}"', manifest)
        self.assertIn('versionCode="126"', manifest)
        handoff = (root / "HANDOFF.md").read_text(encoding="utf-8")
        self.assertIn("versionCode 126", handoff)
        self.assertIn(f"versionName: '{version}'", harmony)
        self.assertIn("versionCode: 300116", harmony)
        self.assertIn(f'version = "{version}"', cargo)
        artifacts = {
            "APK_SHA256": root / "DSHRemote-debug.apk",
            "NATIVE_SHA256": root / "native" / "dsh-remote-native.exe",
            "HAP_SHA256": root / "harmony" / "DSHRemote-unsigned.hap",
        }
        for key, path in artifacts.items():
            self.assertEqual(records[key], hashlib.sha256(path.read_bytes()).hexdigest(), key)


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

    def test_low_monotonic_clock_does_not_block_first_fetch(self) -> None:
        with mock.patch.object(bridge.time, "monotonic", return_value=89.0):
            self.assertEqual(self.cache.get("key", 10, lambda: "fresh"), "fresh")
            self.assertEqual(self.cache.get("key", 10, lambda: "unused"), "fresh")

    def test_cache_and_log_paths_are_isolated(self) -> None:
        self.assertTrue(bridge.CENTRAL_TOKEN_DIR.is_relative_to(TEST_RUNTIME))
        self.assertTrue(bridge.CACHE_DIR.is_relative_to(TEST_RUNTIME))
        self.assertTrue(Path(os.environ["DSH_LOG_FILE"]).is_relative_to(TEST_RUNTIME))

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
        self.assertIn("history:v3:session-123:60:latest", cache.values)


class BridgeIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        bridge.TOKEN = "0123456789abcdef"
        bridge.SECURITY.master_token = bridge.TOKEN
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

    def test_valid_token_survives_failed_auth_lockout(self) -> None:
        for _ in range(5):
            self.assertEqual(self.call("/api/ping", token="bad")[0], 401)
        self.assertEqual(self.call("/api/ping", token="bad")[0], 429)
        # The IP lockout must not take down an already-authenticated device.
        self.assertEqual(self.call("/api/ping")[0], 200)

    def test_valid_totp_token_survives_failed_auth_lockout(self) -> None:
        bridge.SECURITY.set_totp(True, "JBSWY3DPEHPK3PXP")
        try:
            for _ in range(5):
                self.assertEqual(self.call("/api/ping", token="bad")[0], 401)
            self.assertEqual(self.call("/api/ping", token="bad")[0], 429)
            req = request.Request(f"http://127.0.0.1:{self.port}/api/ping",
                                  headers={"X-Bridge-Token": bridge.TOKEN, "X-Bridge-OTP": bridge._totp("JBSWY3DPEHPK3PXP")})
            with request.urlopen(req, timeout=5) as response:
                self.assertEqual(response.status, 200)
        finally:
            bridge.SECURITY.set_totp(False)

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

    def test_pairing_token_is_one_time_and_exchanges_for_admin_device(self) -> None:
        status, body = self.call("/pair?data=1")
        self.assertEqual(status, 200)
        pairing = body["token"]
        self.assertNotEqual(pairing, bridge.TOKEN)
        self.assertTrue(body["oneTime"])
        # a pairing token is not a regular credential
        self.assertEqual(self.call("/api/ping", token=pairing)[0], 401)
        status, exchanged = self.call("/api/pair/exchange", {"name": "Test phone", "platform": "android"}, token=pairing)
        self.assertEqual(status, 200)
        self.assertTrue(exchanged["ok"])
        device_token = exchanged["token"]
        self.assertEqual(self.call("/api/ping", token=device_token)[0], 200)
        # paired devices keep the admin capabilities the old master-token QR had
        self.assertEqual(self.call("/api/devices", token=device_token)[0], 200)
        # ... and the one-time token is dead once exchanged
        self.assertEqual(self.call("/api/pair/exchange", {"name": "again"}, token=pairing)[0], 401)

    def test_udp_discovery_announces_mac_and_one_time_token(self) -> None:
        pick = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        pick.bind(("127.0.0.1", 0))
        port = pick.getsockname()[1]
        pick.close()
        endpoint = {"url": "http://192.0.2.3:8770", "type": "lan", "ip": "192.0.2.3",
                    "mac": "02:11:22:33:44:55", "prefix": 24}
        with mock.patch.object(bridge, "local_endpoints", return_value=[endpoint]):
            discovery = udpdiscovery.UdpDiscovery(port, lambda sender: bridge._udp_announce(sender),
                                                   allow=bridge._lan_source_allowed)
            discovery.start()
            probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                probe.settimeout(3)
                payload, private = udpdiscovery.make_probe()
                probe.sendto(json.dumps(payload).encode(), ("127.0.0.1", port))
                raw = json.loads(probe.recvfrom(4096)[0])
                first = udpdiscovery.open_announce(raw, private)
                time.sleep(0.6)  # per-source probe throttle
                payload, private = udpdiscovery.make_probe()
                probe.sendto(json.dumps(payload).encode(), ("127.0.0.1", port))
                raw2 = json.loads(probe.recvfrom(4096)[0])
                second = udpdiscovery.open_announce(raw2, private)
            finally:
                discovery.stop()
                probe.close()
        self.assertIsNotNone(first)
        self.assertEqual(first["type"], "dsh-remote-announce")
        self.assertEqual(first["name"], socket.gethostname())
        self.assertEqual(first["mac"], "02:11:22:33:44:55")
        self.assertNotEqual(first["token"], bridge.TOKEN)
        self.assertNotEqual(first["token"], second["token"])
        # the MAC and token never travel in clear text on the wire
        wire = json.dumps(raw)
        self.assertNotIn("mac", raw)
        self.assertNotIn("02:11:22:33:44:55", wire)
        self.assertNotIn(first["token"], wire)
        status, exchanged = self.call("/api/pair/exchange", {"name": "UDP phone"}, token=first["token"])
        self.assertEqual(status, 200)
        self.assertTrue(exchanged["token"])
        self.assertEqual(self.call("/api/pair/exchange", {"name": "replay"}, token=first["token"])[0], 401)

    def test_udp_discovery_is_lan_only(self) -> None:
        self.assertFalse(bridge._lan_source_allowed("8.8.8.8"))
        with mock.patch.object(bridge, "local_endpoints", return_value=[
                {"url": "http://192.0.2.3:8770", "type": "lan", "ip": "192.0.2.3", "prefix": 24,
                 "mac": "02:11:22:33:44:55"}]):
            self.assertTrue(bridge._lan_source_allowed("192.0.2.5"))
            self.assertFalse(bridge._lan_source_allowed("10.0.0.9"))

    def test_udp_discovery_survives_oversized_datagram(self) -> None:
        pick = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        pick.bind(("127.0.0.1", 0))
        port = pick.getsockname()[1]
        pick.close()
        endpoint = {"url": "http://192.0.2.3:8770", "type": "lan", "ip": "192.0.2.3",
                    "mac": "02:11:22:33:44:55", "prefix": 24}
        with mock.patch.object(bridge, "local_endpoints", return_value=[endpoint]):
            discovery = udpdiscovery.UdpDiscovery(port, lambda sender: bridge._udp_announce(sender))
            discovery.start()
            probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                probe.settimeout(3)
                # Windows raises WSAEMSGSIZE for this; the receive loop must
                # swallow the error (with a short back-off) and keep serving.
                probe.sendto(b"{" + b"x" * 20000, ("127.0.0.1", port))
                time.sleep(0.2)
                payload, private = udpdiscovery.make_probe()
                probe.sendto(json.dumps(payload).encode(), ("127.0.0.1", port))
                raw = json.loads(probe.recvfrom(4096)[0])
                announced = udpdiscovery.open_announce(raw, private)
            finally:
                discovery.stop()
                probe.close()
        self.assertIsNotNone(announced)
        self.assertEqual(announced["type"], "dsh-remote-announce")

    def test_username_password_login_and_logout_revokes_token(self) -> None:
        status, body = self.call("/api/auth/password", {"username": "alice", "password": "correct horse battery"})
        self.assertEqual(status, 200)
        account = bridge.SECURITY.data["account"]
        self.assertEqual(account["username"], "alice")
        self.assertNotIn("correct horse battery", json.dumps(account))
        self.assertEqual(self.call("/api/auth/login", {"username": "alice", "password": "wrong"})[0], 401)
        status, login = self.call("/api/auth/login", {"username": "alice", "password": "correct horse battery"})
        self.assertEqual(status, 200)
        token = login["token"]
        self.assertEqual(self.call("/api/ping", token=token)[0], 200)
        self.assertEqual(self.call("/api/auth/logout", {}, token=token)[0], 200)
        self.assertEqual(self.call("/api/ping", token=token)[0], 401)

    def test_verification_code_login_is_single_use(self) -> None:
        sent: dict[str, str] = {}
        with mock.patch.dict(os.environ, {"DSH_AUTH_TARGETS": "+15550001234"}), \
             mock.patch.object(otpdelivery, "send_code", side_effect=lambda channel, target, code: sent.update(
                channel=channel, target=target, code=code)) as sender:
            status, body = self.call("/api/auth/code", {"channel": "sms", "target": "+15550001234"})
        self.assertEqual(status, 200)
        self.assertTrue(body["sent"])
        sender.assert_called_once()
        self.assertEqual(sent["target"], "+15550001234")
        status, login = self.call("/api/auth/login", {"target": "+15550001234", "code": sent["code"]})
        self.assertEqual(status, 200)
        self.assertTrue(login["token"])
        # a verification code can only be used once
        self.assertEqual(self.call("/api/auth/login", {"target": "+15550001234", "code": sent["code"]})[0], 401)

    def test_tunnel_response_strips_mac(self) -> None:
        endpoints = [{"url": "http://192.0.2.3:8770", "type": "lan", "ip": "192.0.2.3",
                      "mac": "02:11:22:33:44:55", "prefix": 24}]
        handler = object.__new__(bridge.Handler)
        handler.client_address = ("127.0.0.1", 12345)
        handler.headers = {"Host": "demo.trycloudflare.com", "CF-Connecting-IP": "203.0.113.10"}
        with mock.patch.object(bridge, "TUNNEL_HOST", "demo.trycloudflare.com"), \
             mock.patch.object(bridge, "local_endpoints", return_value=endpoints):
            visible = handler.visible_endpoints()
            self.assertNotIn("mac", visible[0])
            handler.headers = {"Host": "192.0.2.3:8770"}
            # loopback is not a direct LAN client either
            self.assertNotIn("mac", handler.visible_endpoints()[0])
            handler.client_address = ("192.0.2.5", 4567)
            self.assertEqual(handler.visible_endpoints()[0]["mac"], "02:11:22:33:44:55")

    def test_path_traversal_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            status, body = self.call(f"/api/files/raw?root={root}&path=../outside.txt")
        self.assertIn(status, (403, 404))

    def test_file_routes_are_confined_to_server_roots(self) -> None:
        # Not under %TEMP%: on Windows that is inside AppData, which is on the
        # sensitive-path blacklist, so a mocked "allowed" root there is refused.
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]) as directory:
            root = Path(directory).resolve()
            inside = root / "inside.txt"
            inside.write_text("ok", encoding="utf-8")
            outside = root.parent / "outside-allowed-roots.txt"
            outside.write_text("no", encoding="utf-8")
            try:
                with mock.patch.object(bridge, "allowed_file_roots", return_value=[root]):
                    self.assertEqual(self.call("/api/files/stat?path=" + quote(str(inside)))[0], 200)
                    self.assertEqual(self.call("/api/files/stat?path=" + quote(str(outside)))[0], 403)
                    self.assertEqual(self.call("/api/files/raw?path=" + quote(str(outside)))[0], 403)
                    status, _ = self.call("/api/transfers", {"direction": "download", "path": str(outside)})
                    self.assertEqual(status, 403)
            finally:
                outside.unlink(missing_ok=True)

    def test_file_roots_are_default_deny(self) -> None:
        with mock.patch.dict(os.environ, {"DSH_FILE_ROOTS": ""}):
            bridge._FILE_ROOTS_CACHE.pop("", None)
            self.assertEqual(bridge.allowed_file_roots(), [])
            with tempfile.TemporaryDirectory() as directory:
                sample = Path(directory) / "secret.txt"
                sample.write_text("no", encoding="utf-8")
                self.assertEqual(self.call("/api/files/stat?path=" + quote(str(sample)))[0], 403)
                self.assertEqual(self.call("/api/files/raw?path=" + quote(str(sample)))[0], 403)
            bridge._FILE_ROOTS_CACHE.pop("", None)
        # An operator-provided absolute directory is still honoured.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            with mock.patch.dict(os.environ, {"DSH_FILE_ROOTS": str(root)}):
                bridge._FILE_ROOTS_CACHE.pop(str(root), None)
                self.assertEqual(bridge.allowed_file_roots(), [root])
            bridge._FILE_ROOTS_CACHE.pop(str(root), None)

    def test_sensitive_paths_are_blocked(self) -> None:
        home = Path.home()
        for path in (home / ".aws" / "credentials", home / ".kube" / "config", home / ".netrc",
                     home / ".git-credentials", home / ".npmrc",
                     home / ".ssh" / "id_rsa", home / ".dsh" / "bridge-token.txt"):
            with self.subTest(path=str(path)):
                self.assertTrue(bridge._is_sensitive_path(path))
        self.assertFalse(bridge._is_sensitive_path(home / "dsh-remote" / "README.md"))

    def test_request_id_rejects_path_characters(self) -> None:
        with mock.patch.object(dshapi, "state", return_value={"running": False}), \
             mock.patch.object(dshapi, "prompt", return_value=True) as prompt:
            for bad in ["../../evil", "a/b", "a\\\\b", "a b"]:
                status, body = self.call("/api/dsh/send", {"sid": "session-123", "text": "hi",
                                                            "requestId": bad, "mode": "auto"})
                self.assertEqual(status, 400)
            prompt.assert_not_called()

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

    def test_terminal_reads_small_output_before_process_exit(self) -> None:
        shell = bridge._Shell()
        process = subprocess.Popen([
            sys.executable, "-u", "-c", "import time; print('DSH_SMALL_OK', flush=True); time.sleep(5)",
        ], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        reader = threading.Thread(target=shell._reader, args=(process,), daemon=True)
        reader.start()
        try:
            deadline = time.monotonic() + 2
            result = shell.read(0)
            while "DSH_SMALL_OK" not in result["data"] and time.monotonic() < deadline:
                time.sleep(.02)
                result = shell.read(0)
            self.assertIn("DSH_SMALL_OK", result["data"])
            self.assertGreater(result["pos"], 0)
            self.assertIsNone(process.poll())
        finally:
            process.kill()
            process.wait(timeout=2)
            reader.join(timeout=2)
            if process.stdin:
                process.stdin.close()
            if process.stdout:
                process.stdout.close()

    def test_generated_unsupported_is_not_reported_as_busy(self) -> None:
        error = dshapi.DshError("Generated files are not supported by this DSH version", "generated_not_supported")
        with mock.patch.object(dshapi, "generated_files", side_effect=error):
            status, body = self.call("/api/dsh/generated?sid=session-123&refresh=1")
        self.assertEqual(status, 400)
        self.assertEqual(body["error"], "generated_not_supported")

    def test_explicit_backend_registry_overrides_prefix(self) -> None:
        bridge._register_backend("session_shared", "dsh")
        self.assertEqual(bridge._backend("session_shared"), "dsh")
        bridge._register_backend("session_shared", "kimi")
        self.assertEqual(bridge._backend("session_shared"), "kimi")

    def test_kimi_pin_is_explicitly_unsupported(self) -> None:
        status, body = self.call("/api/dsh/pin", {"sid": "session_abc", "on": True})
        self.assertEqual(status, 400)
        self.assertEqual(body["error"], "pin_not_supported")

    def test_dsh_pin_and_archive_dispatch_to_dshapi(self) -> None:
        with mock.patch.object(dshapi, "pin", return_value={}) as pin, \
             mock.patch.object(dshapi, "archive", return_value={}) as archive:
            self.assertEqual(self.call("/api/dsh/pin", {"sid": "session-123", "on": True}), (200, {"ok": True}))
            self.assertEqual(self.call("/api/dsh/archive", {"sid": "session-123", "on": False}), (200, {"ok": True}))
        pin.assert_called_once_with("session-123", True)
        archive.assert_called_once_with("session-123", False)

    def test_archive_not_supported_is_structured(self) -> None:
        error = dshapi.DshError("Session archive is not supported by this DSH version", "archive_not_supported")
        with mock.patch.object(dshapi, "archive", side_effect=error):
            status, body = self.call("/api/dsh/archive", {"sid": "session-123", "on": True})
        self.assertEqual(status, 400)
        self.assertEqual(body["error"], "archive_not_supported")
        self.assertIn("not supported", body["message"])

    def test_readonly_device_and_revoke(self) -> None:
        status, body = self.call("/api/devices", {"name": "Readonly", "readonly": True})
        self.assertEqual(status, 201)
        token = body["device"]["token"]
        self.assertEqual(self.call("/api/ping", token=token)[0], 200)
        self.assertEqual(self.call("/api/clipboard", {"text": "denied"}, token=token), (403, {"ok": False, "error": "read_only"}))
        self.assertEqual(self.call("/api/devices/revoke", {"id": body["device"]["id"]})[0], 200)
        self.assertEqual(self.call("/api/ping", token=token)[0], 401)

    def test_power_requires_confirmation(self) -> None:
        with mock.patch.object(bridge, "power_action") as action:
            self.assertEqual(self.call("/api/power", {"action": "lock"})[0], 400)
            self.assertEqual(self.call("/api/power", {"action": "lock", "confirm": True})[0], 200)
        action.assert_called_once_with("lock")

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

    def test_questionnaire_answer_endpoint_reports_acceptance(self) -> None:
        answers = [{"id": "q1", "selected": ["A"]}]
        with mock.patch.object(dshapi, "answer_question", return_value=False) as answer:
            status, body = self.call("/api/dsh/questionnaire/answer", {
                "sid": "session-123", "callId": "call-1", "answers": answers,
            })
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        self.assertFalse(body["accepted"])
        answer.assert_called_once_with("session-123", "call-1", answers)
        self.assertEqual(self.call("/api/dsh/questionnaire/answer", {
            "sid": "session-123", "callId": "call-1", "answers": [],
        })[0], 400)

    def assert_sse_disconnects(self, sid: str, effect) -> None:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2)
        metrics = bridge.Metrics()
        try:
            with mock.patch.object(bridge, "METRICS", metrics), mock.patch.object(dshstream, "follow", side_effect=effect):
                connection.request("GET", f"/api/dsh/stream?sid={sid}", headers={"X-Bridge-Token": bridge.TOKEN})
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                payload = response.read().decode("utf-8")
        finally:
            connection.close()
        lines = [line for line in payload.splitlines() if line]
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0].removeprefix("data: ")), {"type": "error", "error": "dsh_stream_disconnected"})
        self.assertNotIn(": keep-alive", payload)
        with bridge._STREAMS_LOCK:
            self.assertNotIn(sid, bridge._STREAMS)
        self.assertEqual(metrics.counters["sse_connections_active"], 0)

    def test_sse_eof_writes_error_and_closes(self) -> None:
        self.assert_sse_disconnects("session-eof", lambda *_: iter(()))

    def test_sse_reader_error_writes_error_and_closes(self) -> None:
        self.assert_sse_disconnects("session-error", RuntimeError("read failed"))

    def test_sse_passes_and_sets_stop_event_for_follow(self) -> None:
        captured = []

        def frames(sid, stop=None):
            captured.append(stop)
            yield {"type": "delta", "text": "hello", "seq": 1}

        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        with mock.patch.object(dshstream, "follow", side_effect=frames):
            connection.request("GET", "/api/dsh/stream?sid=session-stop-event", headers={"X-Bridge-Token": bridge.TOKEN})
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            payload = response.read().decode("utf-8")
        connection.close()
        self.assertIn('"delta"', payload)
        self.assertEqual(len(captured), 1)
        self.assertIsInstance(captured[0], threading.Event)
        self.assertTrue(captured[0].is_set())
        self.assertNotIn("session-stop-event", bridge._STREAMS)
        self.assertNotIn(id(captured[0]), bridge._STREAM_READERS)

    def test_stop_all_streams_signals_readers(self) -> None:
        stop = threading.Event()
        finished = threading.Event()

        def reader() -> None:
            stop.wait(5)
            finished.set()

        thread = threading.Thread(target=reader, daemon=True)
        thread.start()
        with bridge._STREAMS_LOCK:
            bridge._STREAMS["session-shutdown"] = stop
            bridge._STREAM_READERS[id(stop)] = thread
        try:
            bridge._stop_all_streams()
        finally:
            with bridge._STREAMS_LOCK:
                bridge._STREAMS.pop("session-shutdown", None)
                bridge._STREAM_READERS.pop(id(stop), None)
        self.assertTrue(finished.is_set())
        thread.join(timeout=2)
        self.assertFalse(thread.is_alive())

    def test_sse_client_disconnect_stops_blocked_follow(self) -> None:
        started = threading.Event()
        closed = threading.Event()

        def frames(sid, stop=None):
            started.set()
            try:
                stop.wait(10)
            finally:
                closed.set()
            if False:
                yield {}

        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        with mock.patch.object(dshstream, "follow", side_effect=frames):
            connection.request("GET", "/api/dsh/stream?sid=session-idle-disconnect", headers={"X-Bridge-Token": bridge.TOKEN})
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            self.assertTrue(started.wait(3))
            response.close()
            connection.close()
            self.assertTrue(closed.wait(5), "SSE reader did not stop after the client disconnected")
        self.assertNotIn("session-idle-disconnect", bridge._STREAMS)


class DshStreamFrameTests(unittest.TestCase):
    def test_questionnaire_tool_call_and_result_frames_are_readable_text(self) -> None:
        questions = [{"id": "deepseek", "header": "DeepSeek 与显卡", "question": "仍要下载吗？",
                      "options": [{"label": "仍下载（推荐）"}, {"label": "只下 Qwen 4"}]}]
        arguments = json.dumps({"questions": questions}, ensure_ascii=False)
        call = dshstream._frame({"type": "event", "event": {"type": "tool/call", "data": {
            "callId": "call_stream_q", "name": "ask_user_question", "arguments": arguments}}}, 7)
        self.assertEqual(call["type"], "delta")
        self.assertEqual(call["questionnaire"], "call")
        self.assertEqual(call["seq"], 7)
        self.assertIn("📋 问卷", call["text"])
        self.assertIn("仍要下载吗？", call["text"])
        self.assertIn("○ 只下 Qwen 4", call["text"])
        result = dshstream._frame({"type": "event", "event": {"type": "tool/result", "data": {"message": {
            "role": "tool", "toolCallId": "call_stream_q",
            "content": [{"type": "text", "text": json.dumps(
                {"answers": [{"id": "deepseek", "selected": ["只下 Qwen 4"]}]}, ensure_ascii=False)}],
        }}}}, 8)
        self.assertEqual(result["type"], "delta")
        self.assertEqual(result["questionnaire"], "result")
        self.assertIn("✅ 问卷已提交", result["text"])
        self.assertIn("· DeepSeek 与显卡：只下 Qwen 4", result["text"])

    def test_questionnaire_pending_result_keeps_tool_result_frame(self) -> None:
        arguments = json.dumps({"questions": [{"id": "q", "question": "继续？", "options": [{"label": "是"}]}]})
        dshstream._frame({"type": "event", "event": {"type": "tool/call", "data": {
            "callId": "call_stream_pending", "name": "ask_user_question", "arguments": arguments}}}, 1)
        frame = dshstream._frame({"type": "event", "event": {"type": "tool/result", "data": {"message": {
            "role": "tool", "toolCallId": "call_stream_pending",
            "content": [{"type": "text", "text": json.dumps({"pending": True, "callId": "call_stream_pending"})}],
        }}}}, 2)
        self.assertEqual(frame["type"], "tool/result")

    def test_unrelated_tool_call_keeps_tool_call_frame(self) -> None:
        frame = dshstream._frame({"type": "event", "event": {"type": "tool/call", "data": {
            "callId": "call_normal", "name": "pwsh", "arguments": "{}"}}}, 1)
        self.assertEqual(frame["type"], "tool/call")
        self.assertEqual(frame["data"]["name"], "pwsh")

    def test_seq_is_connection_local_and_monotonic(self) -> None:
        frames = [
            dshstream._frame({"type": "assistant-stream", "frame": {"type": "start"}}, 1),
            dshstream._frame({"type": "event", "seq": 900, "event": {"type": "session/state", "seq": 900, "data": {}}}, 2),
            dshstream._frame({"type": "assistant-stream", "frame": {"type": "chunk", "chunk": {"type": "text/delta", "text": "hi"}}}, 3),
        ]
        self.assertEqual([frame["seq"] for frame in frames], [1, 2, 3])
        self.assertEqual(frames[2]["text"], "hi")

    def test_native_transport_error_preserves_structured_details(self) -> None:
        message = {"type": "error", "error": {"error": "upstream failed", "code": "session_expired"}}
        with mock.patch.object(dshapi, "discover_authority", return_value=("127.0.0.1", 1234)), \
             mock.patch.object(dshapi, "_auth_cookie", return_value="test-cookie"), \
             mock.patch.object(dshstream, "native_events", return_value=iter([message])):
            with self.assertRaises(dshapi.DshError) as caught:
                list(dshstream._follow_native("session-123"))
        self.assertEqual(str(caught.exception), "upstream failed")
        self.assertEqual(caught.exception.code, "session_expired")

    def test_native_nested_item_error_is_not_a_transport_error(self) -> None:
        messages = [
            {"type": "item", "value": {"type": "error", "data": {"message": "recoverable item error", "code": "item_failed"}}},
            {"type": "item", "value": {"type": "text", "data": {"text": "still running"}}},
        ]
        with mock.patch.object(dshapi, "discover_authority", return_value=("127.0.0.1", 1234)), \
             mock.patch.object(dshapi, "_auth_cookie", return_value="test-cookie"), \
             mock.patch.object(dshstream, "native_events", return_value=iter(messages)):
            frames = list(dshstream._follow_native("session-123"))
        self.assertEqual(frames, [
            {"type": "error", "error": "recoverable item error", "seq": 1},
            {"type": "delta", "text": "still running", "seq": 2},
        ])

    def test_native_stream_stops_blocked_child_when_signalled(self) -> None:
        spawned: list[subprocess.Popen] = []
        real_popen = subprocess.Popen

        def fake_popen(argv, **kwargs):
            process = real_popen([sys.executable, "-c", "import time; time.sleep(60)"], **kwargs)
            spawned.append(process)
            return process

        stop = threading.Event()
        consumer = threading.Thread(target=lambda: list(dshstream.native_events(
            "session-stop", "dsh", "cookie", "http://127.0.0.1:1", stop)), daemon=True)
        with mock.patch.object(dshstream.subprocess, "Popen", side_effect=fake_popen):
            consumer.start()
            deadline = time.monotonic() + 5
            while not spawned and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(spawned, "native_events did not spawn the child")
            process = spawned[0]
            self.assertIsNone(process.poll())
            stop.set()
            consumer.join(timeout=5)
        self.assertFalse(consumer.is_alive(), "native_events ignored stop while blocked on stdout")
        self.assertIsNotNone(process.poll(), "native child survived the stop signal")
        if process.stdout is not None:
            process.stdout.close()

    def test_native_events_do_not_spawn_after_stop(self) -> None:
        stop = threading.Event()
        stop.set()
        with mock.patch.object(dshstream.subprocess, "Popen") as popen:
            self.assertEqual(list(dshstream.native_events("s", "dsh", "c", "o", stop)), [])
        popen.assert_not_called()

    def test_follow_threads_stop_event_to_native_transport(self) -> None:
        stop = threading.Event()
        with mock.patch.object(dshstream, "native_available", return_value=True), \
             mock.patch.object(dshstream, "_follow_native", return_value=iter([])) as native:
            list(dshstream.follow("session-123", stop))
        native.assert_called_once_with("session-123", stop)

    def test_workspace_snapshot_reads_baseline_pin_and_archive_sets(self) -> None:
        import types as _types
        client, server = socket.socketpair()
        baseline = {"type": "item", "streamId": "stream-1", "value": {
            "type": "baseline", "value": {"items": [], "archivedSessionIds": ["session-b"], "pinnedSessionIds": ["session-a"]}}}
        payload = json.dumps(baseline).encode("utf-8")
        header = bytes([0x81, len(payload)]) if len(payload) < 126 else bytes([0x81, 126]) + struct.pack(">H", len(payload))
        server.sendall(header + payload)
        try:
            with mock.patch.object(dshapi, "discover_authority", return_value=("127.0.0.1", 1)), \
                 mock.patch.object(dshstream, "_websocket", return_value=client), \
                 mock.patch.object(dshstream.uuid, "uuid4", return_value=_types.SimpleNamespace(hex="stream-1")):
                snapshot = dshstream.workspace_snapshot()
            self.assertEqual(snapshot, {"archived": ["session-b"], "pinned": ["session-a"]})
            server.settimeout(2)
            request_frames = server.recv(65536)
            length = request_frames[1] & 0x7F
            offset = 2
            if length == 126:
                length = struct.unpack(">H", request_frames[2:4])[0]
                offset = 4
            mask = request_frames[offset:offset + 4]
            body = request_frames[offset + 4:offset + 4 + length]
            opened = bytes(byte ^ mask[index % 4] for index, byte in enumerate(body))
            self.assertIn(b"workspace/follow", opened)
        finally:
            server.close()
            client.close()


if __name__ == "__main__":
    unittest.main()
