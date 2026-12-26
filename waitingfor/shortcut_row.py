"""Paint the shortcut as physical keys while Qt handles native key recording."""
from math import cos, pi, sin

from PySide6.QtCore import Qt, QRectF, QPointF, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from PySide6.QtWidgets import QKeySequenceEdit, QLineEdit, QSizePolicy, QStyle, QWidget

from .motion import ink, pen
from .stationery import box, blossom


def _keys(text):
    # Only split modifiers. The last key may itself be a plus sign.
    parts = []
    while "+" in text:
        prefix, _, rest = text.partition("+")
        if prefix not in ("Ctrl", "Meta", "Shift", "Alt", "Win", "Num"):
            break
        parts.append("Win" if prefix == "Meta" else prefix)
        text = rest
    return parts + [text]


def _write(q, t):
    ink(q, "M6 5 L25 5 Q27 5 27 7 L27 30 Q27 32 25 32 L6 32 Q4 32 4 30 L4 7 Q4 5 6 5 Z",
        "#fffef8", "#995546", 1.8)
    ink(q, "M9 11 L19 11 M9 16 L15 16", Qt.NoBrush, "#cd9470", 1.8)
    x = 17 - 7*sin(pi*t)**2
    ink(q, f"M9 25 L{x} 25", Qt.NoBrush, "#b2323b", 2)
    q.translate(x, 25 - 1.5*sin(4*pi*t))
    ink(q, "M0 0 L1 -6 L13 -18 Q15 -20 17 -18 L18 -17 Q20 -15 18 -13 L6 -1 Z",
        "#e85c45", "#883739", 1.6)
    ink(q, "M1 -1 L2 -5 L5 -2 Z", "#ffe4ae")
    ink(q, "M11 -15 L15 -11", Qt.NoBrush, "#ffdb86", 2)


def _scan(q, t):
    ink(q, "M4 12 L4 5 L11 5 M25 5 L32 5 L32 12 M32 24 L32 31 L25 31 M11 31 L4 31 L4 24",
        Qt.NoBrush, "#ac383a", 2.5)
    q.setPen(Qt.NoPen)
    q.setBrush(QColor("#854944"))
    q.drawEllipse(QPointF(13, 14), 3.7, 3.7)
    ink(q, "M6.8 25 Q7 19 13 19 Q19 19 19.2 25 Z", "#854944")
    ink(q, "M22 14 L28 14 M22 19 L28 19 M22 24 L26 24", Qt.NoBrush, "#bd8251", 1.8)
    if 0 < t < 1:
        q.setOpacity(min(1, t*8, (1-t)*8))
        box(q, 2, 17-12*cos(2*pi*t), 32, 2.4, 1, "#ef6046")


def _wait(q, t):
    q.translate(18, 18)
    q.rotate(90*(1-cos(pi*min(1, t*1.45))))
    ink(q, "M-9 -13 Q-9 -4 -2 0 Q-9 4 -9 13 L9 13 Q9 4 2 0 Q9 -4 9 -13 Z",
        "#fffbef", "#99592d", 1.9)
    ink(q, "M-10.5 -14 L10.5 -14 M-10.5 14 L10.5 14", Qt.NoBrush, "#81422c", 3)
    # Both end poses share the same silhouette when the glass has turned.
    ink(q, "M-7 -10 L7 -10 Q6 -5 0 -2 Q-6 -5 -7 -10 Z M-7 10 Q-6 5 0 2 Q6 5 7 10 Z", "#efa329")
    ink(q, "M0 -1 L0 1", Qt.NoBrush, "#dc8a23", 1.6)


def _replied(q, t):
    box(q, 3, 7, 27, 21, 3, "#ffdfac", "#9c6041")
    ink(q, "M4 26 L15 16 L27 26", Qt.NoBrush, "#be7c53", 1.5)
    ink(q, "M4 9 L14 17 Q16.5 19 19 17 L29 9", "#fff8df", "#9c6041", 1.8)
    q.translate(25, 24)
    q.scale(1+.10*sin(2*pi*t), 1+.10*sin(2*pi*t))
    q.setPen(pen("#fffaf2", 1.4))
    q.setBrush(QColor("#358366"))
    q.drawEllipse(QPointF(), 10, 10)
    q.setClipRect(QRectF(-7, -6, 14*(1-sin(pi*t)**4), 12))
    ink(q, "M-5 0 L-1.6 3.5 L5 -3.4", Qt.NoBrush, "#ffffff", 2.5)


def _receive(q, t):
    ink(q, "M3 15 L16 5 Q18 3 20 5 L33 15 L33 30 L3 30 Z", "#932f39", "#922f38", 1.5)
    q.save()
    q.translate(0, 9*sin(pi*t)**2)
    box(q, 7, 3, 22, 19, 2, "#fffdf3", "#bc8151")
    ink(q, "M12 8 L24 8 M12 12 L21 12", Qt.NoBrush, "#c39266", 1.6)
    q.restore()
    ink(q, "M3 15 L18 23 L33 15 L33 29 Q33 32 30 32 L6 32 Q3 32 3 29 Z",
        "#dc5047", "#9e3034", 1.5)
    ink(q, "M5 30 L16 22 Q18 21 20 22 L31 30", "#c33c3e", "#a83539", 1.3)
    blossom(q, 18, 23, 4.3, "#ffda85")


ACTIONS = (("写信", _write), ("截图识字", _scan), ("继续等", _wait),
           ("标为已回", _replied), ("收信或收起", _receive))


class _KeyFace(QWidget):
    def __init__(self, edit, draw):
        super().__init__(edit)
        self.draw = draw
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(780)
        self.motion.setStartValue(0.)
        self.motion.setEndValue(1.)
        self.motion.valueChanged.connect(lambda _: self.update())

    def play(self):
        if self.style().styleHint(QStyle.SH_Widget_Animate):
            self.motion.start()
        self.update()

    def paintEvent(self, event):
        edit = self.parentWidget()
        focus = edit.hasFocus() or edit.line.hasFocus()
        hover = edit.underMouse()
        w, h = self.width(), self.height()
        with QPainter(self) as q:
            q.setRenderHint(QPainter.Antialiasing)
            q.fillRect(self.rect(), QColor("#fffaf2"))
            if focus or hover:
                box(q, 1, 1, w-2, h-2, 10, "#fff0dc" if focus else "#fff3e5",
                    "#ca715a" if focus else None)
            q.save()
            q.translate(10, (h-36)/2)
            self.draw(q, self.motion.currentValue())
            q.restore()
            keys = _keys(edit.line.text())
            font = QFont("Segoe UI")
            font.setWeight(QFont.DemiBold)
            for size in range(14, 8, -1):
                font.setPixelSize(size)
                metrics = QFontMetricsF(font)
                widths = [max(33, metrics.horizontalAdvance(k)+18) for k in keys]
                total = sum(widths)+18*(len(keys)-1)
                if total <= w-72:
                    break
            q.setFont(font)
            x, y = w-12-total, (h-30)/2
            for i, (key, width) in enumerate(zip(keys, widths)):
                if i:
                    q.setPen(pen("#b18771", 1.5))
                    q.drawLine(QPointF(x-13,y+14), QPointF(x-5,y+14))
                    q.drawLine(QPointF(x-9,y+10), QPointF(x-9,y+18))
                edge = "#c77960" if focus else "#d6b597"
                box(q,x,y+2,width,28,6,edge)
                box(q,x,y,width,28,6,"#fffef9",edge)
                q.setPen(QColor("#943131" if focus else "#573638"))
                q.drawText(QRectF(x,y,width,28),Qt.AlignCenter,key)
                x += width+18


class ShortcutEdit(QKeySequenceEdit):
    def __init__(self, caption, draw):
        super().__init__()
        self.setMaximumSequenceLength(1)
        self.setAccessibleName(caption+"快捷键")
        self.setToolTip(caption)
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        self.setFixedHeight(48)
        self.line = self.findChild(QLineEdit)
        self.line.setToolTip(caption)
        self.face = _KeyFace(self, draw)
        self.line.textChanged.connect(lambda _: self.face.update())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.face.setGeometry(self.rect())

    def enterEvent(self, event):
        super().enterEvent(event)
        self.face.play()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.face.update()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.MouseFocusReason):
            self.face.play()
        self.face.update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.face.update()
