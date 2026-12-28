# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import threading


class TrayIcon:
    def __init__(self, url: str) -> None:
        self.url = url
        self.running = False
        self.thread: threading.Thread | None = None

    def start(self) -> None:
        if os.name != "nt" or self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._run, name="tray", daemon=True)
        self.thread.start()

    def _run(self) -> None:
        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32
        user32.DefWindowProcW.restype = ctypes.c_longlong
        user32.DefWindowProcW.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
        user32.CreateWindowExW.restype = ctypes.c_void_p
        user32.PostMessageW.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
        callback_type = ctypes.WINFUNCTYPE(ctypes.c_longlong, wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t)
        def window_proc(hwnd, message, wparam, lparam):
            if message == 0x0401:
                point = wintypes.POINT()
                user32.GetCursorPos(ctypes.byref(point))
                menu = user32.CreatePopupMenu()
                user32.AppendMenuW(menu, 0, 1001, "Open pairing")
                user32.AppendMenuW(menu, 0, 1002, "Exit")
                user32.SetForegroundWindow(hwnd)
                user32.TrackPopupMenu(menu, 0, point.x, point.y, 0, hwnd, None)
                user32.DestroyMenu(menu)
                return 0
            if message == 0x0010:
                user32.PostQuitMessage(0)
                return 0
            if message == 0x0111:
                if wparam == 1001:
                    user32.ShellExecuteW(hwnd, "open", self.url, None, None, 1)
                elif wparam == 1002:
                    user32.DestroyWindow(hwnd)
                return 0
            return user32.DefWindowProcW(hwnd, message, wparam, lparam)
        callback = callback_type(window_proc)
        class_name = "DSHRemoteTray"
        wndclass = type("WNDCLASS", (ctypes.Structure,), {"_fields_": [
            ("style", wintypes.UINT), ("proc", callback_type), ("classExtra", ctypes.c_int), ("windowExtra", ctypes.c_int),
            ("instance", wintypes.HINSTANCE), ("icon", wintypes.HICON), ("cursor", wintypes.HANDLE),
            ("background", wintypes.HBRUSH), ("menu", wintypes.LPCWSTR), ("className", wintypes.LPCWSTR),
        ]})()
        wndclass.proc = callback
        wndclass.className = class_name
        user32.RegisterClassW(ctypes.byref(wndclass))
        hwnd = user32.CreateWindowExW(0, class_name, "DSH Remote", 0, 0, 0, 0, 0, None, None, None, None)
        icon_type = type("NOTIFYICONDATA", (ctypes.Structure,), {"_fields_": [
            ("size", wintypes.DWORD), ("hwnd", wintypes.HWND), ("id", wintypes.UINT), ("flags", wintypes.UINT),
            ("callback", wintypes.UINT), ("icon", wintypes.HICON), ("tip", wintypes.WCHAR * 128),
            ("state", wintypes.DWORD), ("stateMask", wintypes.DWORD), ("info", wintypes.WCHAR * 256),
            ("timeout", wintypes.UINT), ("infoTitle", wintypes.WCHAR * 64), ("infoFlags", wintypes.DWORD),
            ("guid", ctypes.c_byte * 16), ("balloonIcon", wintypes.HICON),
        ]})()
        icon_type.size = ctypes.sizeof(icon_type)
        icon_type.hwnd = hwnd
        icon_type.id = 1
        icon_type.flags = 1 | 2 | 4
        icon_type.callback = 0x0401
        icon_type.icon = user32.LoadIconW(None, 32512)
        icon_type.tip = "DSH Remote"
        shell32.Shell_NotifyIconW(1, ctypes.byref(icon_type))
        self.hwnd = hwnd
        self.icon = icon_type
        message = wintypes.MSG()
        while self.running and user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))
        shell32.Shell_NotifyIconW(2, ctypes.byref(icon_type))
        self.running = False

    def stop(self) -> None:
        self.running = False
        if os.name == "nt" and hasattr(self, "hwnd"):
            ctypes.windll.user32.PostMessageW(self.hwnd, 0x0010, 0, 0)
        if self.thread:
            self.thread.join(timeout=2)
            self.thread = None
