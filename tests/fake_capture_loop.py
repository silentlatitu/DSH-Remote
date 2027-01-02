# SPDX-License-Identifier: Apache-2.0
"""Fake ``capture-loop`` child used by tests/test_screenudp.py.

It reads the same control lines as the native loop (``fps N``, ``quit``) and
writes ``u32 little-endian length + JPEG`` records to stdout at the requested
cadence. Frames carry an eight digit sequence number between the JPEG SOI and
EOI markers so tests can tell frames apart.
"""
from __future__ import annotations

import os
import struct
import sys
import threading
import time


def main() -> int:
    args = sys.argv[1:]

    def option(name: str, default: str | None = None) -> str | None:
        return args[args.index(name) + 1] if name in args else default

    fps = float(option("--fps", "60") or 60)
    state = option("--state")
    lock = threading.Lock()
    stop = threading.Event()

    def record(name: str, text: str) -> None:
        if not state:
            return
        try:
            with open(os.path.join(state, name), "w", encoding="utf-8") as handle:
                handle.write(text)
        except OSError:
            pass

    def control() -> None:
        nonlocal fps
        try:
            for line in sys.stdin:
                line = line.strip()
                if line == "quit":
                    break
                if line.startswith("fps "):
                    try:
                        value = float(line.split()[1])
                    except (IndexError, ValueError):
                        continue
                    with lock:
                        fps = max(1.0, min(value, 240.0))
                    record("fps.txt", str(fps))
        except (OSError, ValueError):
            pass
        stop.set()
        record("closed.txt", "1")

    threading.Thread(target=control, name="fake-capture-stdin", daemon=True).start()
    output = sys.stdout.buffer
    sequence = 0
    next_due = time.monotonic()
    while not stop.is_set():
        sequence += 1
        body = b"\xff\xd8" + (f"{sequence:08d}").encode("ascii") + b"\xff\xd9"
        try:
            output.write(struct.pack("<I", len(body)))
            output.write(body)
            output.flush()
        except (OSError, ValueError):
            break
        with lock:
            period = 1.0 / fps
        next_due += period
        wait = next_due - time.monotonic()
        if wait > 0:
            stop.wait(wait)
        else:
            next_due = time.monotonic()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
