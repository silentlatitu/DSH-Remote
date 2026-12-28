# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import codecs
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import uuid
from typing import Any


class _COORD(ctypes.Structure):
    _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]


class _STARTUPINFOEX(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD), ("reserved", ctypes.c_void_p), ("desktop", ctypes.c_void_p), ("title", ctypes.c_void_p),
        ("x", wintypes.DWORD), ("y", wintypes.DWORD), ("width", wintypes.DWORD), ("height", wintypes.DWORD),
        ("xChars", wintypes.DWORD), ("yChars", wintypes.DWORD), ("fill", wintypes.DWORD), ("flags", wintypes.DWORD),
        ("show", wintypes.WORD), ("reserved2", wintypes.WORD), ("reserved2Ptr", ctypes.c_void_p),
        ("stdin", ctypes.c_void_p), ("stdout", ctypes.c_void_p), ("stderr", ctypes.c_void_p),
        ("attributes", ctypes.c_void_p),
    ]


class _PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("process", ctypes.c_void_p), ("thread", ctypes.c_void_p),
                ("processId", wintypes.DWORD), ("threadId", wintypes.DWORD)]


class ConPTY:
    def __init__(self, command: str, cols: int, rows: int) -> None:
        if os.name != "nt":
            raise RuntimeError("conpty_not_supported")
        self.name = "conpty"
        self.kernel = ctypes.windll.kernel32
        self._prototypes()
        self.input_read = ctypes.c_void_p()
        self.input_write = ctypes.c_void_p()
        self.output_read = ctypes.c_void_p()
        self.output_write = ctypes.c_void_p()
        self.console = ctypes.c_void_p()
        self.process = ctypes.c_void_p()
        self.thread = ctypes.c_void_p()
        if not self.kernel.CreatePipe(ctypes.byref(self.input_read), ctypes.byref(self.input_write), None, 0):
            raise RuntimeError("conpty_pipe_failed")
        if not self.kernel.CreatePipe(ctypes.byref(self.output_read), ctypes.byref(self.output_write), None, 0):
            raise RuntimeError("conpty_pipe_failed")
        result = self.kernel.CreatePseudoConsole(_COORD(cols, rows), self.input_read, self.output_write, 0, ctypes.byref(self.console))
        self.kernel.CloseHandle(self.input_read)
        self.kernel.CloseHandle(self.output_write)
        if result != 0:
            raise RuntimeError(f"conpty_create_failed:{result}")
        size = ctypes.c_size_t()
        self.kernel.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(size))
        self.attributes = ctypes.create_string_buffer(size.value)
        if not self.kernel.InitializeProcThreadAttributeList(self.attributes, 1, 0, ctypes.byref(size)):
            raise RuntimeError("conpty_attributes_failed")
        if not self.kernel.UpdateProcThreadAttribute(self.attributes, 0, 0x00020016, ctypes.byref(self.console), ctypes.sizeof(self.console), None, None):
            raise RuntimeError("conpty_attribute_failed")
        startup = _STARTUPINFOEX()
        startup.cb = ctypes.sizeof(startup)
        startup.attributes = ctypes.addressof(self.attributes)
        info = _PROCESS_INFORMATION()
        created = self.kernel.CreateProcessW(None, command, None, None, False, 0x00080000,
                                            None, None, ctypes.byref(startup), ctypes.byref(info))
        self.kernel.DeleteProcThreadAttributeList(self.attributes)
        if not created:
            raise RuntimeError("conpty_process_failed")
        self.process = ctypes.c_void_p(info.process)
        self.thread = ctypes.c_void_p(info.thread)
        self.kernel.CloseHandle(self.thread)

    def _prototypes(self) -> None:
        k = self.kernel
        k.CreatePipe.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD]
        k.CreatePseudoConsole.argtypes = [_COORD, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
        k.CreatePseudoConsole.restype = wintypes.DWORD
        k.ResizePseudoConsole.argtypes = [ctypes.c_void_p, _COORD]
        k.ClosePseudoConsole.argtypes = [ctypes.c_void_p]
        k.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
        k.UpdateProcThreadAttribute.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_size_t,
                                                ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
        k.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
        k.CreateProcessW.restype = wintypes.BOOL
        k.ReadFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
        k.PeekNamedPipe.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        k.WriteFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
        k.WaitForSingleObject.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        k.CloseHandle.argtypes = [ctypes.c_void_p]

    def available(self) -> int:
        available = wintypes.DWORD()
        if not self.kernel.PeekNamedPipe(self.output_read, None, 0, None, ctypes.byref(available), None):
            return 0
        return available.value

    def read(self, size: int = 4096) -> bytes:
        buffer = ctypes.create_string_buffer(size)
        read = wintypes.DWORD()
        if not self.kernel.ReadFile(self.output_read, buffer, size, ctypes.byref(read), None):
            self.last_error = ctypes.GetLastError()
            return b""
        return buffer.raw[:read.value]

    def write(self, data: bytes) -> None:
        written = wintypes.DWORD()
        if not self.kernel.WriteFile(self.input_write, data, len(data), ctypes.byref(written), None):
            raise RuntimeError("terminal_write_failed")

    def resize(self, cols: int, rows: int) -> None:
        if self.kernel.ResizePseudoConsole(self.console, _COORD(cols, rows)) != 0:
            raise RuntimeError("terminal_resize_failed")

    def exit_code(self) -> int:
        code = wintypes.DWORD()
        self.kernel.GetExitCodeProcess(self.process, ctypes.byref(code))
        return code.value

    def alive(self) -> bool:
        return bool(self.process.value) and self.kernel.WaitForSingleObject(self.process, 0) == 0x00000102

    def close(self) -> None:
        if self.console.value:
            self.kernel.ClosePseudoConsole(self.console)
            self.console = ctypes.c_void_p()
        for name in ("input_write", "output_read", "process"):
            handle = getattr(self, name)
            if handle.value:
                self.kernel.CloseHandle(handle)
                setattr(self, name, ctypes.c_void_p())


class PipePTY:
    def __init__(self, command: str | list[str], cols: int, rows: int) -> None:
        self.name = "pipe"
        self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.cols, self.rows = cols, rows

    def read(self, size: int = 4096) -> bytes:
        return self.proc.stdout.read1(size) if self.proc.stdout else b""

    def write(self, data: bytes) -> None:
        if not self.proc.stdin:
            raise RuntimeError("terminal_write_failed")
        self.proc.stdin.write(data)
        self.proc.stdin.flush()

    def resize(self, cols: int, rows: int) -> None:
        self.cols, self.rows = cols, rows

    def alive(self) -> bool:
        return self.proc.poll() is None

    def close(self) -> None:
        if self.alive():
            self.proc.terminate()
            try:
                self.proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self.proc.stdin:
            self.proc.stdin.close()
        if self.proc.stdout:
            self.proc.stdout.close()


class TerminalSession:
    def __init__(self, manager: "TerminalManager", session_id: str, kind: str, cols: int, rows: int) -> None:
        self.manager = manager
        self.id = session_id
        self.kind = kind
        self.cols, self.rows = cols, rows
        self.created = time.time()
        self.buf = ""
        self.pos = 0
        self.lock = threading.Lock()
        command = self.command(kind)
        self.backend = ConPTY(command, cols, rows) if os.environ.get("DSH_TERMINAL_BACKEND") == "conpty" else PipePTY(command, cols, rows)
        self.reader = threading.Thread(target=self._read, name=f"terminal-{session_id}", daemon=True)
        self.reader.start()

    @staticmethod
    def command(kind: str) -> str | list[str]:
        if os.name == "nt":
            commands = {"cmd": "cmd.exe /Q", "powershell": "powershell.exe -NoLogo -NoExit",
                        "bash": "bash.exe", "wsl": "wsl.exe -e bash"}
            if kind not in commands:
                raise ValueError("Unsupported shell")
            return commands[kind]
        if kind not in {"cmd", "powershell", "bash", "wsl"}:
            raise ValueError("Unsupported shell")
        return ["/bin/bash"]

    def _read(self) -> None:
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        while self.backend.alive():
            chunk = self.backend.read()
            if not chunk:
                break
            with self.lock:
                self.buf += decoder.decode(chunk)
                self.pos = len(self.buf) + max(0, self.pos - len(self.buf))
                if len(self.buf) > 1000000:
                    removed = len(self.buf) - 1000000
                    self.buf = self.buf[removed:]
        tail = decoder.decode(b"", final=True)
        if tail:
            with self.lock:
                self.buf += tail
                self.pos = len(self.buf) + max(0, self.pos - len(self.buf))

    def write(self, data: str, echo: bool = False) -> None:
        if not self.backend.alive():
            raise RuntimeError("Terminal is not open")
        self.backend.write(data.encode("utf-8"))
        self.manager.record(self.id, self.kind, data)
        if echo:
            with self.lock:
                self.buf += data
                self.pos = len(self.buf) + max(0, self.pos - len(self.buf))

    def read(self, since: int) -> dict[str, Any]:
        with self.lock:
            base = self.pos - len(self.buf)
            since = max(base, min(int(since), self.pos))
            return {"ok": True, "id": self.id, "data": self.buf[since - base:], "pos": self.pos,
                    "shell": self.kind, "backend": self.backend.name,
                    "cols": self.cols, "rows": self.rows}

    def resize(self, cols: int, rows: int) -> None:
        cols, rows = max(20, min(cols, 500)), max(5, min(rows, 200))
        self.backend.resize(cols, rows)
        self.cols, self.rows = cols, rows

    def public(self) -> dict[str, Any]:
        return {"id": self.id, "shell": self.kind, "created": self.created, "cols": self.cols, "rows": self.rows,
                "backend": self.backend.name, "alive": self.backend.alive()}

    def close(self) -> None:
        self.backend.close()


class TerminalManager:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.record_file = root / "history.json"
        self.sessions: dict[str, TerminalSession] = {}
        self.lock = threading.RLock()

    def start(self, kind: str, session_id: str = "", cols: int = 120, rows: int = 30) -> dict[str, Any]:
        session_id = session_id or uuid.uuid4().hex[:12]
        with self.lock:
            self.close(session_id)
            session = TerminalSession(self, session_id, kind, cols, rows)
            self.sessions[session_id] = session
            return session.public()

    def get(self, session_id: str) -> TerminalSession:
        with self.lock:
            session = self.sessions.get(session_id)
            if not session:
                raise FileNotFoundError(session_id)
            return session

    def list(self) -> list[dict[str, Any]]:
        with self.lock:
            return [session.public() for session in self.sessions.values()]

    def close(self, session_id: str) -> None:
        with self.lock:
            session = self.sessions.pop(session_id, None)
            if session:
                session.close()

    def close_all(self) -> None:
        for session in self.list():
            self.close(session["id"])

    def record(self, session_id: str, kind: str, data: str) -> None:
        with self.lock:
            try:
                rows = json.loads(self.record_file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                rows = []
            rows.append({"id": session_id, "shell": kind, "data": data, "created": time.time()})
            temporary = self.record_file.with_suffix(".tmp")
            temporary.write_text(json.dumps(rows[-500:], ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            os.replace(temporary, self.record_file)

    def history(self, session_id: str = "") -> list[dict[str, Any]]:
        try:
            rows = json.loads(self.record_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rows = []
        return [row for row in rows if not session_id or row["id"] == session_id][-100:]


class LegacyShell:
    def __init__(self, manager: TerminalManager) -> None:
        self.manager = manager
        self.kind = "cmd"

    def start(self, kind: str) -> None:
        result = self.manager.start(kind, "default")
        self.kind = result["shell"]

    def write(self, data: str, echo: bool = False) -> None:
        self.manager.get("default").write(data, echo)

    def read(self, since: int) -> dict[str, Any]:
        try:
            return self.manager.get("default").read(since)
        except FileNotFoundError:
            return {"ok": True, "data": "", "shell": self.kind, "pos": 0}

    def close(self) -> None:
        self.manager.close("default")
