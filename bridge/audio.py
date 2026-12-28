# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile


CREATE_NO_WINDOW = 0x08000000


def capture_wav(milliseconds: int = 1000) -> bytes:
    if os.name != "nt":
        raise RuntimeError("audio_not_supported")
    milliseconds = max(100, min(int(milliseconds), 5000))
    with tempfile.TemporaryDirectory(prefix="dsh-audio-") as directory:
        target = Path(directory) / "capture.wav"
        script = r"""
Add-Type -Namespace Win32 -Name Mci -MemberDefinition '[DllImport("winmm.dll", CharSet=CharSet.Unicode)] public static extern int mciSendString(string command, System.Text.StringBuilder returnString, int returnLength, System.IntPtr hwndCallback);'
$path = $env:DSH_AUDIO_PATH
function Mci($command) { $code = [Win32.Mci]::mciSendString($command, $null, 0, [System.IntPtr]::Zero); if ($code -ne 0) { throw "MCI $command failed: $code" } }
Mci 'open new type waveaudio alias dshAudio'
try {
    Mci 'set dshAudio time format ms'
    Mci 'record dshAudio'
    Start-Sleep -Milliseconds $env:DSH_AUDIO_MS
    Mci 'stop dshAudio'
    Mci "save dshAudio `"$path`""
} finally { Mci 'close dshAudio' }
$bytes = [System.IO.File]::ReadAllBytes($path)
[Console]::OpenStandardOutput().Write($bytes, 0, $bytes.Length)
"""
        environment = os.environ.copy()
        environment.update({"DSH_AUDIO_MS": str(milliseconds), "DSH_AUDIO_PATH": str(target)})
        result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                                capture_output=True, timeout=milliseconds / 1000 + 10, creationflags=CREATE_NO_WINDOW,
                                env=environment)
        if result.returncode or not result.stdout.startswith(b"RIFF"):
            raise RuntimeError(result.stderr.decode("utf-8", "replace")[-500:] or "Audio capture failed")
        return result.stdout
