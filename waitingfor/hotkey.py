"""Configurable Windows hotkeys for capture, board and pending-reply disposition."""
import ctypes
from ctypes import wintypes
import re
from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Qt, Signal
from PySide6.QtGui import QKeySequence


def _binding(shortcut, user32):
    portable = QKeySequence.SequenceFormat.PortableText
    text = re.sub(r"\s*\+\s*", "+", shortcut.strip())
    text = re.sub(r"\b(?:win|windows)\b", "Meta", text, flags=re.IGNORECASE)
    seq = QKeySequence.fromString(text, portable)
    invalid = "请输入一个快捷键组合，例如 Alt+Q、Ctrl+Shift+Space 或 F9。"
    if seq.count() != 1:
        raise ValueError(invalid)
    combo = seq[0]
    key = combo.key().value
    mods = combo.keyboardModifiers()
    qtmod = Qt.KeyboardModifier
    win_mods = 0
    for flag, native in ((qtmod.AltModifier, 1), (qtmod.ControlModifier, 2),
                         (qtmod.ShiftModifier, 4), (qtmod.MetaModifier, 8)):
        if mods & flag:
            win_mods |= native

    if Qt.Key.Key_F1.value <= key <= Qt.Key.Key_F24.value:
        vk = 0x70 + key - Qt.Key.Key_F1.value
        if vk == 0x7B:
            raise ValueError("Windows 为调试器保留了 F12，请换一个快捷键。")
    else:
        if not win_mods:
            raise ValueError("请同时使用 Ctrl、Alt、Shift 或 Win，或使用独立功能键。")
        named = {
            Qt.Key.Key_Backspace: 8, Qt.Key.Key_Tab: 9, Qt.Key.Key_Return: 13,
            Qt.Key.Key_Enter: 13, Qt.Key.Key_Escape: 27, Qt.Key.Key_Space: 32,
            Qt.Key.Key_PageUp: 33, Qt.Key.Key_PageDown: 34, Qt.Key.Key_End: 35,
            Qt.Key.Key_Home: 36, Qt.Key.Key_Left: 37, Qt.Key.Key_Up: 38,
            Qt.Key.Key_Right: 39, Qt.Key.Key_Down: 40, Qt.Key.Key_Insert: 45,
            Qt.Key.Key_Delete: 46, Qt.Key.Key_Pause: 19, Qt.Key.Key_Print: 44,
        }
        if mods & qtmod.KeypadModifier and 48 <= key <= 57:
            vk = 0x60 + key - 48
        elif 65 <= key <= 90 or 48 <= key <= 57:
            vk = key
        elif combo.key() in named:
            vk = named[combo.key()]
        elif 33 <= key <= 126:
            translated = user32.VkKeyScanW(chr(key))
            if translated == -1:
                raise ValueError(invalid)
            vk = translated & 0xFF
            shift_state = translated >> 8
            for layout_mod, native in ((1, 4), (2, 2), (4, 1)):
                if shift_state & layout_mod:
                    win_mods |= native
        else:
            raise ValueError(invalid)
    return seq.toString(portable).replace("Meta+", "Win+"), win_mods, vk



class _Filter(QAbstractNativeEventFilter):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) in (b"windows_dispatcher_MSG", b"windows_generic_MSG"):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == 0x0312:
                entry = self.owner.live.get(msg.wParam)
                # Stale WM_HOTKEY messages may remain in the queue after reconfiguration.
                if entry and (msg.lParam & 0xF, (msg.lParam >> 16) & 0xFFFF) == entry[:2]:
                    self.owner.pressed.emit(entry[2])
                    return True, 0
        return False, 0


class GlobalHotkey(QObject):
    pressed = Signal(str)
    ID = 0x5746

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.api = ctypes.WinDLL("user32", use_last_error=True)
        self.api.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        self.api.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        self.api.VkKeyScanW.argtypes = [wintypes.WCHAR]
        self.api.VkKeyScanW.restype = ctypes.c_short
        self.filter = _Filter(self)
        self.live = {}
        app.installNativeEventFilter(self.filter)

    def configure(self, keys, *, unchanged=()):
        keys = tuple(keys)
        if len(keys) not in (2, 4, 5):
            raise ValueError("快捷键数量不正确。")
        entries = []
        normalized = []
        failed = []
        labels = ("写信", "截图识字") if len(keys)==5 else ("呼出", "截屏")
        for label, shortcut in zip((*labels, "继续等", "已回", "收信"), keys):
            try:
                entry = _binding(shortcut, self.api)
                normalized.append(entry[0])
            except ValueError as error:
                entry = None
                normalized.append(shortcut)
                failed.append(f"{label}快捷键无效。{error}")
            entries.append(entry)
        opened, shot = entries[:2]
        wanted = {}
        same = opened is not None and shot is not None and opened[1:] == shot[1:]
        # A shared legacy binding always captures; the tray still opens the board.
        if opened is not None:
            wanted[self.ID] = (*opened[1:], "capture" if same else "open")
        if shot is not None and not same:
            wanted[self.ID + 1] = (*shot[1:], "capture")
        for index, action in ((2, "keep_waiting"), (3, "mark_replied"), (4, "receive")):
            if index >= len(entries) or entries[index] is None:
                continue
            entry = entries[index]
            if any(entry[1:] == value[:2] for value in wanted.values()):
                failed.append(entry[0] + " 与其他快捷键重复，请使用不同组合。")
                continue
            wanted[self.ID + index] = (*entry[1:], action)
        for ident, entry in list(self.live.items()):
            if ident not in wanted or entry[:2] != wanted[ident][:2]:
                self.api.UnregisterHotKey(None, ident)
                del self.live[ident]
        for ident, entry in wanted.items():
            if ident in self.live or self.api.RegisterHotKey(None, ident, entry[0] | 0x4000, entry[1]):
                self.live[ident] = entry
            else:
                shortcut = entries[ident - self.ID]
                # An already occupied, unchanged board command must not block
                # editing just the receive key. All newly edited keys are strict.
                index = ident - self.ID
                if index >= len(unchanged) or shortcut[0] != unchanged[index]:
                    failed.append(shortcut[0] + " 注册失败，可能已被占用。")
        return tuple(normalized), failed

    def suspend(self):
        for ident in self.live:
            self.api.UnregisterHotKey(None, ident)
        self.live.clear()

    def close(self):
        self.suspend()
        self.app.removeNativeEventFilter(self.filter)
