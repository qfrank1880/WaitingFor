"""Replaceable sprite clips and a passive desktop view. No notification or card data."""
import json
from time import monotonic
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QImageReader, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QWidget
from .motion import Plum, pose
from .miko import Miko
from .plum_gestures import PlumGestures

DEFAULT = Path(__file__).resolve().parent.parent / "assets" / "messenger"
STATES = ("F0", "F1", "E0", "E1", "F2", "F3", "F4")


@dataclass(frozen=True)
class Skin:
    height: int
    ms: dict
    clips: dict
    rig: Plum | Miko | None = None
    fps: int = 30

    @classmethod
    def load(cls, folder, palette="original"):
        folder = folder.resolve()
        doc = json.loads((folder / "skin.json").read_text("utf-8-sig"))
        if not isinstance(doc, dict) or doc.get("format") != 1:
            raise ValueError("需要 format 1")
        height = doc["height"]
        if type(height) is not int or not 80 <= height <= 420:
            raise ValueError("height 应为 80–420")
        clips, ms = {}, {}
        sheet_name, sheet = None, None
        pixels = 0
        for state in (*STATES, "awake") if "awake" in doc["clips"] else STATES:
            items = doc["clips"][state]
            duration = doc["ms"][state]
            if (not isinstance(items, list) or not 1 <= len(items) <= 120
                    or type(duration) is not int or not 16 * len(items) <= duration <= 120000):
                raise ValueError(f"{state} 的帧数或时长无效")
            ms[state] = duration
            frames = []
            for item in items:
                filename = item["file"]
                if (not isinstance(filename, str) or not filename.lower().endswith((".png", ".webp"))
                        or any(c in filename for c in "/\\:")):
                    raise ValueError("只支持当前目录内的 PNG 或静态 WebP")
                path = (folder / filename).resolve()
                if path.parent != folder:
                    raise ValueError("素材必须位于角色目录")
                if sheet_name != path:
                    reader = QImageReader(str(path))
                    size = reader.size()
                    if not size.isValid() or size.width() * size.height() > 16000000:
                        raise ValueError(f"无法读取或图片过大：{filename}")
                    sheet = reader.read()
                    if sheet.isNull() or not sheet.hasAlphaChannel():
                        raise ValueError(f"需透明素材：{filename}")
                    sheet_name = path
                box = item.get("rect", [0, 0, sheet.width(), sheet.height()])
                if (not isinstance(box, list) or len(box) != 4 or
                        any(type(v) is not int or v < 0 or v > 16384 for v in box)):
                    raise ValueError(f"{state} 裁框格式无效")
                rect = QRect(*box)
                if rect.isEmpty() or not sheet.rect().contains(rect) or rect.width() > 2 * rect.height():
                    raise ValueError(f"{state} 裁框越界或过宽")
                target = min(rect.height(), height * 2)
                pixels += target * target * rect.width() / rect.height()
                if pixels > 32_000_000:
                    raise ValueError("解码后总像素过多")
                image = sheet.copy(rect).scaledToHeight(target, Qt.SmoothTransformation)
                frames.append(QPixmap.fromImage(image))
            clips[state] = tuple(frames)
        # A future artist can supply a dedicated eyes-open idle cycle.
        if "awake" not in clips:
            clips["awake"] = clips["F1"][:1]
            ms["awake"] = doc["ms"].get("awake", ms["F0"])
            if type(ms["awake"]) is not int or not 16 <= ms["awake"] <= 120000:
                raise ValueError("awake 时长无效")
        fps = doc.get("fps", 30)
        if type(fps) is not int or not 20 <= fps <= 120:
            raise ValueError("fps 应为 20–120")
        if doc.get("motion") not in (None, "plum-v1", "plum-gestures", "miko-v2"):
            raise ValueError("未知动画配置")
        if doc.get("motion") == "plum-gestures":
            rig = PlumGestures(folder, palette)
        elif doc.get("motion") == "miko-v2":
            rig = Miko()
        else:
            rig = Plum(folder) if doc.get("motion") else None
        return cls(height, ms, clips, rig, fps)


class Pet(QWidget):
    opened = Signal()
    source_requested = Signal()
    keep = Signal()
    done = Signal()
    warning = Signal(str)

    def __init__(self, external, palette="original"):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                         Qt.WindowDoesNotAcceptFocus)
        self.setWindowTitle("等回音 · 桌面信使")
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.external = external
        self.skin = Skin.load(DEFAULT, palette)
        self.state, self.index = "F0", 0
        self.count = 0
        self.focus_mode = self.preview = False
        self._idle = 0
        self._press = None
        self._moving = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._next)
        # The animation clock only requests repaints. It never owns the queue.
        self.frames = QTimer(self)
        self.frames.setTimerType(Qt.PreciseTimer)
        self.frames.timeout.connect(self.update)
        self._origin = self._started = monotonic()
        self._previous = None
        self.controls = QMenu("桌面信使", self)
        self.controls.setStyleSheet("""
            QMenu { background:#182432; color:#f7f1e7; padding:6px;
                    border:1px solid #42566b; font: 14px 'Microsoft YaHei UI'; }
            QMenu::item { padding:7px 18px 7px 26px; border-radius:5px; }
            QMenu::item:selected { background:#32536a; }
            QMenu::item:disabled { color:#8798a5; }
            QMenu::separator { background:#364654; height:1px; margin:5px; }
        """)
        self.controls.addAction("打开等待看板", self.opened.emit)
        self.source_action = self.controls.addAction("查看待取来源", self.source_requested.emit)
        self.keep_action = self.controls.addAction("继续等", self.keep.emit)
        self.done_action = self.controls.addAction("标为已回", self.done.emit)
        self.controls.addSeparator()
        self.try_action = self.controls.addAction("试演 · 偷吃与送信", self.demo)
        self.full_action = self.controls.addAction("完整试演 · 从待机开始", self.showcase)
        focus = self.controls.addAction("专注模式")
        self.focus_action = focus
        focus.setCheckable(True)
        focus.toggled.connect(self.set_focus_mode)
        self.visible_action = self.controls.addAction("显示桌宠")
        self.visible_action.setCheckable(True)
        self.visible_action.setChecked(True)
        self.visible_action.toggled.connect(self.set_enabled)
        self.controls.addAction("回到主屏右下角", self.home)
        self.controls.addSeparator()
        self.controls.addAction("打开换装文件夹", self.open_folder)
        self.controls.addAction("重新加载素材", self.reload_skin)
        self.controls.addSeparator()
        self.controls.addAction("退出等回音", QApplication.quit)
        self._size()
        self.home()
        self._actions()
        self._enter("awake")
        app = QApplication.instance()
        app.screenRemoved.connect(self.ensure_visible)
        app.screenAdded.connect(self._watch_screen)
        for screen in app.screens():
            self._watch_screen(screen)

    def _watch_screen(self, screen):
        screen.availableGeometryChanged.connect(self.ensure_visible)

    def _size(self):
        h = self.skin.height
        w = max(round(h * p.width()/p.height()) for clip in self.skin.clips.values() for p in clip)
        if self.skin.rig:
            w = max(w, round(h*.91))
        self.setFixedSize(w + 8, h + 8)

    def open_folder(self):
        try:
            self.external.mkdir(parents=True, exist_ok=True)
            if QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.external))):
                return
        except OSError:
            pass
        self.warning.emit("无法打开换装文件夹")

    def reload_skin(self):
        try:
            replacement = Skin.load(self.external if (self.external / "skin.json").exists() else DEFAULT)
        except (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError, RecursionError):
            self.warning.emit("素材未加载，已保留原图。请检查 skin.json 和透明图片。")
            return False
        anchor = QPoint(self.x()+self.width()//2, self.y()+self.height())
        self.skin = replacement
        self._size()
        self.move(anchor.x()-self.width()//2, anchor.y()-self.height())
        self.ensure_visible()
        self.preview = False
        self._enter("F4" if self.count else "awake", reset=True)
        return True

    def home(self):
        area = QApplication.primaryScreen().availableGeometry()
        self.move(area.right()-self.width()-22, area.bottom()-self.height()-16)

    def ensure_visible(self, *_):
        screen = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        if screen:
            area = screen.availableGeometry()
            self.move(max(area.left(), min(self.x(), area.right()+1-self.width())),
                      max(area.top(), min(self.y(), area.bottom()+1-self.height())))

    def _actions(self):
        for action in (self.source_action, self.keep_action, self.done_action):
            action.setEnabled(bool(self.count))
        self.try_action.setEnabled(not self.count and not self.focus_mode)
        self.full_action.setEnabled(self.try_action.isEnabled())

    def set_enabled(self, enabled):
        self.preview = False
        self.setVisible(enabled)
        self.ensure_visible()
        self._enter("F4" if self.count else "F0", reset=True)

    def disconnected(self):
        if self.count:
            self._enter("F4", reset=True)

    def set_focus_mode(self, active):
        self.focus_mode = active
        self.preview = False
        self._actions()
        self._enter("F4" if self.count else "F0", reset=True)

    def demo(self):
        if self.count or self.focus_mode:
            return
        self.visible_action.setChecked(True)
        self.preview = True
        self._enter("E0", reset=self.state not in ("awake", "F0"))

    def showcase(self):
        if self.count or self.focus_mode:
            return
        self.visible_action.setChecked(True)
        self.preview = True
        self._enter("awake", reset=True)

    def sync(self, count, *, alert=False):
        """Only new observations interrupt idle. Never restart for queue-only changes."""
        first = not self.count and count
        cleared = self.count and not count
        self.count = count
        self._actions()
        if first:
            self.preview = False
            if self.focus_mode:
                self._enter("F3")
            elif not alert:
                self._enter("F4", reset=True)
            else:
                self._enter("E1" if self.state in ("E0", "E1") else "F1",
                            reset=self.state in ("F2", "F3", "F4"))
        elif cleared:
            self._enter("F0")
        else:
            self.update()

    def _pose(self, now):
        sample = getattr(self.skin.rig, "sample", pose)
        return sample(self.state, now-self._started, self.skin.ms[self.state]/1000,
                      now-self._origin, self._previous, self.focus_mode)

    def _enter(self, state, *, reset=False):
        now = monotonic()
        self._previous = (self._pose(now) if self.skin.rig and self.frames.isActive()
                          and not reset and not self.focus_mode else None)
        self._started = now
        self.frames.stop()
        self.timer.stop()
        self.state, self.index = state, 0
        self.setToolTip("试演中 · 不影响等待记录" if self.preview else
                        ("有回音待查看 · 点击打开看板" if self.count else "点击看板 · 拖动移位 · 右键设置"))
        self._schedule()

    def _schedule(self):
        self.update()
        if not self.visible_action.isChecked():
            return
        if self.focus_mode and self.state != "F3":
            return
        if self.skin.rig:
            if not self.focus_mode:
                self.frames.start(round(1000/self.skin.fps))
            if self.state != "F4" or self.preview:
                self.timer.start(self.skin.ms[self.state])
            return
        frames = self.skin.clips[self.state]
        if self.state == "F4" and not self.preview and self.index == len(frames)-1:
            return
        duration = self.skin.ms[self.state]
        if self.preview and self.state == "E0":
            duration = min(duration, 1400)
        self.timer.start(max(16, duration // len(frames)))

    def _next(self):
        if not self.skin.rig and not self.focus_mode and self.index+1 < len(self.skin.clips[self.state]):
            self.index += 1
            self._schedule()
            return
        if self.state == "F0":
            self._idle = (self._idle+1) % 3
            state = "E0" if self.preview or self._idle == 0 else "awake"
        elif self.state == "E0":
            state = "E1" if self.preview else "F0"
        elif self.state == "F4":
            self.preview = False
            state = "F4" if self.count else "awake"
        else:
            state = {"E1":"F2", "F1":"F2", "F2":"F3", "F3":"F4", "awake":"F0"}[self.state]
        self._enter(state)

    def paintEvent(self, event):
        h = self.skin.height
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.Antialiasing)
        if self.skin.rig:
            now = monotonic()
            self.skin.rig.paint(painter, self.width(), h, self._pose(now),
                                0 if self.focus_mode else now-self._origin)
        else:
            sprite = self.skin.clips[self.state][self.index]
            w = round(h * sprite.width()/sprite.height())
            painter.drawPixmap(QRect((self.width()-w)//2, 4, w, h), sprite)
        if self.count > 1 and self.state in ("F3", "F4"):
            badge = QRect(self.width()-35, 8, 30, 23)
            painter.setPen(QColor("#ffe7bb"))
            painter.setBrush(QColor("#993a36"))
            painter.drawRoundedRect(badge, 11, 11)
            font = painter.font()
            font.setPixelSize(13)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(badge, Qt.AlignCenter, str(min(99, self.count)) if self.count<100 else "99+")
        painter.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.controls.popup(e.globalPosition().toPoint())
        elif e.button() == Qt.LeftButton:
            self._press = e.globalPosition().toPoint()
            self._start = self.pos()
            self._moving = False

    def mouseMoveEvent(self, e):
        if self._press is not None and e.buttons() & Qt.LeftButton:
            delta = e.globalPosition().toPoint() - self._press
            if self._moving or delta.manhattanLength() >= QApplication.startDragDistance():
                self._moving = True
                self.move(self._start + delta)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self._press is not None:
            self._press = None
            if self._moving:
                self.ensure_visible()
            else:
                self.opened.emit()

    def shutdown(self):
        self.frames.stop()
        self.timer.stop()
        self.controls.close()
        self.close()
