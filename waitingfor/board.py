"""等回音的无边框置顶看板。"""
from html import escape
import ctypes
from ctypes import wintypes

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QIcon, QKeySequence, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QScrollBar, QSizePolicy, QStackedWidget, QToolButton, QVBoxLayout, QWidget, QKeySequenceEdit,
)

from .capture import Capture, accepts_mime, is_long_text, read_image, read_mime


_STYLE = """
QWidget {
    color: #F3F6FB; background: transparent;
    font-family: "Inter", "Segoe UI Variable", "Microsoft YaHei UI";
    font-size: 12px; font-weight: 400;
}
QFrame#mainPanel {
    background: rgba(12, 15, 21, 220);
    border: 1px solid rgba(255, 255, 255, 31); border-radius: 22px;
}
QFrame#mainPanel[dropActive="true"] { border-color: rgba(56, 189, 248, 180); }
QLabel#title { font-size: 13.5px; font-weight: 500; color: #F3F6FB; }
QLabel#waitingCount { font-size: 11.5px; color: #566073; }
QLabel#statusDot { background: #38BDF8; border-radius: 3px; }
QLabel#empty { color: #566073; font-size: 12px; }
QLabel#who { color: #F3F6FB; font-size: 13.5px; font-weight: 500; }
QLabel#what { color: #8F98AB; font-size: 12px; }
QLineEdit {
    color: #F3F6FB; border: 1px solid rgba(255, 255, 255, 17);
    background: rgba(255, 255, 255, 8); border-radius: 8px;
    padding: 5px 8px; selection-background-color: rgba(56, 189, 248, 96);
}
QLineEdit#capture { border-radius: 12px; padding: 9px 12px; font-size: 12px; }
QLineEdit#capture:focus {
    background: rgba(255, 255, 255, 15); border-color: rgba(56, 189, 248, 128);
}
QLineEdit#nameEntry {
    background: transparent; border: none;
    border-bottom: 1px dashed rgba(56, 189, 248, 128);
    border-radius: 0; padding: 1px 0 4px; font-size: 13.5px; font-weight: 500;
}
QLineEdit#nameEntry:focus { border-bottom: 1px solid #38BDF8; }
QLabel#ocrBadge {
    color: #38BDF8; background: rgba(56, 189, 248, 36);
    border-radius: 4px; padding: 1px 4px; font-size: 9.5px;
}
QPushButton, QToolButton { border: none; background: transparent; font-weight: 400; }
QToolButton#keyButton, QToolButton#chrome {
    color: #8F98AB; border-radius: 8px; padding: 5px 8px; font-size: 11.5px;
}
QToolButton#keyButton:hover, QToolButton#keyButton:focus,
QToolButton#chrome:hover, QToolButton#chrome:focus { background: rgba(255, 255, 255, 18); color: #F3F6FB; }
QFrame#keyPanel { background: rgba(0, 0, 0, 86); border-radius: 12px; }
QLabel#keyCaption { color: #8F98AB; font-size: 10px; }
QKeySequenceEdit {
    color: #F3F6FB; background: rgba(255, 255, 255, 8);
    border: 1px solid rgba(255, 255, 255, 28); border-radius: 6px;
    font-family: "JetBrains Mono", "Cascadia Mono", "Consolas"; font-size: 12px;
}
QKeySequenceEdit QLineEdit {
    background: transparent; border: none; padding: 4px;
    font-family: "JetBrains Mono", "Cascadia Mono", "Consolas"; font-size: 12px;
}
QPushButton#complete {
    color: #38BDF8; background: rgba(56, 189, 248, 24);
    border: 1px solid rgba(56, 189, 248, 64); border-radius: 7px; padding: 5px 9px;
}
QPushButton#complete:hover { background: rgba(56, 189, 248, 36); }
QPushButton#cancel { color: #8F98AB; padding: 5px 2px; }
QPushButton#cancel:hover { color: #F3F6FB; }
QLabel#keyError { color: #F87171; font-size: 11px; }
QFrame#activeCard, QFrame#closedCard {
    background: rgba(255, 255, 255, 8);
    border: 1px solid rgba(255, 255, 255, 17); border-radius: 15px;
}
QFrame#activeCard[urgency="yellow"], QFrame#closedCard[urgency="yellow"] {
    background: rgba(251, 191, 36, 12); border-color: rgba(251, 191, 36, 36);
}
QFrame#activeCard[urgency="red"], QFrame#closedCard[urgency="red"] {
    background: rgba(248, 113, 113, 14); border-color: rgba(248, 113, 113, 41);
}
QFrame#activeCard:hover, QFrame#closedCard:hover {
    background: rgba(255, 255, 255, 16); border-color: rgba(255, 255, 255, 33);
}
QFrame#ageAnchor { border: none; border-right: 1px solid rgba(255, 255, 255, 17); }
QLabel#dayValue {
    color: #38BDF8; font-size: 21px; font-weight: 600;
    font-family: "JetBrains Mono", "Cascadia Mono", "Consolas";
}
QLabel#dayValue[urgency="yellow"] { color: #FBBF24; }
QLabel#dayValue[urgency="red"] { color: #F87171; }
QLabel#dayUnit { color: #566073; font-size: 10px; }
QLabel#scaleEnd {
    color: #566073; font-size: 9.5px;
    font-family: "JetBrains Mono", "Cascadia Mono", "Consolas";
}
QPushButton#reply {
    color: #8F98AB; background: rgba(255, 255, 255, 12);
    border: 1px solid rgba(255, 255, 255, 17); border-radius: 8px;
    padding: 0 9px; font-size: 11.5px;
}
QPushButton#reply:hover, QPushButton#reply:focus {
    color: #38BDF8; background: rgba(56, 189, 248, 36);
    border-color: rgba(56, 189, 248, 115);
}
QToolButton#drawer { color: #8F98AB; font-size: 11.5px; text-align: left; padding: 4px 0; }
QToolButton#drawer:hover, QToolButton#drawer:focus { color: #F3F6FB; }
QLabel#settleHint { color: #566073; font-size: 11.5px; }
QFrame#divider { background: rgba(255, 255, 255, 17); border: none; }
QScrollArea, QWidget#scrollContent { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 5px; margin: 0; }
QScrollBar::handle:vertical { background: rgba(255, 255, 255, 36); min-height: 24px; border-radius: 2px; }
QScrollBar::handle:vertical:hover { background: rgba(56, 189, 248, 115); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
"""

_COLORS = {"normal": "#38BDF8", "yellow": "#FBBF24", "red": "#F87171"}


class ReplyNotice(QWidget):
    """One passive reply strip; text stays in memory and no Shell toast is used."""
    clicked = Signal()

    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setWindowTitle("等回音 · 回复提醒")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        font = QFont()
        font.setFamilies(["Inter", "Segoe UI Variable", "Microsoft YaHei UI"])
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.Medium)
        font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        self.setFont(font)
        self.setStyleSheet("""
            QFrame#replyStrip { background: rgba(12, 15, 21, 245);
                border: 1px solid rgba(56, 189, 248, 100); border-radius: 14px; }
            QLabel { color: #F3F6FB; background: transparent; border: none; }
        """)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        panel = QFrame()
        panel.setObjectName("replyStrip")
        panel.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        outer.addWidget(panel)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 12, 16, 12)
        self.caption = QLabel()
        self.caption.setTextFormat(Qt.TextFormat.PlainText)
        self.caption.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.caption)
        self.hint = QLabel()
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        self.hint.setStyleSheet("color: #38BDF8; font-size: 11px;")
        self.hint.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.hint)
        self.set_disposition_keys("Ctrl+Alt+W", "Ctrl+Alt+D")
        self.expiry = QTimer(self)
        self.expiry.setSingleShot(True)
        self.expiry.setTimerType(Qt.TimerType.PreciseTimer)
        self.expiry.setInterval(5000)
        self.expiry.timeout.connect(self.hide)

    def set_disposition_keys(self, keep, replied):
        text = f"{keep} 继续等 · {replied} 已回"
        self.hint.setText(text)
        self.hint.setToolTip(text)

    def show_message(self, text):
        self.caption.setText(text)
        screen = QApplication.primaryScreen()
        if screen:
            area = screen.availableGeometry()
            self.setFixedSize(min(360, max(1, area.width()-32)), min(106, max(1, area.height()-32)))
            self.move(area.right()-self.width()-15, area.bottom()-self.height()-15)
        else:
            self.setFixedSize(360, 106)
        self.show()  # Deliberately no raise_(), activateWindow() or setFocus().
        self.expiry.start()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.rect().contains(event.position().toPoint()):
                self.hide()
                self.clicked.emit()
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def hideEvent(self, event):
        self.expiry.stop()
        super().hideEvent(event)


def _icon(shape, color="#8F98AB"):
    """Small vector glyphs rendered at multiple resolutions for per-monitor DPI."""
    icon = QIcon()
    for scale in (1, 2, 3):
        image = QPixmap(24 * scale, 24 * scale)
        image.fill(Qt.GlobalColor.transparent)
        p = QPainter(image)
        p.scale(scale, scale)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(color), 1.65, Qt.PenStyle.SolidLine,
                   Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        if shape == "hide":
            p.drawLine(QPointF(5.8, 12), QPointF(18.2, 12))
        elif shape in ("closed", "open"):
            path = QPainterPath()
            points = ((9, 7), (14, 12), (9, 17)) if shape == "closed" else ((6.5, 9.5), (12, 15), (17.5, 9.5))
            path.moveTo(*points[0])
            path.lineTo(*points[1])
            path.lineTo(*points[2])
            p.drawPath(path)
        p.end()
        image.setDevicePixelRatio(scale)
        icon.addPixmap(image)
    return icon


def _plain(text="", name=None):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    if name:
        label.setObjectName(name)
    return label


def _entry(placeholder="", name=None):
    field = QLineEdit()
    field.setMaxLength(2_147_483_647)
    field.setPlaceholderText(placeholder)
    field.setAcceptDrops(False)
    palette = field.palette()
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#566073"))
    field.setPalette(palette)
    if name:
        field.setObjectName(name)
    return field


def _button(text, name):
    button = QPushButton(text)
    button.setObjectName(name)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def _layout(layout, margins=(0, 0, 0, 0), spacing=0):
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return layout


def _set_urgency(widget, urgency):
    if widget.property("urgency") != urgency:
        widget.setProperty("urgency", urgency)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


def _thumbnail(label, image):
    pix = QPixmap()
    if image and pix.loadFromData(image):
        label.setPixmap(pix)
        label.show()
    else:
        label.clear()
        label.hide()


class _Title(QLabel):
    doubleClicked = Signal()
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self._preview = ""
        self._double = False
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def set_caption(self, value):
        self._preview = " ".join(value[:1024].splitlines())
        if len(value) > 1024:
            self._preview += "…"
        self.setToolTip("")  # Tooltips must never interpret captured markup as rich text.
        self._elide()

    def _elide(self):
        self.setText(self.fontMetrics().elidedText(self._preview, Qt.TextElideMode.ElideRight,
                                                  max(0, self.contentsRect().width())))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._double = True
            self.doubleClicked.emit()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._double = False
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            if not self._double and self.rect().contains(event.position().toPoint()):
                self.clicked.emit()
            self._double = False
            event.accept()
        else:
            super().mouseReleaseEvent(event)



class _Grip(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(36, 12)
        self.setProperty("moveWindow", True)
        self.hovered = False

    def enterEvent(self, event):
        self.hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(56, 189, 248, 115) if self.hovered else QColor(255, 255, 255, 36))
        painter.drawRoundedRect(QRectF(0, (self.height()-3.5)/2, 36, 3.5), 1.75, 1.75)


class _WaveScale(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(94, 14)
        self.days = 0
        self.urgency = "normal"

    def set_days(self, days, urgency):
        if (self.days, self.urgency) != (days, urgency):
            self.days, self.urgency = days, urgency
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        head = max(1, min(14, self.days if self.days > 0 else 1))
        for index in range(14):
            color = QColor(255, 255, 255, 19)
            height = 6 if index+1 in (3, 7) else 4
            if index < head:
                color = QColor(_COLORS[self.urgency])
                color.setAlphaF(.28 + .65 * index / max(1, head-1))
                height = 6 if self.urgency == "normal" else 7
            if index == head-1:
                color.setAlpha(255)
                height = 11
            painter.setBrush(color)
            painter.drawRoundedRect(QRectF(index*7, (self.height()-height)/2, 3, height), 1.5, 1.5)


class _Photo(QLabel):
    """Show the whole image within the available space without taking focus."""
    def __init__(self, board, card_id):
        super().__init__()
        self.board, self.card_id = board, card_id
        self.preview = None
        self.data = None
        self.hovered = False
        self.setFixedSize(34, 34)
        self.setObjectName("photo")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.timeout.connect(self.open_preview)
        self.dismiss = QTimer(self)
        self.dismiss.setSingleShot(True)
        self.dismiss.timeout.connect(self._outside)

    def update_image(self, data):
        if data != self.data:
            self.data = data
            _thumbnail(self, data)

    def open_preview(self):
        if not self.isVisible() or not self.data:
            return
        pix = QPixmap()
        if not pix.loadFromData(self.board.load_picture(self.card_id)):
            return
        if self.preview is None:
            self.preview = QScrollArea(self)
            self.preview.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                                        Qt.WindowDoesNotAcceptFocus)
            self.preview.setAttribute(Qt.WA_ShowWithoutActivating)
            self.preview.setFocusPolicy(Qt.NoFocus)
            self.preview.setStyleSheet("QScrollArea { background: #0C0F15; border: 1px solid #38505F; }")
            self.preview.installEventFilter(self)
        label = QLabel()
        label.setPixmap(pix)
        label.setScaledContents(True)
        pos = self.mapToGlobal(QPoint(0, 0))
        area = self.screen().availableGeometry()
        left, right = pos.x() - area.left(), area.right() - pos.x() - self.width()
        width = min(pix.width() + 18, max(80, max(left, right) - 4), area.width())
        height = min(pix.height() + 18, area.height() - 8)
        fitted = pix.size().scaled(QSize(max(1, width-4), max(1, height-4)), Qt.KeepAspectRatio)
        label.resize(fitted)
        self.preview.setWidget(label)
        width, height = fitted.width() + 4, fitted.height() + 4
        x = pos.x() - width - 2 if left >= right else pos.x() + self.width() + 2
        self.preview.setGeometry(max(area.left(), min(x, area.right()-width+1)),
                                 max(area.top(), min(pos.y(), area.bottom()-height+1)),
                                 width, height)
        self.preview.show()

    def enterEvent(self, event):
        self.hovered = True
        self.update()
        self.dismiss.stop()
        if not (self.preview and self.preview.isVisible()):
            self.delay.start(150)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hovered = False
        self.update()
        self.delay.stop()
        self.dismiss.start(180)
        super().leaveEvent(event)

    def _outside(self):
        if self.preview and not self.underMouse() and not self.preview.underMouse():
            self.close_preview()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Leave:
            self.dismiss.start(180)
        elif event.type() == QEvent.Type.Enter:
            self.dismiss.stop()
        return False

    def close_preview(self):
        if self.preview:
            self.preview.hide()
            self.preview.deleteLater()
            self.preview = None

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.delay.stop()
            if self.preview and self.preview.isVisible():
                self.close_preview()
            else:
                self.open_preview()
            event.accept()
        else:
            super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        rectangle = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        path = QPainterPath()
        path.addRoundedRect(rectangle, 8, 8)
        painter.fillPath(path, QColor(255, 255, 255, 8))
        pixmap = self.pixmap()
        if pixmap is not None and not pixmap.isNull():
            side = min(pixmap.width(), pixmap.height())
            source = QRectF((pixmap.width()-side)/2, (pixmap.height()-side)/2, side, side)
            painter.save()
            painter.setClipPath(path)
            painter.drawPixmap(rectangle, pixmap, source)
            painter.restore()
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor("#38BDF8") if self.hovered else QColor(255, 255, 255, 28), 1))
        painter.drawRoundedRect(rectangle, 8, 8)

    def hideEvent(self, event):
        self.delay.stop()
        self.dismiss.stop()
        self.close_preview()
        super().hideEvent(event)


class _CardRow(QFrame):
    def __init__(self, board, card):
        super().__init__()
        self.board = board
        self.open_delay = QTimer(self)
        self.open_delay.setSingleShot(True)
        self.open_delay.timeout.connect(self.open_source)
        closed = card.closed_on is not None
        self.setObjectName("closedCard" if closed else "activeCard")
        outer = _layout(QVBoxLayout(self), (12, 12, 12, 10), 8)
        row = _layout(QHBoxLayout(), spacing=12)
        outer.addLayout(row)
        self.anchor = QFrame()
        self.anchor.setObjectName("ageAnchor")
        self.anchor.setFixedWidth(46)
        anchor = _layout(QVBoxLayout(self.anchor), (0, 0, 9, 0), 1)
        anchor.setAlignment(Qt.AlignCenter)
        self.age = _plain(name="dayValue")
        self.age.setAlignment(Qt.AlignCenter)
        anchor.addWidget(self.age)
        unit = _plain("天", "dayUnit")
        unit.setAlignment(Qt.AlignCenter)
        anchor.addWidget(unit)
        row.addWidget(self.anchor)
        words = _layout(QVBoxLayout(), spacing=3)
        row.addLayout(words, 1)
        self.title = _Title()
        self.title.setObjectName("who")
        self.title.setMinimumHeight(20)
        words.addWidget(self.title)
        self.editor = QWidget()
        editor = _layout(QHBoxLayout(self.editor), spacing=5)
        self.entry = _entry("等谁？（敲名字回车）", "nameEntry")
        self.entry.setAccessibleName("等谁")
        editor.addWidget(self.entry, 1)
        self.ocr_badge = _plain("OCR", "ocrBadge")
        self.ocr_badge.setFixedHeight(16)
        editor.addWidget(self.ocr_badge)
        words.addWidget(self.editor)
        self.entry.setVisible(not closed and not card.who)
        self.editor.setVisible(not closed and not card.who)
        self.entry.returnPressed.connect(self.commit)
        self.source = _Title()
        self.source.setObjectName("what")
        self.source.setMinimumHeight(17)
        words.addWidget(self.source)
        if not closed:
            self.title.clicked.connect(self.schedule_open)
            self.source.clicked.connect(self.schedule_open)
            self.title.doubleClicked.connect(self.edit)
            self.source.doubleClicked.connect(self.edit)
        action_box = QWidget()
        action_box.setFixedWidth(34 if closed else 86)
        actions = _layout(QHBoxLayout(action_box), spacing=8)
        self.photo = _Photo(board, card.id)
        actions.addWidget(self.photo)
        if not closed:
            reply = _button("已回", "reply")
            reply.setFixedSize(44, 30)
            reply.clicked.connect(lambda: board.replied.emit(card.id))
            actions.addWidget(reply)
        row.addWidget(action_box, 0, Qt.AlignVCenter)
        scale = _layout(QHBoxLayout(), (58, 0, 0, 0), 0)
        self.wave = _WaveScale()
        scale.addWidget(self.wave)
        scale.addStretch(1)
        scale.addWidget(_plain("14d", "scaleEnd"))
        outer.addLayout(scale)
        self.refresh(card)

    def refresh(self, card):
        self.card = card
        self.photo.update_image(card.thumbnail)
        if not card.who and not self.entry.isModified() and self.entry.text() != card.candidate:
            self.entry.setText(card.candidate)
        self.title.set_caption(card.who or "等谁？")
        self.title.setVisible(self.entry.isHidden())
        self.editor.setVisible(not self.entry.isHidden())
        self.ocr_badge.setVisible(not self.entry.isHidden() and not card.who)
        self.source.set_caption(card.what or card.source_text)
        self.source.setToolTip("<pre>" + escape(card.source_text) + "</pre>" if card.source_text else "")
        self.source.setVisible(bool(card.what or card.source_text))
        days, urgency = card.days(), card.color()
        self.age.setText(f"{days:02d}")
        self.age.setAccessibleName(f"已等 {days} 天")
        _set_urgency(self.age, urgency)
        _set_urgency(self, urgency)
        self.wave.set_days(days, urgency)

    def edit(self):
        self.open_delay.stop()
        if not self.card.who:
            self.entry.setFocus()
            return
        self.entry.setText(" ".join(filter(None, (self.card.who, self.card.what))))
        self.editor.show()
        self.entry.show()
        self.ocr_badge.hide()
        self.title.hide()
        self.entry.setFocus()
        self.entry.selectAll()

    def commit(self):
        self.open_delay.stop()
        value = self.entry.text().strip()
        if value:
            self.entry.hide()
            self.editor.hide()
            self.ocr_badge.hide()
            self.board.named.emit(self.card.id, value)
            self.board.focus_entry()

    def schedule_open(self):
        if self.card.closed_on is None and (not self.card.who or self.entry.isHidden()):
            self.open_delay.start(QApplication.doubleClickInterval())

    def open_source(self):
        if self.isVisible() and self.card.closed_on is None and (not self.card.who or self.entry.isHidden()):
            self.board.openRequested.emit(self.card.id)

    def hideEvent(self, event):
        self.open_delay.stop()
        super().hideEvent(event)


def _scroll():
    area = QScrollArea()
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setAcceptDrops(False)
    area.viewport().setAutoFillBackground(False)
    area.viewport().setAcceptDrops(False)
    content = QWidget()
    content.setObjectName("scrollContent")
    layout = _layout(QVBoxLayout(content), spacing=8)
    layout.setAlignment(Qt.AlignmentFlag.AlignTop)
    area.setWidget(content)
    return area, layout


class Board(QWidget):
    submitted = Signal(str)
    captured = Signal(object)
    keysRequested = Signal()
    keysSaved = Signal(str, str, str, str)
    messengerKeysSaved = Signal(str, str, str, str, str)
    keysCancelled = Signal()
    replied = Signal(int)
    named = Signal(int, str)
    openRequested = Signal(int)
    sourceRequested = Signal(object)

    def __init__(self, load_picture, *, messenger=False):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle("等回音")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        font = QFont()
        font.setFamilies(["Inter", "Segoe UI Variable", "Microsoft YaHei UI"])
        font.setPixelSize(12)
        font.setWeight(QFont.Normal)
        font.setStyleStrategy(QFont.PreferAntialias)
        self.setFont(font)
        self.setStyleSheet(_STYLE)
        self.load_picture = load_picture
        self._dragging = False
        self._positioned = False
        self._rows = {}
        self._closed = []
        self._rendered_closed = None
        self.resize(520, 600)
        outer = _layout(QVBoxLayout(self), (6, 6, 6, 6))
        self.panel = QFrame()
        self.panel.setObjectName("mainPanel")
        self.panel.setProperty("moveWindow", True)
        outer.addWidget(self.panel)
        content = _layout(QVBoxLayout(self.panel), (16, 8, 16, 14), 10)
        content.addWidget(_Grip(), 0, Qt.AlignHCenter)
        header = QWidget()
        header.setProperty("moveWindow", True)
        bar = _layout(QHBoxLayout(header), spacing=7)
        dot = _plain(name="statusDot")
        dot.setFixedSize(6, 6)
        dot.setProperty("moveWindow", True)
        bar.addWidget(dot)
        self.heading = _plain("等回音", "title")
        self.heading.setProperty("moveWindow", True)
        bar.addWidget(self.heading)
        self.waiting_count = _plain("· 0 待回", "waitingCount")
        self.waiting_count.setProperty("moveWindow", True)
        bar.addWidget(self.waiting_count)
        bar.addStretch(1)
        self.key_button = QToolButton()
        self.key_button.setObjectName("keyButton")
        self.key_button.setText("快捷键")
        self.key_button.setCursor(Qt.PointingHandCursor)
        self.key_button.clicked.connect(self.keysRequested)
        bar.addWidget(self.key_button)
        hide = self._tool("hide", "收起到托盘（Esc）")
        hide.clicked.connect(self.hide)
        bar.addWidget(hide)
        content.addWidget(header)
        self.key_panel = QFrame()
        self.key_panel.setObjectName("keyPanel")
        keys = _layout(QGridLayout(self.key_panel), (10, 10, 10, 10), 6)
        self.edits = []
        captions = ["呼出", "截屏", "继续等", "已回"]
        if messenger:
            captions[:2] = ["写信", "识字"]
            captions.append("收信")
        for caption in captions:
            edit = QKeySequenceEdit()
            edit.setAttribute(Qt.WA_StyledBackground, True)
            edit.setMaximumSequenceLength(1)
            edit.setMinimumWidth(0)
            edit.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            edit.setFixedHeight(30)
            edit.setAccessibleName(caption + "快捷键")
            self.edits.append(edit)
        for position, index in enumerate([1, 0, 2, 3] + ([4] if messenger else [])):
            caption = captions[index]
            row, column = divmod(position, 2)
            keys.addWidget(_plain(caption, "keyCaption"), row, column * 2)
            keys.addWidget(self.edits[index], row, column * 2 + 1)
        keys.setColumnStretch(1, 1)
        keys.setColumnStretch(3, 1)
        save = _button("完成", "complete")
        saved = self.messengerKeysSaved if messenger else self.keysSaved
        save.clicked.connect(lambda: saved.emit(*(f.keySequence().toString(QKeySequence.PortableText) for f in self.edits)))
        cancel = _button("取消", "cancel")
        cancel.clicked.connect(self.keysCancelled)
        actions = _layout(QHBoxLayout(), spacing=6)
        actions.addStretch(1)
        actions.addWidget(save)
        actions.addWidget(cancel)
        keys.addLayout(actions, 2, 2 if messenger else 0, 1, 2 if messenger else 4)
        content.addWidget(self.key_panel)
        self.key_panel.hide()
        self.key_error = _plain("", "keyError")
        self.key_error.setWordWrap(True)
        content.addWidget(self.key_error)
        self.key_error.hide()
        pane = _layout(QVBoxLayout(), spacing=10)
        content.addLayout(pane, 1)
        self.input = _entry("输入、Ctrl+V 粘贴或拖入截图/文字，回车记录", "capture")
        self.input.setMinimumHeight(40)
        self.input.setAccessibleName("输入等待回复的事")
        self.input.returnPressed.connect(self._submit)
        pane.addWidget(self.input)
        self.list_pages = QStackedWidget()
        self.active_scroll, self.items_layout = _scroll()
        self.empty = _plain("还没有等待回复的事", "empty")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.list_pages.addWidget(self.empty)
        self.list_pages.addWidget(self.active_scroll)
        pane.addWidget(self.list_pages, 1)
        line = QFrame()
        line.setObjectName("divider")
        line.setFixedHeight(1)
        pane.addWidget(line)
        self.drawer = QToolButton()
        self.drawer.setObjectName("drawer")
        self.drawer.setCursor(Qt.CursorShape.PointingHandCursor)
        self.drawer.setCheckable(True)
        self.drawer.setText("已完结 · 0 ▾")
        self.drawer.setAccessibleName("已完结")
        self.drawer.toggled.connect(self._toggle_drawer)
        footer = _layout(QHBoxLayout(), spacing=8)
        footer.addWidget(self.drawer)
        footer.addStretch(1)
        footer.addWidget(_plain("第 15 天自动沉底", "settleHint"))
        pane.addLayout(footer)
        self.archive_scroll, self.archive_layout = _scroll()
        self.archive_scroll.setMaximumHeight(184)
        pane.addWidget(self.archive_scroll)
        self.archive_scroll.hide()
        self.setFocusProxy(self.input)
        QApplication.instance().installEventFilter(self)

    @staticmethod
    def _tool(shape, name):
        button = QToolButton()
        button.setObjectName("chrome")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setIcon(_icon(shape))
        button.setIconSize(QSize(20, 20))
        button.setFixedSize(26, 26)
        button.setAccessibleName(name)
        button.setToolTip(name)
        return button

    def _submit(self):
        text = self.input.text().strip()
        if text:
            self.submitted.emit(text)
            self.input.clear()

    def set_items(self, active, archived):
        self.waiting_count.setText(f"· {len(active)} 待回")
        active_ids = {card.id for card in active}
        for key in self._rows.keys() - active_ids:
            widget = self._rows.pop(key)
            self.items_layout.removeWidget(widget)
            widget.hide()
            widget.deleteLater()
        for index, card in enumerate(active):
            row = self._rows.get(card.id)
            if row is None:
                row = self._rows[card.id] = _CardRow(self, card)
            else:
                row.refresh(card)
            if self.items_layout.indexOf(row) != index:
                self.items_layout.insertWidget(index, row)
        self.list_pages.setCurrentWidget(self.active_scroll if active_ids else self.empty)
        self._closed = archived
        arrow = "▴" if self.drawer.isChecked() else "▾"
        self.drawer.setText(f"已完结 · {len(archived)} {arrow}")
        if self.drawer.isChecked():
            self._render_archive()

    def _toggle_drawer(self, expanded):
        self.drawer.setText(f"已完结 · {len(self._closed)} " + ("▴" if expanded else "▾"))
        if expanded:
            self._render_archive()
        self.archive_scroll.setVisible(expanded)

    def _render_archive(self):
        if self._rendered_closed == self._closed:
            return
        while self.archive_layout.count():
            old = self.archive_layout.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        if self._closed:
            for card in self._closed:
                self.archive_layout.addWidget(_CardRow(self, card))
        else:
            self.archive_layout.addWidget(_plain("暂无已完结记录", "configLabel"))
        self._rendered_closed = list(self._closed)
        self.archive_scroll.setFixedHeight(min(184, max(28, self.archive_layout.sizeHint().height() + 2)))

    def summon(self):
        if not self._positioned:
            screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
            if screen:
                area = screen.availableGeometry()
                self.resize(min(self.width(), area.width()), min(self.height(), area.height()))
                self.move(max(area.left(), area.right() - self.width() - 24),
                          area.top() + max(0, min(60, area.height() - self.height())))
            self._positioned = True
        self.show()
        self.raise_()
        self.activateWindow()
        self.focus_entry()

    def refresh_preview(self, card_id):
        row = self._rows.get(card_id)
        if row and row.photo.preview and row.photo.preview.isVisible():
            row.photo.open_preview()

    def focus_entry(self, card_id=None):
        if not self.isVisible():
            return
        row = self._rows.get(card_id)
        if row is None:
            row = next((r for r in self._rows.values() if r.entry.isVisible()), None)
        if row is None:
            self.input.setFocus(Qt.FocusReason.ShortcutFocusReason)
        else:
            self.active_scroll.ensureWidgetVisible(row)
            row.entry.setFocus(Qt.FocusReason.OtherFocusReason)

    def prompt(self, card_id):
        self.activateWindow()
        self.focus_entry(card_id)
        QTimer.singleShot(0, lambda: self.focus_entry(card_id) if card_id in self._rows
                          and not self._rows[card_id].entry.isHidden() else None)

    def open_keys(self, keys):
        for field, key in zip(self.edits, keys):
            field.setKeySequence(QKeySequence.fromString(key.replace("Win+", "Meta+"), QKeySequence.PortableText))
        self.key_error.hide()
        self.key_panel.show()
        self.edits[1].setFocus()

    def record_registered_key(self, key):
        focus = QApplication.focusWidget()
        if self.key_panel.isVisible() and self.isActiveWindow() and focus:
            for field in self.edits:
                if field is focus or field.isAncestorOf(focus):
                    field.setKeySequence(QKeySequence.fromString(key.replace("Win+", "Meta+"), QKeySequence.PortableText))
                    return True
        return False

    def close_keys(self):
        self.key_panel.hide()
        self.key_error.hide()

    def key_message(self, text):
        self.key_error.setText(text)
        self.key_error.setVisible(bool(text))

    def hideEvent(self, event):
        self.close_keys()
        super().hideEvent(event)

    def nativeEvent(self, event_type, message):
        try:
            msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
            if msg.message == 0x21:  # WM_MOUSEACTIVATE: still before Qt takes focus.
                self.sourceRequested.emit(None)
            elif msg.message == 0x06 and msg.wParam & 0xffff and msg.lParam:
                self.sourceRequested.emit(int(msg.lParam))  # WM_ACTIVATE: previous HWND.
        except (TypeError, ValueError, OSError):
            pass
        return False, 0  # Leave processing to Qt/Windows; QWidget has no native handler.

    def closeEvent(self, event):
        event.ignore()
        self.hide()

    def changeEvent(self, event):
        if event.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            for row in self._rows.values():
                row.open_delay.stop()
        super().changeEvent(event)

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind not in (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress):
            return False
        if not isinstance(obj, QWidget) or obj.window() is not self or not self.isVisible():
            return False
        for row in self._rows.values():
            if kind == QEvent.Type.KeyPress or obj not in (row.title, row.source):
                row.open_delay.stop()
        if kind == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Escape:
                self.hide()
                return True
            if self.key_panel.isVisible():
                return False
            if event.matches(QKeySequence.StandardKey.Paste):
                return self._paste(obj)
        elif event.button() == Qt.MouseButton.LeftButton:
            interactive = isinstance(obj, (QLineEdit, QPushButton, QToolButton, QKeySequenceEdit, QScrollBar, _Photo, _Title))
            if not interactive and obj.objectName() != "qt_scrollarea_vcontainer":
                self.input.setFocus(Qt.FocusReason.MouseFocusReason)
                if self.windowHandle():
                    if self.windowHandle().startSystemMove():
                        return True
        return False

    def _paste(self, receiver):
        self.sourceRequested.emit(None)
        mime = QApplication.clipboard().mimeData()
        if mime is None or not accepts_mime(mime):
            return False
        items = read_mime(mime)
        for item in items:
            if not item.is_image and not is_long_text(item.text):
                field = receiver if isinstance(receiver, QLineEdit) else self.input
                field.setFocus()
                field.insert(item.text)
            else:
                self.captured.emit(item)
        return bool(items)

    def _set_dragging(self, active):
        if active != self._dragging:
            self._dragging = active
            self.panel.setProperty("dropActive", active)
            self.panel.style().unpolish(self.panel)
            self.panel.style().polish(self.panel)
            self.update()

    def dragEnterEvent(self, event):
        self._accept_drag(event)

    def dragMoveEvent(self, event):
        self._accept_drag(event)

    def _accept_drag(self, event):
        supported = accepts_mime(event.mimeData())
        if supported and not self._dragging:
            self.sourceRequested.emit(None)
        self._set_dragging(supported)
        if supported:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._set_dragging(False)
        event.accept()

    def dropEvent(self, event):
        self.sourceRequested.emit(None)
        self._set_dragging(False)
        mime = event.mimeData()
        items = read_mime(mime) if accepts_mime(mime) else []
        if not items:
            event.ignore()
            return
        if event.proposedAction() in (Qt.DropAction.MoveAction, Qt.DropAction.TargetMoveAction):
            # A move source may remove its files as soon as the drop returns.
            paths = {item.image_path for item in items if item.image_path}
            if any(url.isLocalFile() and url.toLocalFile() not in paths for url in mime.urls()):
                event.ignore()
                return
            try:
                items = [Capture(qimage=read_image(item)) if item.image_path else item for item in items]
            except (OSError, ValueError, RuntimeError, MemoryError):
                event.ignore()
                return
        event.acceptProposedAction()
        for item in items:
            self.captured.emit(item)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(Qt.NoBrush)
        rectangle = QRectF(self.panel.geometry())
        for spread, alpha in ((4, 8), (2, 16), (1, 28)):
            painter.setPen(QPen(QColor(0, 0, 0, alpha), 2))
            painter.drawRoundedRect(rectangle.adjusted(-spread, -spread, spread, spread), 22+spread, 22+spread)
