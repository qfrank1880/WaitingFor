"""等回音 · Windows 托盘应用入口。"""
import ctypes
from ctypes import wintypes
from datetime import date, datetime, time, timedelta
from hashlib import sha256
import os
import json
from pathlib import Path
import re
import sqlite3
import sys
from time import monotonic

from PySide6.QtCore import QCoreApplication, QEvent, QIODevice, QObject, QPointF, QRectF, QSaveFile, QThreadPool, QTimer, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from waitingfor.board import Board, ReplyNotice
from waitingfor.capture import is_long_text, png, read_image, thumbnail
from waitingfor.hotkey import GlobalHotkey
from waitingfor.screen_capture import foreground, grab_window
from waitingfor.recognition import chinese_available, extract, read_lines
from waitingfor.reply_watch import ReplyWatch, normalize_name, name_matches
from waitingfor.store import Store
from waitingfor.window_source import OriginContext, Source

KEY_NAMES = ("hotkey_toggle", "hotkey_capture", "hotkey_keep_waiting", "hotkey_mark_replied")
DEFAULT_KEYS = ("Ctrl+Alt+Space", "Ctrl+Alt+S", "Ctrl+Alt+W", "Ctrl+Alt+D")


def make_icon(state="normal") -> QIcon:
    """Generate the same mark at the sizes used by the tray and the board."""
    icon = QIcon()
    for side in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        pixmap = QPixmap(side, side)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(side / 32, side / 32)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#a6453b" if state == "failure" else "#256d62"))
        painter.drawRoundedRect(QRectF(0.5, 0.5, 31, 31), 8, 8)
        if state != "normal":
            pen = QPen(QColor("#fffaf0"), 3)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            if state == "success":
                painter.drawLine(QPointF(8, 16), QPointF(14, 22))
                painter.drawLine(QPointF(14, 22), QPointF(24, 10))
            else:
                painter.drawLine(QPointF(10, 10), QPointF(22, 22))
                painter.drawLine(QPointF(22, 10), QPointF(10, 22))
            painter.end()
            icon.addPixmap(pixmap)
            continue
        painter.setBrush(QColor("#fffaf0"))
        painter.drawEllipse(QPointF(8.5, 16), 1.9, 1.9)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        pen = QPen(QColor("#fffaf0"), 2.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        for x, height in ((13, 5.4), (19.3, 9)):
            wave = QPainterPath(QPointF(x, 16 - height))
            wave.cubicTo(x + height * .83, 16 - height * .50,
                         x + height * .83, 16 + height * .50, x, 16 + height)
            painter.drawPath(wave)
        painter.end()
        icon.addPixmap(pixmap)
    return icon


def load_keys(folder):
    path = folder / "config.json"
    defaults = dict(zip(KEY_NAMES, DEFAULT_KEYS))
    try:
        try:
            value = json.loads(path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            with path.open("x", encoding="utf-8") as file:
                json.dump(defaults, file, ensure_ascii=False, indent=2)
                file.write("\n")
            value = defaults
        if not isinstance(value, dict):
            raise ValueError("配置必须是 JSON 对象")
        keys = tuple(value.get(name, defaults[name]) for name in KEY_NAMES)
        if any(not isinstance(key, str) for key in keys):
            raise ValueError("快捷键必须填写字符串")
        return keys, ""
    except (OSError, ValueError, UnicodeError):
        return DEFAULT_KEYS, "config.json 无法读取，已使用默认快捷键。"


def save_key_config(folder, keys):
    path = folder / "config.json"
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (FileNotFoundError, ValueError, UnicodeError):
        value = {}
    if not isinstance(value, dict):
        value = {}
    value.update(zip(KEY_NAMES, keys))
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    file = QSaveFile(str(path))
    if not file.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(file.errorString())
    if file.write(data) != len(data):
        file.cancelWriting()
        raise OSError(file.errorString())
    if not file.commit():
        raise OSError(file.errorString())


class _TrayMessage(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HANDLE),
        ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256), ("uTimeout", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", wintypes.BYTE * 16), ("hBalloonIcon", wintypes.HANDLE),
    ]


def tray_warning(message):
    """Use the existing Qt tray icon, with Windows' NIIF_NOSOUND flag."""
    api = ctypes.WinDLL("user32")
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    api.EnumWindows.argtypes = [callback, wintypes.LPARAM]
    api.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    api.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    windows = []
    @callback
    def visit(hwnd, unused):
        owner = wintypes.DWORD()
        api.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == os.getpid():
            name = ctypes.create_unicode_buffer(160)
            api.GetClassNameW(hwnd, name, len(name))
            if name.value.endswith("TrayIconMessageWindowClass"):
                windows.append(hwnd)
        return True
    api.EnumWindows(visit, 0)
    if len(windows) == 1:
        data = _TrayMessage()
        data.cbSize, data.hWnd = ctypes.sizeof(data), windows[0]
        data.uFlags, data.dwInfoFlags = 0x10, 0x11  # NIF_INFO, NIIF_INFO | NIIF_NOSOUND
        data.szInfoTitle, data.szInfo, data.uTimeout = "等回音", message[:255], 5000
        notify = ctypes.WinDLL("shell32").Shell_NotifyIconW
        notify.argtypes = [wintypes.DWORD, ctypes.POINTER(_TrayMessage)]
        notify.restype = wintypes.BOOL
        return bool(notify(1, ctypes.byref(data)))  # NIM_MODIFY, Qt's tray icon ID is zero.
    return False


class SingleInstance:
    """Keep the original session-local event name, so old and new versions exclude each other."""
    def __init__(self, folder):
        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        self.api.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
        self.api.CreateEventW.restype = wintypes.HANDLE
        self.api.CloseHandle.argtypes = [wintypes.HANDLE]
        digest = sha256(os.path.normcase(str(folder.resolve())).encode()).hexdigest()[:24]
        ctypes.set_last_error(0)
        self.handle = self.api.CreateEventW(None, False, False, "Local\\WaitingFor-" + digest)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self.first = ctypes.get_last_error() != 183

    def close(self):
        self.api.CloseHandle(self.handle)


def split_title(text):
    match = re.fullmatch(r"(?:\[([^\]]+)\]|【([^】]+)】)\s*(.*)", text, re.DOTALL)
    if match:
        return (match[1] or match[2]).strip(), match[3].strip()
    parts = text.split(maxsplit=1)
    return (parts[0], parts[1] if len(parts) > 1 else "") if parts else ("", "")


class Controller(QObject):
    preview_ready = Signal(int, int, bytes)
    picture_ready = Signal(int, int, bytes, bytes)
    screen_ready = Signal(int, float, str, object, bytes, bytes)
    screen_failed = Signal(int)
    screen_ignored = Signal(int)
    recognized = Signal(int, int, str)
    ocr_checked = Signal(bool)

    def __init__(self, app, store, folder):
        super().__init__()
        self.store = store
        self.folder = folder
        self.board = Board(store.picture)
        self.reply_notice = ReplyNotice()
        self.reply_notice.clicked.connect(lambda: self.summon())
        self.hotkey = GlobalHotkey(app)
        self.images = QThreadPool(self)
        self.images.setMaxThreadCount(2)
        self.captures = QThreadPool(self)
        self.captures.setMaxThreadCount(1)
        self.closing = False
        self.epoch = 0
        self.ocr_available = None
        self.origin = OriginContext()
        self._screen_source = None
        self._jump_serial = 0
        # RAM only: card ID -> confirmed normalized object, newest at the end.
        # Strip auto-hide does not dispose of a reply; each key handles one card.
        self._pending_replies = {}
        self.reply_watch = ReplyWatch(folder, self)
        self.reply_watch.source_received.connect(self.reply_source_received, Qt.QueuedConnection)
        self.reply_watch.received.connect(self.reply_received, Qt.QueuedConnection)
        self.capturing = False
        self.last_capture = float("-inf")
        self._reply_balloon_pending = False
        self.keys, config_message = load_keys(folder)
        self.board.submitted.connect(self.add_text)
        self.board.captured.connect(self.capture)
        self.board.key_button.show()
        self.board.key_panel.hide()
        self.board.keysRequested.connect(self.edit_keys)
        self.board.keysSaved.connect(self.save_keys)
        self.board.keysCancelled.connect(self.cancel_keys)
        self.board.named.connect(self.name)
        self.board.replied.connect(self.finish)
        self.board.openRequested.connect(self.open_source)
        self.board.sourceRequested.connect(self.origin.remember)
        self.hotkey.pressed.connect(self.hotkey_pressed)
        self.screen_ready.connect(self.save_screen, Qt.QueuedConnection)
        self.screen_failed.connect(self.capture_failed, Qt.QueuedConnection)
        self.screen_ignored.connect(self.capture_ignored, Qt.QueuedConnection)
        self.recognized.connect(self.finish_ocr, Qt.QueuedConnection)
        self.ocr_checked.connect(self.ocr_status, Qt.QueuedConnection)
        self.preview_ready.connect(self.show_thumbnail, Qt.QueuedConnection)
        self.picture_ready.connect(self.save_picture, Qt.QueuedConnection)

        self.icons = {state: make_icon(state) for state in ("normal", "success", "failure")}
        self.tray = QSystemTrayIcon(self.icons["normal"], self)
        self.feedback_timer = QTimer(self)
        self.feedback_timer.setSingleShot(True)
        self.feedback_timer.setInterval(1500)
        self.feedback_timer.timeout.connect(lambda: self.tray.setIcon(self.icons["normal"]))
        self.menu = QMenu()
        self.menu.addAction("打开数据文件夹", self.open_data_folder)
        self.menu.addAction("清空所有截图与记录", self.clear_records)
        self.menu.addAction("退出", app.quit)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.tray_activated)
        self.tray.messageClicked.connect(self.balloon_clicked)
        self.tray.show()
        self.keys, failed = self.hotkey.configure(self.keys)
        self.reply_notice.set_disposition_keys(*self.keys[2:])
        self.tray.setToolTip("等回音")
        messages = ([config_message] if config_message else []) + failed
        if messages:
            text = " ".join(messages) + " 请检查数据目录中的 config.json，修改后重启。"
            QTimer.singleShot(0, self, lambda: self.show_warning(text))
        self.last_date = date.today()
        self.day_timer = QTimer(self)
        self.day_timer.setSingleShot(True)
        self.day_timer.timeout.connect(self.check_date)
        self.check_date()
        self.refresh()
        self.images.start(lambda: self.ocr_checked.emit(chinese_available()))
        self.reply_watch.start()

    @Slot(bool)
    def ocr_status(self, available):
        if self.closing or self.ocr_available is not None:
            return
        self.ocr_available = available
        if not available:
            try:
                with (self.folder / "app.log").open("a", encoding="utf-8") as file:
                    file.write(datetime.now().isoformat(timespec="seconds") + ",Chinese OCR unavailable\n")
            except OSError:
                pass
            if self.store.notice_once("chinese_ocr_missing"):
                self.show_warning("未检测到中文 OCR，对象需手动输入")

    def _show_balloon(self, message, *, reply=False):
        if self.closing:
            return
        if reply:
            self._reply_balloon_pending = False
            self.reply_notice.show_message(message)
            return
        # Every message from this icon must update its click scope, including
        # warnings which replace a previous reply balloon.
        self._reply_balloon_pending = reply
        if tray_warning(message) is False:
            self._reply_balloon_pending = False

    def show_warning(self, message):
        self._show_balloon(message, reply=False)

    @Slot()
    def balloon_clicked(self):
        reply = self._reply_balloon_pending
        self._reply_balloon_pending = False
        if reply and not self.closing:
            self.summon()

    def open_data_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.folder)))

    def clear_records(self):
        answer = QMessageBox.question(None, "清空所有截图与记录",
                                      "确定清空全部活动记录、已完结、截图及历史截图备份？\n事件日志和快捷键配置会保留。",
                                      QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        self.epoch += 1
        self._pending_replies.clear()
        self.reply_notice.hide()
        self.origin.last = Source()
        self._screen_source = None
        self._reply_balloon_pending = False
        self.reply_watch.invalidate(self.epoch)
        self.reply_watch.set_active_targets(False)
        self.capturing = False
        self.last_capture = float("-inf")
        self.feedback_timer.stop()
        self.tray.setIcon(self.icons["normal"])
        try:
            self.store.clear_all()
        except (OSError, sqlite3.Error):
            QMessageBox.warning(None, "清空未完成", "部分数据文件无法清理，请关闭占用文件的程序后重试。")
        self.refresh()

    def hotkey_pressed(self, action):
        if self.closing:
            return
        index = {"open": 0, "capture": 1, "keep_waiting": 2, "mark_replied": 3}.get(action)
        if index is None:
            return
        key = self.keys[index]
        if self.board.record_registered_key(key):
            return
        if action == "capture":
            self.capture_screen()
        elif action == "open":
            self.toggle()
        elif action == "keep_waiting":
            self.keep_waiting()
        elif action == "mark_replied":
            self.mark_replied()

    def edit_keys(self):
        if self.board.key_panel.isVisible():
            self.cancel_keys()
        else:
            self.board.open_keys(self.keys)

    def save_keys(self, opened, shot, keep, replied):
        try:
            keys, failed = self.hotkey.configure((opened, shot, keep, replied))
            if failed:
                raise ValueError("\n".join(failed))
            save_key_config(self.folder, keys)
        except (OSError, ValueError) as error:
            _, failed = self.hotkey.configure(self.keys)
            self.board.key_message("\n".join([str(error)] + failed))
            return
        self.keys = keys
        self.reply_notice.set_disposition_keys(*keys[2:])
        self.cancel_keys()

    def cancel_keys(self):
        self.board.close_keys()
        self.board.input.setFocus()

    def refresh(self):
        active = self.store.active()
        self._prune_pending(active)
        self.board.set_items(active, self.store.archived())
        self.reply_watch.set_active_targets(any(
            card.closed_on is None and sum(c.isalnum() for c in normalize_name(card.who)) >= 2
            for card in active))

    def check_date(self):
        now = datetime.now()
        if now.date() != self.last_date:
            self.last_date = now.date()
            self.store.archive_old(self.last_date)
            self.refresh()
        midnight = datetime.combine(now.date() + timedelta(days=1), time.min)
        self.day_timer.start(max(100, int((midnight.timestamp() - now.timestamp()) * 1000) + 100))

    def tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle()

    @Slot()
    def summon(self):
        if not self.closing:
            self.origin.remember()
            self.check_date()
            self.refresh()
            self.board.summon()

    @Slot(int, float, object)
    def reply_received(self, token, created_at, senders):
        if self.closing or token != self.epoch:
            return
        self.check_date()
        active = self.store.active()
        self._prune_pending(active)
        for who in self.reply_watch.match(senders, active, created_at):
            name = normalize_name(who)
            for card in active:
                if card.created_at <= created_at and normalize_name(card.who) == name:
                    self._pending_replies.pop(card.id, None)
                    self._pending_replies[card.id] = name
            self.reply_notice.show_message(f"「{who}」可能有新回复\n点击查看看板")

    def _prune_pending(self, active):
        latest = next(reversed(self._pending_replies), None)
        valid = {card.id: normalize_name(card.who) for card in active}
        for ident, name in list(self._pending_replies.items()):
            if valid.get(ident) != name:
                del self._pending_replies[ident]
        if latest is not None and latest not in self._pending_replies:
            self.reply_notice.hide()

    def _latest_pending(self):
        if self.closing:
            return None
        self.check_date()
        self._prune_pending(self.store.active())
        return next(reversed(self._pending_replies), None)

    def keep_waiting(self):
        ident = self._latest_pending()
        if ident is None:
            return
        name = self._pending_replies.pop(ident)
        self.reply_notice.hide()
        self.reply_watch.matcher.reset(name)

    def mark_replied(self):
        ident = self._latest_pending()
        if ident is None:
            return
        self.reply_notice.hide()
        self.finish(ident)

    @Slot(int, float, object, object)
    def reply_source_received(self, token, created_at, senders, source):
        if self.closing or token != self.epoch or not isinstance(source, Source):
            return
        changed = False
        for card in self.store.active():
            if card.created_at <= created_at and any(name_matches(card.who, sender) for sender in senders):
                changed |= self.store.backfill_source(card.id, **source.fields())
        if changed and self.board.isVisible():
            self.refresh()

    @Slot(int)
    def open_source(self, card_id):
        if self.closing:
            return
        card = next((card for card in self.store.active() if card.id == card_id), None)
        if card is None:
            return
        self._jump_serial += 1
        result = self.origin.open(card)
        if result == "launched":
            self._finish_source_launch(self.epoch, self._jump_serial, card, monotonic()+2)
        elif result:
            self.board.hide()
        else:
            self.show_warning("未找到对应窗口")

    def _finish_source_launch(self, epoch, serial, card, deadline):
        if self.closing or epoch != self.epoch or serial != self._jump_serial or not self.board.isVisible():
            return
        if self.origin.launch_visible(card):
            self.board.hide()
        elif monotonic() >= deadline:
            self.show_warning("未找到对应窗口")
        else:
            QTimer.singleShot(100, self, lambda: self._finish_source_launch(epoch, serial, card, deadline))

    @Slot()
    def toggle(self):
        if self.board.isVisible():
            self.board.hide()
        else:
            self.origin.remember()
            self.check_date()
            self.refresh()
            self.board.summon()

    def add_text(self, text, source=None):
        who, what = split_title(text.strip())
        if who:
            source = self.origin.remember() if source is None else source
            self.store.add(who, what, **source.fields())
            self.refresh()

    def capture_screen(self):
        now = monotonic()
        if self.closing or self.capturing or now - self.last_capture < 1:
            return
        target = foreground()
        if target is None:
            return
        self.last_capture = now
        self.capturing = True
        token = self.epoch
        captured_at = datetime.now().timestamp()
        self._screen_source = (token, captured_at, self.origin.captured(target))

        def prepare():
            try:
                image = grab_window(target)
                if image is None:
                    self.screen_ignored.emit(token)
                else:
                    picture, thumb = png(image), thumbnail(image)
                    self.screen_ready.emit(token, captured_at, target.title, image, thumb, picture)
            except (OSError, ValueError, RuntimeError, MemoryError):
                self.screen_failed.emit(token)
        self.captures.start(prepare)

    def flash(self, state):
        if not self.closing:
            self.tray.setIcon(self.icons[state])
            self.feedback_timer.start()

    @Slot(int)
    def capture_failed(self, token):
        if token != self.epoch:
            return
        self.capturing = False
        self.flash("failure")

    @Slot(int)
    def capture_ignored(self, token):
        if token != self.epoch:
            return
        self.capturing = False

    @Slot(int, float, str, object, bytes, bytes)
    def save_screen(self, token, captured_at, title, image, thumb, picture):
        if token != self.epoch:
            return
        self.capturing = False
        source = Source()
        if self._screen_source and self._screen_source[:2] == (token, captured_at):
            source = self._screen_source[2]
            self._screen_source = None
        try:
            card_id = self.store.add(what="屏幕截图", thumbnail=thumb, picture=picture,
                                     created_at=captured_at, **source.fields())
        except sqlite3.Error:
            self.flash("failure")
            return
        self.flash("success")
        if self.closing:
            return
        if self.board.isVisible():
            self.refresh()

        def process():
            if self.ocr_available is False:
                return
            try:
                candidate = extract(read_lines(image), title)
            except Exception:  # Local OCR can be unavailable or time out.
                candidate = ""
            self.recognized.emit(token, card_id, candidate)
        self.images.start(process)

    @Slot(int, int, str)
    def finish_ocr(self, token, card_id, candidate):
        if token != self.epoch:
            return
        self.store.suggest(card_id, candidate)
        if self.board.isVisible() and not self.closing:
            self.refresh()

    def capture(self, item):
        source = self.origin.remember()
        if not item.is_image and not is_long_text(item.text):
            self.add_text(item.text, source)
            return
        tiny = thumbnail(item.qimage) if item.qimage is not None else b""
        token = self.epoch
        card_id = self.store.add(source_text=item.text, thumbnail=tiny, **source.fields())
        self.refresh()
        self.board.prompt(card_id)
        if item.is_image:
            def prepare():
                try:
                    image = read_image(item)
                    thumb = tiny or thumbnail(image)
                    if not tiny:
                        self.preview_ready.emit(token, card_id, thumb)
                    self.picture_ready.emit(token, card_id, png(image), thumb)
                except (OSError, ValueError, RuntimeError, MemoryError):
                    return  # The named card survives an unavailable drag source.
            self.images.start(prepare)

    @Slot(int, int, bytes)
    def show_thumbnail(self, token, card_id, thumb):
        if token != self.epoch:
            return
        self.store.save_picture(card_id, b"", thumb)
        if not self.closing:
            self.refresh()

    @Slot(int, int, bytes, bytes)
    def save_picture(self, token, card_id, picture, thumb):
        if token != self.epoch:
            return
        self.store.save_picture(card_id, picture, thumb)
        if not self.closing:
            self.refresh()
            self.board.refresh_preview(card_id)

    def name(self, card_id, value):
        who, what = split_title(value)
        if who:
            self.store.name(card_id, who, what)
            self.refresh()

    def finish(self, card_id):
        if card_id == next(reversed(self._pending_replies), None):
            self.reply_notice.hide()
        self._pending_replies.pop(card_id, None)
        self.store.finish(card_id)
        self.refresh()

    def close(self):
        self.closing = True
        self._pending_replies.clear()
        self.reply_notice.close()
        self._reply_balloon_pending = False
        self.reply_watch.close()
        self.tray.hide()
        self.hotkey.close()
        self.day_timer.stop()
        self.feedback_timer.stop()
        self.captures.waitForDone()
        self.images.waitForDone()
        QCoreApplication.sendPostedEvents(self, QEvent.Type.MetaCall)
        self.store.close()


def main():
    if sys.platform != "win32":
        sys.exit("等回音需要 Windows。")
    app = QApplication(sys.argv)
    app.setApplicationName("WaitingFor")
    app.setApplicationDisplayName("等回音")
    app.setWindowIcon(make_icon())
    app.setQuitOnLastWindowClosed(False)
    folder = Path(os.environ["LOCALAPPDATA"]) / "WaitingFor"
    instance = SingleInstance(folder)
    try:
        if not instance.first:
            return 0
        store = Store(folder / "waitingfor.sqlite3")
        controller = Controller(app, store, folder)
        try:
            return app.exec()
        finally:
            controller.close()
    finally:
        instance.close()


if __name__ == "__main__":
    sys.exit(main())
