"""Capture one foreground window using native physical-pixel coordinates."""
import ctypes as C
from ctypes import wintypes as W
from dataclasses import dataclass
import os
import struct

from PySide6.QtCore import QRect
from PySide6.QtGui import QImage


def _bind(dll, name, result, *args):
    fn = getattr(dll, name)
    fn.restype, fn.argtypes = result, args
    return fn


user = C.WinDLL("user32", use_last_error=True)
gdi = C.WinDLL("gdi32", use_last_error=True)
dwm = C.WinDLL("dwmapi")
_get_foreground = _bind(user, "GetForegroundWindow", W.HWND)
_get_pid = _bind(user, "GetWindowThreadProcessId", W.DWORD, W.HWND, C.POINTER(W.DWORD))
_get_class = _bind(user, "GetClassNameW", C.c_int, W.HWND, W.LPWSTR, C.c_int)
_get_title = _bind(user, "GetWindowTextW", C.c_int, W.HWND, W.LPWSTR, C.c_int)
_visible = _bind(user, "IsWindowVisible", W.BOOL, W.HWND)
_iconic = _bind(user, "IsIconic", W.BOOL, W.HWND)
_hung = _bind(user, "IsHungAppWindow", W.BOOL, W.HWND)
_get_rect = _bind(user, "GetWindowRect", W.BOOL, W.HWND, C.POINTER(W.RECT))
_attribute = _bind(dwm, "DwmGetWindowAttribute", C.c_long, W.HWND, W.DWORD, C.c_void_p, W.DWORD)
_awareness = _bind(user, "SetThreadDpiAwarenessContext", W.HANDLE, W.HANDLE)
_print_window = _bind(user, "PrintWindow", W.BOOL, W.HWND, W.HDC, W.UINT)
_make_dc = _bind(gdi, "CreateCompatibleDC", W.HDC, W.HDC)
_delete_dc = _bind(gdi, "DeleteDC", W.BOOL, W.HDC)
_make_bitmap = _bind(gdi, "CreateDIBSection", W.HBITMAP, W.HDC, C.c_void_p, W.UINT,
                     C.POINTER(C.c_void_p), W.HANDLE, W.DWORD)
_select = _bind(gdi, "SelectObject", W.HANDLE, W.HDC, W.HANDLE)
_delete = _bind(gdi, "DeleteObject", W.BOOL, W.HANDLE)
_flush = _bind(gdi, "GdiFlush", W.BOOL)


@dataclass(frozen=True)
class Window:
    hwnd: int
    pid: int
    title: str


def foreground():
    """Invalid targets are intentionally ignored before changing any app UI."""
    hwnd = _get_foreground()
    pid = W.DWORD()
    _get_pid(hwnd, C.byref(pid))
    if not hwnd or pid.value in (0, os.getpid()) or not _visible(hwnd) or _iconic(hwnd):
        return None
    name = C.create_unicode_buffer(128)
    _get_class(hwnd, name, len(name))
    if name.value in {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "#32768"}:
        return None
    title = C.create_unicode_buffer(512)
    _get_title(hwnd, title, len(title))
    return Window(hwnd, pid.value, title.value)


def grab_window(target):
    """Run in a worker. PrintWindow reads the target itself, including across monitors."""
    pid = W.DWORD()
    _get_pid(target.hwnd, C.byref(pid))
    if pid.value != target.pid or not _visible(target.hwnd) or _iconic(target.hwnd):
        return None
    if _hung(target.hwnd):
        raise OSError("前台窗口无响应")

    previous_dpi = _awareness(C.c_void_p(-4))  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
    if not previous_dpi:
        raise C.WinError(C.get_last_error())
    try:
        window = W.RECT()
        frame = W.RECT()
        if not _get_rect(target.hwnd, C.byref(window)):
            raise C.WinError(C.get_last_error())
        if _attribute(target.hwnd, 9, C.byref(frame), C.sizeof(frame)) != 0:
            raise OSError("无法读取窗口边界")  # DWMWA_EXTENDED_FRAME_BOUNDS
        whole = QRect(window.left, window.top, window.right-window.left, window.bottom-window.top)
        visible = QRect(frame.left, frame.top, frame.right-frame.left, frame.bottom-frame.top).intersected(whole)
        if whole.isEmpty() or visible.isEmpty():
            return None

        dc = _make_dc(None)
        if not dc:
            raise C.WinError(C.get_last_error())
        bitmap = previous = None
        try:
            width, height = whole.width(), whole.height()
            header = C.create_string_buffer(struct.pack("<IiiHHIIiiII", 40, width, -height,
                                                         1, 32, 0, 0, 0, 0, 0, 0))
            bits = C.c_void_p()
            bitmap = _make_bitmap(dc, header, 0, C.byref(bits), None, 0)
            if not bitmap or not bits:
                raise C.WinError(C.get_last_error())
            previous = _select(dc, bitmap)
            if not previous or previous == C.c_void_p(-1).value:
                raise C.WinError(C.get_last_error())
            if not _print_window(target.hwnd, dc, 2):  # PW_RENDERFULLCONTENT
                raise OSError("窗口截图失败")
            _flush()
            pixels = C.string_at(bits, width*height*4)
            image = QImage(pixels, width, height, width*4, QImage.Format_RGB32)
            return image.copy(visible.translated(-whole.topLeft()))
        finally:
            if previous and previous != C.c_void_p(-1).value:
                _select(dc, previous)
            if bitmap:
                _delete(bitmap)
            _delete_dc(dc)
    finally:
        _awareness(previous_dpi)
