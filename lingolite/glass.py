"""Disable independent compositor backplates; Qt owns every visible surface pixel."""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes as w


def apply_backdrop(hwnd: int, dark: bool, transparency=35) -> str:
    if sys.platform != "win32":
        return "tinted"
    try:
        dwm = ctypes.WinDLL("dwmapi")
        dwm.DwmSetWindowAttribute.argtypes = [w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD]
        dwm.DwmSetWindowAttribute.restype = ctypes.c_long
        class Margins(ctypes.Structure):
            _fields_ = [("left", ctypes.c_int), ("right", ctypes.c_int),
                        ("top", ctypes.c_int), ("bottom", ctypes.c_int)]
        dwm.DwmExtendFrameIntoClientArea.argtypes = [w.HWND, ctypes.POINTER(Margins)]
        # Full-window Acrylic owns an independent (smaller-radius) rectangle.
        # It shows through outside Qt's rounded path, even when its border is off.
        dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(Margins(0, 0, 0, 0)))
        # DWMWA_BORDER_COLOR = DWMWA_COLOR_NONE: suppress the system's dark rim.
        border = w.DWORD(0xFFFFFFFE)
        dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(border), ctypes.sizeof(border))
        for attribute, value in ((20, int(dark)), (33, 1), (38, 1)):
            data = ctypes.c_int(value)
            result = dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(data), ctypes.sizeof(data))
        # A native region does NOT reliably clip Accent Acrylic. Explicitly turn
        # it off too, including when reusing an HWND from an earlier material.
        class AccentPolicy(ctypes.Structure):
            _fields_ = [("state", ctypes.c_int), ("flags", ctypes.c_int),
                        ("gradient", w.DWORD), ("animation", ctypes.c_int)]
        class CompositionData(ctypes.Structure):
            _fields_ = [("attribute", ctypes.c_int), ("data", ctypes.c_void_p), ("size", ctypes.c_size_t)]
        user = ctypes.WinDLL("user32", use_last_error=True)
        user.SetWindowCompositionAttribute.argtypes = [w.HWND, ctypes.POINTER(CompositionData)]
        user.SetWindowCompositionAttribute.restype = w.BOOL
        policy = AccentPolicy(0, 0, 0, 0)
        data = CompositionData(19, ctypes.cast(ctypes.pointer(policy), ctypes.c_void_p), ctypes.sizeof(policy))
        user.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))
    except (AttributeError, OSError):
        pass
    return "translucent"

