# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import threading
import time


class Clipboard:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        if os.name == "nt":
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            user32.GetClipboardData.restype = ctypes.c_void_p
            user32.SetClipboardData.restype = ctypes.c_void_p
            user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
            kernel32.GlobalAlloc.restype = ctypes.c_void_p
            kernel32.GlobalAlloc.argtypes = [wintypes.DWORD, ctypes.c_size_t]
            kernel32.GlobalLock.restype = ctypes.c_void_p
            kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
            kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
            kernel32.GlobalFree.restype = ctypes.c_void_p
            kernel32.GlobalFree.argtypes = [ctypes.c_void_p]

    def get(self) -> str:
        if os.name != "nt":
            raise RuntimeError("clipboard_not_supported")
        with self.lock:
            self._open()
            try:
                handle = ctypes.windll.user32.GetClipboardData(13)
                if not handle:
                    return ""
                pointer = ctypes.windll.kernel32.GlobalLock(handle)
                if not pointer:
                    raise RuntimeError("clipboard_lock_failed")
                try:
                    return ctypes.wstring_at(pointer)
                finally:
                    ctypes.windll.kernel32.GlobalUnlock(handle)
            finally:
                ctypes.windll.user32.CloseClipboard()

    def set(self, text: str) -> None:
        if os.name != "nt":
            raise RuntimeError("clipboard_not_supported")
        raw = (text + "\0").encode("utf-16-le")
        with self.lock:
            self._open()
            try:
                ctypes.windll.user32.EmptyClipboard()
                memory = ctypes.windll.kernel32.GlobalAlloc(0x2002, len(raw))
                if not memory:
                    raise RuntimeError("clipboard_alloc_failed")
                pointer = ctypes.windll.kernel32.GlobalLock(memory)
                if not pointer:
                    ctypes.windll.kernel32.GlobalFree(memory)
                    raise RuntimeError("clipboard_lock_failed")
                ctypes.memmove(pointer, raw, len(raw))
                ctypes.windll.kernel32.GlobalUnlock(memory)
                if not ctypes.windll.user32.SetClipboardData(13, memory):
                    ctypes.windll.kernel32.GlobalFree(memory)
                    raise RuntimeError("clipboard_set_failed")
            finally:
                ctypes.windll.user32.CloseClipboard()

    @staticmethod
    def _open() -> None:
        for attempt in range(10):
            if ctypes.windll.user32.OpenClipboard(None):
                return
            time.sleep(.02 * (attempt + 1))
        raise RuntimeError("clipboard_busy")
