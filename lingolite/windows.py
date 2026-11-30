"""Windows APIs isolated from dictionary and learning code.

Clipboard capture deliberately refuses formats we cannot safely round-trip.
It never empties the clipboard merely to detect whether Ctrl+C worked.
"""
from __future__ import annotations

import ctypes
from pathlib import PureWindowsPath
import queue
import re
import sys
import threading
import time
from ctypes import wintypes as w
from typing import Callable, Protocol

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QTimer

_uia_types_lock = threading.Lock()


def _uia_types(client):
    with _uia_types_lock:
        client.gen_dir = None
        return client.GetModule("UIAutomationCore.dll")


def prewarm_accessibility():
    """Prepare COM wrappers in memory, without inspecting any window or text."""
    # Initialize the COM package on the owner thread. Importing it first on the
    # worker makes its process-wide shutdown hooks belong to the wrong apartment.
    try:
        import comtypes
        import comtypes.client
    except Exception:
        return
    def warm():
        try:
            comtypes.CoInitialize()
            try:
                _uia_types(comtypes.client)
            finally:
                comtypes.CoUninitialize()
        except Exception:
            pass
    threading.Thread(target=warm, daemon=True, name="uia-types").start()


class SelectionCapture(Protocol):
    def capture(self, callback: Callable[[str, str], None]) -> None: ...


def parse_hotkey(value: str) -> tuple[int, int]:
    parts = [p.strip().upper() for p in value.split("+")]
    modifiers = {"ALT": 1, "CTRL": 2, "SHIFT": 4, "WIN": 8}
    if len(parts) < 2 or len(set(parts)) != len(parts):
        raise ValueError("快捷键格式示例：Ctrl+Alt+E。")
    if any(p not in modifiers for p in parts[:-1]):
        raise ValueError("修饰键仅支持 Ctrl、Alt、Shift、Win。")
    key = parts[-1]
    if len(key) == 1 and key in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789":
        vk = ord(key)
    elif key.startswith("F") and key[1:].isdigit() and 1 <= int(key[1:]) <= 11:
        vk = 0x70 + int(key[1:]) - 1
    else:
        raise ValueError("主键支持字母、数字或 F1–F11。")
    return sum(modifiers[p] for p in parts[:-1]) | 0x4000, vk


def _user32():
    if sys.platform != "win32":
        raise OSError("全局快捷键和选区捕获仅支持 Windows；仍可手动输入。")
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetForegroundWindow.restype = w.HWND
    user.OpenClipboard.argtypes = [w.HWND]
    user.GetClipboardData.argtypes = [w.UINT]
    user.GetClipboardData.restype = w.HANDLE
    user.SetClipboardData.argtypes = [w.UINT, w.HANDLE]
    user.SetClipboardData.restype = w.HANDLE
    user.EnumClipboardFormats.argtypes = [w.UINT]
    user.EnumClipboardFormats.restype = w.UINT
    user.GetClipboardSequenceNumber.restype = w.DWORD
    user.RegisterHotKey.argtypes = [w.HWND, ctypes.c_int, w.UINT, w.UINT]
    user.UnregisterHotKey.argtypes = [w.HWND, ctypes.c_int]
    user.GetClipboardFormatNameW.argtypes = [w.UINT, w.LPWSTR, ctypes.c_int]
    user.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user.GetAsyncKeyState.restype = ctypes.c_short
    return user


class NativeHotkey(QAbstractNativeEventFilter):
    def __init__(self, app, callback: Callable[[], None]):
        super().__init__()
        self.app, self.callback = app, callback
        self.user = _user32()
        self.hotkey_id = None
        app.installNativeEventFilter(self)

    def configure(self, value: str) -> None:
        mods, vk = parse_hotkey(value)
        new_id = 0x5142 if self.hotkey_id != 0x5142 else 0x5143
        if not self.user.RegisterHotKey(None, new_id, mods, vk):
            raise ValueError("快捷键已被占用或系统拒绝注册，请换一个组合。")
        if self.hotkey_id is not None:
            self.user.UnregisterHotKey(None, self.hotkey_id)
        self.hotkey_id = new_id

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = w.MSG.from_address(int(message))
            if msg.message == 0x0312 and msg.wParam == self.hotkey_id:
                QTimer.singleShot(0, self.callback)
                return True, 0
        return False, 0

    def close(self):
        if self.hotkey_id is not None:
            self.user.UnregisterHotKey(None, self.hotkey_id)
            self.hotkey_id = None
        self.app.removeNativeEventFilter(self)


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", w.WORD), ("wScan", w.WORD), ("dwFlags", w.DWORD),
                ("time", w.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("mouseData", w.DWORD),
                ("dwFlags", w.DWORD), ("time", w.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("value",)
    _fields_ = [("type", w.DWORD), ("value", INPUTUNION)]


class ClipboardAPI:
    MAX_BYTES = 16 * 1024 * 1024
    # Only documented HGLOBAL formats. Other handles/owner-display/OLE are refused.
    SAFE_STANDARD = {1, 7, 8, 13, 15, 16, 17}
    SAFE_REGISTERED = {"HTML Format", "Rich Text Format", "PNG",
                       "ExcludeClipboardContentFromMonitorProcessing",
                       "CanIncludeInClipboardHistory", "CanUploadToCloudClipboard"}
    SAFE_IMAGE_REGISTERED = {"image/png", "image/bmp", "image/jpeg", "image/jpg", "image/pbm", "image/pgm",
                             "image/ppm", "image/webp", "image/xbm", "image/xpm",
                             "application/x-capturer-status", "WeChatScreenshotFormat"}
    # These are OLE bookkeeping/pointers, not transferable user payload. Never
    # restore them as opaque memory or retain a live clipboard proxy as backup.
    OLE_BOOKKEEPING = {"DataObject", "Ole Private Data"}

    class NativeData:
        def __init__(self, handle, close):
            self.handle, self.release = handle, close

        def close(self):
            if self.handle:
                self.release(self.handle)
                self.handle = None

    def __init__(self, hwnd: int):
        self.hwnd, self.user = hwnd, _user32()
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel.GlobalLock.argtypes = [w.HGLOBAL]
        self.kernel.GlobalLock.restype = ctypes.c_void_p
        self.kernel.GlobalUnlock.argtypes = [w.HGLOBAL]
        self.kernel.GlobalSize.argtypes = [w.HGLOBAL]
        self.kernel.GlobalSize.restype = ctypes.c_size_t
        self.kernel.GlobalAlloc.argtypes = [w.UINT, ctypes.c_size_t]
        self.kernel.GlobalAlloc.restype = w.HGLOBAL
        self.kernel.GlobalFree.argtypes = [w.HGLOBAL]
        self.user.SendInput.argtypes = [w.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
        self.user.CopyImage.argtypes = [w.HANDLE, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT]
        self.user.CopyImage.restype = w.HANDLE
        self.gdi = ctypes.WinDLL("gdi32", use_last_error=True)
        self.gdi.DeleteObject.argtypes = [w.HANDLE]
        self.gdi.CopyEnhMetaFileW.argtypes = [w.HANDLE, w.LPCWSTR]
        self.gdi.CopyEnhMetaFileW.restype = w.HANDLE
        self.gdi.DeleteEnhMetaFile.argtypes = [w.HANDLE]

    def sequence(self) -> int:
        return self.user.GetClipboardSequenceNumber()

    def foreground(self):
        return self.user.GetForegroundWindow()

    def _open(self):
        if not self.user.OpenClipboard(self.hwnd):
            raise OSError("剪贴板正忙，请稍后重试或手动输入。")

    def _read(self, fmt: int) -> bytes:
        handle = self.user.GetClipboardData(fmt)
        size = self.kernel.GlobalSize(handle) if handle else 0
        if not handle or not size or size > self.MAX_BYTES:
            raise OSError("无法安全保留当前剪贴板内容，请使用手动输入。")
        pointer = self.kernel.GlobalLock(handle)
        if not pointer:
            raise OSError("无法读取剪贴板，请使用手动输入。")
        try:
            return ctypes.string_at(pointer, size)
        finally:
            self.kernel.GlobalUnlock(handle)

    def snapshot(self) -> list[tuple[int, bytes]]:
        self._open()
        formats = []
        native_formats = []
        names = {}
        try:
            self.snapshot_sequence = self.sequence()
            current = 0
            while current := self.user.EnumClipboardFormats(current):
                native_formats.append(current)
                if current not in self.SAFE_STANDARD | {2, 14}:
                    name = ctypes.create_unicode_buffer(256)
                    self.user.GetClipboardFormatNameW(current, name, 256)
                    names[current] = name.value
            for current in native_formats:
                if names.get(current) in self.OLE_BOOKKEEPING:
                    continue
                # Windows synthesizes HBITMAP from DIB/DIBV5. Restoring both a
                # copied GDI handle and its DIB can invalidate the synthesized
                # handle; retain the independent lossless DIB bytes instead.
                if current == 2 and any(fmt in native_formats for fmt in (8, 17)):
                    continue
                if current in (2, 14):  # HBITMAP / HENHMETAFILE are not HGLOBAL.
                    original = self.user.GetClipboardData(current)
                    copied = self.user.CopyImage(original, 0, 0, 0, 0x2000) if current == 2 else self.gdi.CopyEnhMetaFileW(original, None)
                    if not copied:
                        raise OSError("无法保留剪贴板图片，已跳过兼容取词。")
                    formats.append((current, self.NativeData(copied, self.gdi.DeleteObject if current == 2 else self.gdi.DeleteEnhMetaFile)))
                    continue
                if current not in self.SAFE_STANDARD:
                    if names[current] not in self.SAFE_REGISTERED | self.SAFE_IMAGE_REGISTERED and not names[current].casefold().startswith("image/"):
                        raise OSError("当前剪贴板含特殊格式，已保留原内容。请手动粘贴或输入。")
                formats.append((current, self._read(current)))
            if native_formats and not formats:
                raise OSError("当前剪贴板没有可安全保留的数据，请手动输入。")
            return formats
        except Exception:
            self.release_snapshot(formats)
            raise
        finally:
            self.user.CloseClipboard()

    def release_snapshot(self, snapshot):
        for _, data in snapshot:
            if isinstance(data, self.NativeData):
                data.close()

    def text(self) -> str:
        self._open()
        try:
            if not self.user.IsClipboardFormatAvailable(13):
                return ""
            return self._read(13).decode("utf-16-le", errors="replace").split("\0", 1)[0]
        finally:
            self.user.CloseClipboard()

    def restore(self, snapshot: list[tuple[int, bytes]], expected_sequence: int) -> bool:
        allocated = []
        try:
            # Allocate before clearing, so allocation failure cannot destroy clipboard data.
            for fmt, data in snapshot:
                if isinstance(data, self.NativeData):
                    allocated.append([fmt, data.handle, data])
                    continue
                handle = self.kernel.GlobalAlloc(0x0002, len(data))
                if not handle:
                    raise OSError("无法分配剪贴板恢复内存。")
                allocated.append([fmt, handle, None])
                pointer = self.kernel.GlobalLock(handle)
                if not pointer:
                    raise OSError("无法锁定剪贴板恢复内存。")
                ctypes.memmove(pointer, data, len(data))
                self.kernel.GlobalUnlock(handle)
            self._open()
            try:
                if self.sequence() != expected_sequence:
                    return False  # Never overwrite a more recent user copy.
                if not self.user.EmptyClipboard():
                    raise OSError("剪贴板恢复失败。")
                for item in allocated:
                    if not self.user.SetClipboardData(item[0], item[1]):
                        raise OSError("部分剪贴板格式未能恢复。")
                    if item[2] is not None:
                        item[2].handle = None
                    item[1] = None  # Ownership transferred to Windows.
                return True
            finally:
                self.user.CloseClipboard()
        finally:
            for _, handle, native in allocated:
                if handle:
                    native.close() if native is not None else self.kernel.GlobalFree(handle)

    def modifiers_down(self) -> bool:
        return any(self.user.GetAsyncKeyState(key) & 0x8000 for key in (0x10, 0x11, 0x12, 0x5B, 0x5C))

    def control_only_down(self) -> bool:
        return bool(self.user.GetAsyncKeyState(0x11) & 0x8000) and not any(
            self.user.GetAsyncKeyState(key) & 0x8000 for key in (0x10, 0x12, 0x5B, 0x5C))

    def is_pdf_canvas(self, point, target):
        """Fast route only for an actual Sumatra drawing surface, never its edits/dialogs."""
        class GuiInfo(ctypes.Structure):
            _fields_ = [("size", w.DWORD), ("flags", w.DWORD), ("active", w.HWND), ("focus", w.HWND),
                        ("capture", w.HWND), ("menu", w.HWND), ("move", w.HWND), ("caret", w.HWND), ("rect", w.RECT)]
        user = self.user
        user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
        user.GetGUIThreadInfo.argtypes = [w.DWORD, ctypes.POINTER(GuiInfo)]
        user.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
        user.WindowFromPoint.argtypes = [w.POINT]
        user.WindowFromPoint.restype = w.HWND
        user.GetAncestor.argtypes = [w.HWND, w.UINT]
        user.GetAncestor.restype = w.HWND
        info = GuiInfo()
        info.size = ctypes.sizeof(info)
        thread = user.GetWindowThreadProcessId(target, None)
        if not user.GetGUIThreadInfo(thread, ctypes.byref(info)) or info.flags & 0x1E:
            return False
        hit = user.WindowFromPoint(w.POINT(*point))
        for index, hwnd in enumerate((hit, info.focus)):
            name = ctypes.create_unicode_buffer(128)
            if not hwnd or user.GetAncestor(hwnd, 2) != target:
                return False
            user.GetClassNameW(hwnd, name, 128)
            allowed = {"SUMATRA_PDF_CANVAS"} if index == 0 else {"SUMATRA_PDF_CANVAS", "SUMATRA_PDF_FRAME"}
            if name.value not in allowed:
                return False
        return True

    def copy(self):
        # Ctrl may still be physically held after Ctrl+drag in a PDF. Do not
        # release that key on the user's behalf or delay capture until key-up.
        keys = ((0x43, 0), (0x43, 2)) if self.user.GetAsyncKeyState(0x11) & 0x8000 else ((0x11, 0), (0x43, 0), (0x43, 2), (0x11, 2))
        events = (INPUT * len(keys))()
        for event, (key, flags) in zip(events, keys):
            event.type = 1
            event.ki = KEYBDINPUT(key, 0, flags, 0, 0)
        if self.user.SendInput(len(keys), events, ctypes.sizeof(INPUT)) != len(keys):
            raise OSError("目标应用拒绝模拟复制，请手动输入。")


class WindowsSelectionCapture(QObject):
    def __init__(self, api: ClipboardAPI):
        super().__init__()
        self.api = api
        self.busy = False
        self.timer = QTimer(self)
        self.timer.setInterval(10)
        self.timer.timeout.connect(self._tick)
        self.snapshot = []

    def capture(self, callback: Callable[[str, str], None], allow_control=False) -> None:
        if self.busy:
            return
        self.callback = callback
        self.allow_control = allow_control
        self.busy = True
        self.stage = "release"
        self.started = time.monotonic()
        self.target = self.api.foreground()
        self.timer.start()

    def _finish(self, text="", error=""):
        self.timer.stop()
        if hasattr(self.api, "release_snapshot"):
            self.api.release_snapshot(self.snapshot)
        self.snapshot = []
        self.busy = False
        self.callback(text, error)

    def _tick(self):
        if not self.busy:
            return
        try:
            if self.stage == "release":
                if self.api.modifiers_down() and not (self.allow_control and getattr(self.api, "control_only_down", lambda: False)()):
                    if time.monotonic() - self.started > 1.5:
                        self._finish(error="请松开快捷键后重试，或手动输入。")
                    return
                if self.api.foreground() != self.target:
                    self._finish(error="前台窗口已改变，请重新选词或手动输入。")
                    return
                self.snapshot = self.api.snapshot()
                if hasattr(self.api, "snapshot_sequence") and self.api.snapshot_sequence != self.api.sequence():
                    self._finish(error="剪贴板已更新，请重新选词。")
                    return
                self.before = self.api.sequence()
                self.api.copy()
                self.stage = "copy"
                self.started = time.monotonic()
            elif self.api.sequence() != self.before:
                after = self.api.sequence()
                if self.api.foreground() != self.target:
                    try:
                        self.api.restore(self.snapshot, after)
                    finally:
                        self._finish(error="前台窗口已改变，请重新选词。")
                    return
                text = self.api.text().strip()
                try:
                    restored = self.api.restore(self.snapshot, after)
                    note = "" if restored else "剪贴板已有新内容，未覆盖它。"
                except OSError:
                    note = "已读取选区，但原剪贴板未能完整恢复。"
                self._finish(text if len(text) <= 1800 else "",
                             note if text and len(text) <= 1800 else "选区过长，请缩小到一个词、短语或句子。")
            elif time.monotonic() - self.started > 0.9:
                self._finish(error="未能取得新选区；目标应用可能不支持复制。请手动粘贴或输入。")
        except OSError as error:
            self._finish(error=str(error))


class ManualSelectionCapture:
    def capture(self, callback):
        callback("", "此平台暂不支持选区捕获，请手动输入。")


def normalize_document_selection(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.translate(str.maketrans({"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"}))
    text = re.sub("\u00ad[ \t]*\n[ \t]*", "", text).replace("\u00ad", "")
    text = re.sub(r"(?<=[A-Za-z])-\n[ \t]*(?=[A-Za-z])", "-", text)
    return "\n\n".join(" ".join(part.split()) for part in re.split(r"\n[ \t]*\n", text)).strip()


DOCUMENT_APPS = frozenset({"winword.exe", "wps.exe", "wpspdf.exe", "acrord32.exe", "acrobat.exe",
    "foxitreader.exe", "foxitpdfreader.exe", "sumatrapdf.exe", "pdfxedit.exe", "msedge.exe", "chrome.exe", "firefox.exe"})


def is_document_process(name):
    name = name.casefold()
    return name in DOCUMENT_APPS or bool(re.fullmatch(r"sumatrapdf-\d+(?:\.\d+)*(?:-(?:32|64))?\.exe", name))


def is_sumatra_process(name):
    return name.casefold() == "sumatrapdf.exe" or bool(re.fullmatch(r"sumatrapdf-\d+(?:\.\d+)*(?:-(?:32|64))?\.exe", name, re.I))


def foreground_process_name(hwnd=None):
    if sys.platform != "win32":
        return ""
    user = _user32()
    user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    process_id = w.DWORD()
    user.GetWindowThreadProcessId(hwnd or user.GetForegroundWindow(), ctypes.byref(process_id))
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    kernel.OpenProcess.restype = w.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, process_id.value)
    if not handle:
        return ""
    try:
        buffer, size = ctypes.create_unicode_buffer(32768), w.DWORD(32768)
        if kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return PureWindowsPath(buffer.value).name.casefold()
        return ""
    finally:
        kernel.CloseHandle(handle)


def _word_selected_text(application, foreground, root_window):
    """Never use Document.Content or a caret's following character."""
    if root_window(int(application.ActiveWindow.Hwnd)) != root_window(foreground):
        return "", "missing"
    selected = application.Selection
    length = int(selected.End) - int(selected.Start)
    if length <= 0:
        return "", "empty"
    if length > 1800:
        return "", "long"
    text = selected.Text.replace("\r\x07", "\n").replace("\r", "\n").strip()
    return (text, "ok") if text else ("", "empty")


def read_word_selection():
    """Attach only to an already running foreground Word, without starting or modifying Office."""
    user = _user32()
    foreground = user.GetForegroundWindow()
    if foreground_process_name(foreground) != "winword.exe":
        return "", "missing"
    try:
        import comtypes.client
        user.GetAncestor.argtypes = [w.HWND, w.UINT]
        user.GetAncestor.restype = w.HWND
        word = comtypes.client.GetActiveObject("Word.Application", dynamic=True)
        return _word_selected_text(word, foreground, lambda hwnd: user.GetAncestor(hwnd, 2))
    except Exception:
        return "", "missing"


def read_accessible_selection(point: tuple[int, int] | None = None) -> tuple[str, str]:
    """Read only TextPattern's selected range, never document text or passwords.

    All COM pointers remain in this worker thread. Unsupported controls return
    missing, enabling the conservative clipboard fallback.
    """
    try:
        import comtypes
        import comtypes.client
    except (ImportError, OSError):
        return "", "missing"
    comtypes.CoInitialize()
    automation = element = pattern = ranges = text_range = None
    try:
        module = _uia_types(comtypes.client)
        automation = comtypes.client.CreateObject(module.CUIAutomation, interface=module.IUIAutomation)
        candidates = [automation.GetFocusedElement()]
        if point:
            try:
                candidates.insert(0, automation.ElementFromPoint(module.tagPOINT(*point)))
            except Exception:
                pass
        walker = automation.ControlViewWalker
        # PDF viewers may expose selection on a document sibling rather than the
        # hit-tested text span. Search document controls, not their whole text.
        try:
            root = automation.ElementFromHandle(_user32().GetForegroundWindow())
            documents = root.FindAll(4, automation.CreatePropertyCondition(30003, 50030))
            candidates.extend(documents.GetElement(i) for i in range(min(documents.Length, 4)))
        except Exception:
            pass
        for candidate in candidates:
            element = candidate
            for _ in range(12):
                if not element:
                    break
                if element.CurrentIsPassword:
                    return "", "protected"
                for pattern_id in (10014, 10024):  # TextPattern and TextPattern2
                    try:
                        unknown = element.GetCurrentPattern(pattern_id)
                        if unknown:
                            pattern = unknown.QueryInterface(module.IUIAutomationTextPattern)
                            unknown = None
                            ranges = pattern.GetSelection()
                            if ranges and ranges.Length:
                                if ranges.Length > 8:
                                    return "", "long"
                                parts = []
                                for index in range(ranges.Length):
                                    text_range = ranges.GetElement(index)
                                    parts.append(text_range.GetText(1801).strip())
                                    if sum(map(len, parts)) + len(parts)-1 > 1800:
                                        return "", "long"
                                text = "\n".join(part for part in parts if part)
                                if text:
                                    return text, "ok"
                    except Exception:
                        pass
                element = walker.GetParentElement(element)
        return read_word_selection()
    except Exception:
        return "", "missing"
    finally:
        text_range = ranges = pattern = element = automation = None
        comtypes.CoUninitialize()


class AccessibleSelectionCapture(QObject):
    """Bounded non-blocking UIA first, clipboard second, manual input last."""
    def __init__(self, clipboard: WindowsSelectionCapture, reader=read_accessible_selection):
        super().__init__()
        self.clipboard, self.reader = clipboard, reader
        self.thread = None
        self.pending = False
        self.allow_clipboard = self.document_fallback = False
        self.last_route = "none"
        self.channel = None
        self.timer = QTimer(self)
        self.timer.setInterval(20)
        self.timer.timeout.connect(self._tick)

    def capture(self, callback, allow_clipboard=True, point=None, document_fallback=False):
        if self.pending or self.clipboard.busy:
            return
        self.callback = callback
        self.allow_clipboard = allow_clipboard
        self.last_route = "uia"
        self.target = self.clipboard.api.foreground()
        process = foreground_process_name(self.target) if document_fallback and point is not None else ""
        self.document_fallback = bool(document_fallback and point is not None and is_document_process(process))
        if self.document_fallback and is_sumatra_process(process) and getattr(self.clipboard.api, "is_pdf_canvas", lambda *args: False)(point, self.target):
            self._fallback(fast_pdf=True)
            return
        if self.thread and self.thread.is_alive():
            if self.document_fallback:
                self._fallback()
            else:
                callback("", "目标应用的选区接口未响应，请手动输入。")
            return
        self.started = time.monotonic()
        self.pending = True
        channel = self.channel = queue.SimpleQueue()

        def read():
            try:
                channel.put(self.reader(point) if point is not None else self.reader())
            except Exception:
                channel.put(("", "missing"))

        self.thread = threading.Thread(target=read, daemon=True, name="selection-uia")
        self.thread.start()
        self.timer.start()

    def _tick(self):
        if not self.pending:
            return
        if self.clipboard.api.foreground() != self.target:
            self._finish("", "前台窗口已改变，请重新选词。")
            return
        try:
            text, status = self.channel.get_nowait()
        except queue.Empty:
            if time.monotonic() - self.started > (0.12 if self.document_fallback else 1.2):
                if self.document_fallback or self.allow_clipboard:
                    self._fallback()
                else:
                    self._finish("", "选区接口未及时响应，请重试或手动输入。")
            return
        if status == "ok":
            self._finish(text, "")
        elif status == "protected":
            self._finish("", "受保护的输入区域不进行取词，请手动输入。")
        elif status == "long":
            self._finish("", "选区过长，请只选择一个单词或短语。")
        elif status == "empty":
            self._finish("", "")
        else:
            self._fallback()

    def _fallback(self, fast_pdf=False):
        self.timer.stop()
        self.pending = False
        self.channel = None
        if self.allow_clipboard or getattr(self, "document_fallback", False):
            self.last_route = "pdf-direct" if fast_pdf else "clipboard"
            self.clipboard.capture(self._deliver, allow_control=fast_pdf)
        else:
            self._deliver("", "")

    def _finish(self, text, error):
        self.timer.stop()
        self.pending = False
        self.channel = None
        self._deliver(text, error)

    def _deliver(self, text, error):
        if self.document_fallback and text:
            text = normalize_document_selection(text)
            if len(text) > 1800:
                text, error = "", "选区过长，请缩小到一个词、短语或句子。"
        self.callback(text, error)

