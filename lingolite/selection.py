"""Event-driven selection gestures. Hooks only enqueue tiny events, never read text.

UIA extraction happens after release on a background worker. Automatic mode never
simulates copying. No keyboard stream or clipboard history is monitored.
"""
from __future__ import annotations

import ctypes
import math
import os
import sys
import time
from ctypes import wintypes as w

from PySide6.QtCore import QObject, Signal
from .languages import is_supported_selection


def is_english_selection(text: str) -> bool:
    letters = [character for character in text if character.isalpha()]
    return bool(letters) and sum(character.isascii() for character in letters) / len(letters) >= 0.6


class GestureState:
    def __init__(self):
        self.down = None
        self.previous_click = None

    def press(self, x, y, when):
        self.down = (x, y, when)

    def release(self, x, y, when):
        if self.down is None:
            return False
        sx, sy, started = self.down
        self.down = None
        dragged = math.hypot(x-sx, y-sy) >= 4
        double = bool(self.previous_click and when-self.previous_click[2] <= 0.5 and
                      math.hypot(x-self.previous_click[0], y-self.previous_click[1]) <= 5)
        self.previous_click = (x, y, when)
        return (dragged or double) and when-started < 15


class SelectionIntent:
    """A late accessibility notification must not erase a mouse-selection intent."""
    def __init__(self):
        self.serial = 0
        self.point = self.target = None
        self.gesture_at = float("-inf")
        self.retry_available = False

    def cancel(self):
        self.serial += 1
        self.point = self.target = None
        self.retry_available = False

    def gesture(self, point, target, now=None):
        self.serial += 1
        self.point, self.target = point, target
        self.gesture_at = time.monotonic() if now is None else now
        self.retry_available = True

    def accessibility(self, target, now=None):
        now = time.monotonic() if now is None else now
        if self.point is not None and self.target == target and now - self.gesture_at < 1.5:
            return False
        self.cancel()
        self.target = target
        self.retry_available = True
        return True

    def retry_empty(self, serial):
        if serial != self.serial or not self.retry_available:
            return False
        self.retry_available = False
        return True


class SelectionMonitor(QObject):
    selected = Signal(int, int)
    clicked_outside = Signal()
    clicked_inside = Signal()
    accessibility_selection = Signal()

    def __init__(self):
        super().__init__()
        self.enabled = True
        self.gesture = GestureState()
        self.mouse_hook = self.accessibility_hook = None
        self.user = None

    def start(self):
        if sys.platform != "win32":
            return
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        user = self.user
        user.GetForegroundWindow.restype = w.HWND
        user.GetAncestor.argtypes = [w.HWND, w.UINT]
        user.GetAncestor.restype = w.HWND
        user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
        user.WindowFromPoint.argtypes = [w.POINT]
        user.WindowFromPoint.restype = w.HWND
        self._hook_proc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, w.WPARAM, w.LPARAM)
        user.SetWindowsHookExW.argtypes = [ctypes.c_int, self._hook_proc_type, w.HINSTANCE, w.DWORD]
        user.SetWindowsHookExW.restype = w.HANDLE
        user.CallNextHookEx.argtypes = [w.HANDLE, ctypes.c_int, w.WPARAM, w.LPARAM]
        user.CallNextHookEx.restype = ctypes.c_ssize_t
        user.UnhookWindowsHookEx.argtypes = [w.HANDLE]

        class MouseData(ctypes.Structure):
            _fields_ = [("point", w.POINT), ("mouseData", w.DWORD), ("flags", w.DWORD),
                        ("time", w.DWORD), ("extra", ctypes.c_size_t)]

        def callback(code, message, data):
            try:
                if code >= 0 and message in (0x0201, 0x0202):
                    event = ctypes.cast(data, ctypes.POINTER(MouseData)).contents
                    x, y = event.point.x, event.point.y
                    hwnd = user.WindowFromPoint(event.point)
                    if not self._own_window(hwnd):
                        if message == 0x0201:
                            self.gesture.press(x, y, time.monotonic())
                            self.clicked_outside.emit()
                        elif self.gesture.release(x, y, time.monotonic()) and self.enabled:
                            self.selected.emit(x, y)
                    elif message == 0x0201:
                        self.gesture.down = self.gesture.previous_click = None
                        self.clicked_inside.emit()
                    elif message == 0x0202:
                        self.gesture.down = None
            except Exception:
                # A hook must always promptly pass input on to Windows.
                pass
            return user.CallNextHookEx(None, code, message, data)

        self._mouse_callback = self._hook_proc_type(callback)
        self.mouse_hook = user.SetWindowsHookExW(14, self._mouse_callback, None, 0)
        if not self.mouse_hook:
            raise OSError("自动划词监听未启动，仍可使用全局快捷键。")
        self._event_proc_type = ctypes.WINFUNCTYPE(None, w.HANDLE, w.DWORD, w.HWND,
                                                   w.LONG, w.LONG, w.DWORD, w.DWORD)

        def selection_changed(hook, event, hwnd, object_id, child, thread_id, stamp):
            if self.enabled and hwnd and not self._own_window(hwnd) and user.GetAncestor(hwnd, 2) == user.GetForegroundWindow():
                self.accessibility_selection.emit()

        self._event_callback = self._event_proc_type(selection_changed)
        user.SetWinEventHook.argtypes = [w.DWORD, w.DWORD, w.HMODULE, self._event_proc_type,
                                        w.DWORD, w.DWORD, w.DWORD]
        user.SetWinEventHook.restype = w.HANDLE
        user.UnhookWinEvent.argtypes = [w.HANDLE]
        # EVENT_OBJECT_TEXTSELECTIONCHANGED; out-of-context, skip our process.
        self.accessibility_hook = user.SetWinEventHook(0x8014, 0x8014, None, self._event_callback, 0, 0, 2)

    def _own_window(self, hwnd):
        process_id = w.DWORD()
        self.user.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
        return process_id.value == os.getpid()

    def stop(self):
        if self.user:
            if self.mouse_hook:
                self.user.UnhookWindowsHookEx(self.mouse_hook)
                self.mouse_hook = None
            if self.accessibility_hook:
                self.user.UnhookWinEvent(self.accessibility_hook)
                self.accessibility_hook = None
