"""Capture/activate system windows only. No chat UI access or logging."""
import ctypes as C
from ctypes import wintypes as W
from dataclasses import dataclass
import ntpath
import os


@dataclass(frozen=True)
class Source:
    source_app: str = ""
    source_title: str = ""
    source_aumid: str = ""

    def fields(self):
        return dict(source_app=self.source_app[:256], source_title=self.source_title[:512],
                    source_aumid=self.source_aumid[:256])


@dataclass(frozen=True)
class Window:
    hwnd: int
    pid: int
    app: str
    title: str
    main: bool = True


def rank_windows(card, windows):
    app = ntpath.basename(card.source_app).casefold()
    if not app:
        return []
    who = card.who.strip().casefold()
    title = card.source_title.strip().casefold()
    def rank(window):
        text = window.title.casefold()
        if who and who in text:
            return 0
        if who and title and title in text:
            return 1
        return 2 if window.main else 3
    return sorted((w for w in windows if w.app.casefold() == app), key=rank)


def valid_aumid(value):
    return (isinstance(value, str) and 0 < len(value) <= 256 and value == value.strip()
            and not any(c in value for c in '\\/:\x00\r\n"')
            and value not in (".", ".."))


def _bind(dll, name, result, *args):
    function = getattr(dll, name)
    function.restype, function.argtypes = result, args
    return function


class NativeWindows:
    def __init__(self):
        user = C.WinDLL("user32", use_last_error=True)
        kernel = C.WinDLL("kernel32", use_last_error=True)
        self.foreground = _bind(user, "GetForegroundWindow", W.HWND)
        self.pid = _bind(user, "GetWindowThreadProcessId", W.DWORD, W.HWND, C.POINTER(W.DWORD))
        self.title = _bind(user, "GetWindowTextW", C.c_int, W.HWND, W.LPWSTR, C.c_int)
        self.window_class = _bind(user, "GetClassNameW", C.c_int, W.HWND, W.LPWSTR, C.c_int)
        self.visible = _bind(user, "IsWindowVisible", W.BOOL, W.HWND)
        self.iconic = _bind(user, "IsIconic", W.BOOL, W.HWND)
        self.hung = _bind(user, "IsHungAppWindow", W.BOOL, W.HWND)
        self.owner = _bind(user, "GetWindow", W.HWND, W.HWND, W.UINT)
        self.root = _bind(user, "GetAncestor", W.HWND, W.HWND, W.UINT)
        self.style = _bind(user, "GetWindowLongW", W.LONG, W.HWND, C.c_int)
        self.open_process = _bind(kernel, "OpenProcess", W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
        self.process_image = _bind(kernel, "QueryFullProcessImageNameW", W.BOOL,
                                   W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD))
        self.close_handle = _bind(kernel, "CloseHandle", W.BOOL, W.HANDLE)
        self.show = _bind(user, "ShowWindow", W.BOOL, W.HWND, C.c_int)
        self.set_foreground = _bind(user, "SetForegroundWindow", W.BOOL, W.HWND)
        self.callback_type = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
        self.enum = _bind(user, "EnumWindows", W.BOOL, self.callback_type, W.LPARAM)
        self.dwm_attribute = _bind(C.WinDLL("dwmapi"), "DwmGetWindowAttribute", C.c_long,
                                   W.HWND, W.DWORD, C.c_void_p, W.DWORD)
        self.shell = _bind(C.WinDLL("shell32"), "ShellExecuteW", W.HINSTANCE,
                           W.HWND, W.LPCWSTR, W.LPCWSTR, W.LPCWSTR, W.LPCWSTR, C.c_int)

    def process_id(self, hwnd):
        value = W.DWORD()
        self.pid(hwnd, C.byref(value))
        return value.value

    def describe(self, hwnd):
        if not hwnd:
            return None
        hwnd = self.root(hwnd, 2) or hwnd  # GA_ROOT, not another process's child control.
        pid = self.process_id(hwnd)
        if pid in (0, os.getpid()) or not self.visible(hwnd):
            return None
        name = C.create_unicode_buffer(128)
        self.window_class(hwnd, name, len(name))
        if name.value in {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "#32768"}:
            return None
        cloaked = W.DWORD()
        if self.dwm_attribute(hwnd, 14, C.byref(cloaked), C.sizeof(cloaked)) == 0 and cloaked.value:
            return None
        handle = self.open_process(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return None
        try:
            image = C.create_unicode_buffer(32768)
            size = W.DWORD(len(image))
            if not self.process_image(handle, 0, image, C.byref(size)):
                return None
            app = ntpath.basename(image.value)
        finally:
            self.close_handle(handle)
        title = C.create_unicode_buffer(513)
        self.title(hwnd, title, len(title))
        main = not self.owner(hwnd, 4) and not self.style(hwnd, -20) & 0x80
        return Window(int(hwnd), pid, app, title.value, bool(main))

    def windows(self):
        values = []
        @self.callback_type
        def visit(hwnd, unused):
            try:
                window = self.describe(hwnd)
                if window:
                    values.append(window)
            except Exception:
                pass
            return True
        self.enum(visit, 0)
        return values

    def activate(self, window):
        # Revalidate handle/PID/process after enumeration; handles may be reused.
        current = self.describe(window.hwnd)
        if (current is None or current.pid != window.pid or current.app.casefold() != window.app.casefold()
                or self.hung(window.hwnd)):
            return False
        if self.iconic(window.hwnd):
            self.show(window.hwnd, 9)  # SW_RESTORE
        return bool(self.set_foreground(window.hwnd))

    def launch(self, aumid):
        if not valid_aumid(aumid):
            return False
        result = self.shell(None, "open", "shell:AppsFolder\\" + aumid, None, None, 1)
        return bool(result and result > 32)


class OriginContext:
    def __init__(self, backend=None):
        self.backend = backend or NativeWindows()
        self.last = Source()  # RAM only until a card is actually created.

    def remember(self, hwnd=None):
        try:
            hwnd = self.backend.foreground() if hwnd is None else hwnd
            if hwnd and self.backend.process_id(hwnd) == os.getpid():
                return self.last  # Do not replace provenance with this board/preview.
            window = self.backend.describe(hwnd)
            self.last = Source(window.app, window.title) if window else Source()
        except Exception:
            self.last = Source()
        return self.last

    def captured(self, target):
        try:
            window = self.backend.describe(getattr(target, "hwnd", 0))
            if window and window.pid == getattr(target, "pid", None):
                return Source(window.app, target.title[:512])
        except Exception:
            pass
        return Source()

    def open(self, card):
        try:
            matches = rank_windows(card, self.backend.windows())
            if matches:
                return self.backend.activate(matches[0])
            if valid_aumid(card.source_aumid) and self.backend.launch(card.source_aumid):
                return "launched"  # Shell accepted; the GUI must wait for a foreground window.
            return False
        except Exception:
            return False

    def launch_visible(self, card):
        try:
            window = self.backend.describe(self.backend.foreground())
            if not window:
                return False
            # Notification-only AUMIDs do not provide an executable name.
            return (not card.source_app.casefold().endswith(".exe")
                    or window.app.casefold() == ntpath.basename(card.source_app).casefold())
        except Exception:
            return False
