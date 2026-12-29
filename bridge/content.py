# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import difflib
import html
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time
import uuid
from typing import Any, Callable
import wave


CREATE_NO_WINDOW = 0x08000000


class TemplateStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = threading.RLock()
        try:
            self.items = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.items = []
        if not self.items:
            self.items = [
                {"id": "summary", "title": "总结进展", "text": "总结当前进展、已完成事项和下一步。"},
                {"id": "review", "title": "检查代码", "text": "检查这段代码的问题，给出原因、修复和回归验证。"},
                {"id": "continue", "title": "继续任务", "text": "继续当前任务，先验证再修改，完成后汇报结果。"},
            ]
            self._save()

    def _save(self) -> None:
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(self.items, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            os.replace(temporary, self.path)

    def add(self, title: str, text: str) -> dict[str, Any]:
        if not title.strip() or not text.strip():
            raise ValueError("Template title and text are required")
        item = {"id": uuid.uuid4().hex[:12], "title": title.strip()[:100], "text": text.strip()[:10000]}
        with self.lock:
            self.items.append(item)
            self._save()
        return item

    def delete(self, item_id: str) -> None:
        with self.lock:
            before = len(self.items)
            self.items = [item for item in self.items if item["id"] != item_id]
            if len(self.items) == before:
                raise FileNotFoundError(item_id)
            self._save()


def unified_diff(before: str, after: str, name: str = "text") -> str:
    return "\n".join(difflib.unified_diff(before.splitlines(), after.splitlines(),
                                         fromfile=name + ".before", tofile=name + ".after", lineterm=""))


def conversation_markdown(title: str, messages: list[dict[str, Any]]) -> str:
    lines = [f"# {title}", ""]
    for message in messages:
        role = str(message.get("role", "assistant"))
        if role not in {"user", "assistant"}:
            continue
        lines.extend([f"## {'用户' if role == 'user' else '助手'}", "", str(message.get("text", "")), ""])
        if message.get("reasoning"):
            lines.extend(["<details><summary>思考过程</summary>", "", str(message["reasoning"]), "", "</details>", ""])
    return "\n".join(lines)


def markdown_html(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(r"^### (.+)$", r"<h3>\1</h3>", escaped, flags=re.MULTILINE)
    escaped = re.sub(r"^## (.+)$", r"<h2>\1</h2>", escaped, flags=re.MULTILINE)
    escaped = re.sub(r"^# (.+)$", r"<h1>\1</h1>", escaped, flags=re.MULTILINE)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    return "<!doctype html><meta charset=utf-8><style>body{font:16px system-ui;max-width:900px;margin:32px auto;line-height:1.6}code,pre{background:#eee;padding:4px}pre{white-space:pre-wrap}</style>" + escaped.replace("\n", "<br>\n")


def export_pdf(text: str) -> bytes:
    candidates = [Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe",
                  Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Microsoft/Edge/Application/msedge.exe"]
    edge = next((path for path in candidates if path.is_file()), None)
    if not edge:
        raise RuntimeError("pdf_not_supported")
    with tempfile.TemporaryDirectory(prefix="dsh-pdf-") as directory:
        root = Path(directory)
        source = root / "conversation.html"
        target = root / "conversation.pdf"
        source.write_text(markdown_html(text), encoding="utf-8")
        # Edge's renderer sandbox can hang when stdout/stderr are pipes (seen when
        # the bridge itself is launched without a console).  The page is our
        # own escaped HTML, so render it headless without the sandbox and let
        # the output stream die with the process group.
        result = subprocess.run([str(edge), "--headless", "--disable-gpu", "--no-sandbox", "--no-pdf-header-footer",
                                 f"--user-data-dir={root / 'profile'}", f"--print-to-pdf={target}", source.as_uri()],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=60, creationflags=CREATE_NO_WINDOW)
        if result.returncode or not target.is_file() or not target.read_bytes().startswith(b"%PDF"):
            raise RuntimeError("pdf_export_failed")
        return target.read_bytes()


def tts_wav(text: str, voice: str = "", rate: int = 0) -> bytes:
    if os.name != "nt":
        raise RuntimeError("tts_not_supported")
    text = text[:4000]
    if not text.strip():
        raise ValueError("TTS text is empty")
    with tempfile.TemporaryDirectory(prefix="dsh-tts-") as directory:
        target = Path(directory) / "speech.wav"
        script = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
if ($env:DSH_TTS_VOICE) { $s.SelectVoice($env:DSH_TTS_VOICE) }
$s.Rate = [int]$env:DSH_TTS_RATE
$s.SetOutputToWaveFile($env:DSH_TTS_PATH)
$s.Speak($env:DSH_TTS_TEXT)
$s.Dispose()
$bytes = [System.IO.File]::ReadAllBytes($env:DSH_TTS_PATH)
[Console]::OpenStandardOutput().Write($bytes, 0, $bytes.Length)
"""
        environment = os.environ.copy()
        environment.update({"DSH_TTS_TEXT": text, "DSH_TTS_PATH": str(target), "DSH_TTS_VOICE": voice,
                            "DSH_TTS_RATE": str(max(-10, min(int(rate), 10)))})
        result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                                capture_output=True, timeout=60, creationflags=CREATE_NO_WINDOW, env=environment)
        if result.returncode or not result.stdout.startswith(b"RIFF"):
            raise RuntimeError(result.stderr.decode("utf-8", "replace")[-300:] or "TTS failed")
        return result.stdout


class SttSessions:
    def __init__(self, recognizer: Callable[[bytes], str]) -> None:
        self.recognizer = recognizer
        self.sessions: dict[str, dict[str, Any]] = {}
        self.lock = threading.Lock()

    @staticmethod
    def _to_pcm(audio: bytes) -> tuple[bytes, int]:
        if audio[:4] == b"RIFF" and audio[8:12] == b"WAVE":
            try:
                with wave.open(io.BytesIO(audio), "rb") as handle:
                    rate = handle.getframerate() or 16000
                    frames = handle.readframes(handle.getnframes())
                return frames, rate
            except (wave.Error, EOFError):
                pass
        return audio, 16000

    @staticmethod
    def _to_wav(chunks: list[bytes], rate: int) -> bytes:
        data = b"".join(chunks)
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(rate)
            handle.writeframes(data)
        return buffer.getvalue()

    def accept(self, session_id: str, audio: bytes, final: bool) -> dict[str, Any]:
        session_id = session_id or uuid.uuid4().hex[:12]
        if not audio and not final:
            raise ValueError("Audio chunk is empty")
        with self.lock:
            session = self.sessions.setdefault(session_id, {"rate": 0, "chunks": []})
            if audio:
                pcm, rate = self._to_pcm(audio)
                session["rate"] = session["rate"] or rate
                session["chunks"].append(pcm)
            if final:
                wav = self._to_wav(session["chunks"], session["rate"] or 16000)
                has_audio = any(session["chunks"])
                self.sessions.pop(session_id, None)
            else:
                return {"ok": True, "id": session_id, "text": "", "delta": "", "done": False}
        text = self.recognizer(wav) if final and has_audio else ""
        return {"ok": True, "id": session_id, "text": text, "delta": text, "done": True}
