"""Small, high-DPI action drawings. The button's accessible name is independent of its art."""
from functools import lru_cache
from math import cos, pi, sin

from PySide6.QtCore import Qt, QPointF, QSize, QVariantAnimation, QEasingCurve, QEvent
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QPushButton, QLabel, QStyle

from .motion import ink, pen
from .stationery import blossom


_STROKES={
    'done':'M7 12 L10.5 15.5 L17 9',
    'offline':'M3 3 L21 21 M5 9 Q1 11 3 16 Q4 18 8 18 L13 18 M9 5 Q16 2 18 10 Q23 10 21 16',
    'none':'M4 12 Q4 4 12 4 Q20 4 20 12 Q20 20 12 20 Q4 20 4 12 M6.5 17.5 L17.5 6.5',
    'close':'M6 6 L18 18 M18 6 L6 18',
    'back':'M11 5 L4 12 L11 19 M4 12 L21 12',
    'again':'M3 5 L3 11 L9 11 M3 11 C6 -1 23 3 21 14 Q19 23 8 20',
    'edit':'M3 21 L4 16 L17 3 Q18 2 19 3 L21 5 Q22 6 21 7 L8 20 Z M14 6 L18 10',
    'write':'M11 4 L5 4 Q3 4 3 6 L3 19 Q3 21 5 21 L18 21 Q20 21 20 19 L20 13 M8 16 L9 12 L18 3 Q19 2 20 3 L21 4 Q22 5 21 6 L12 15 Z M16 5 L19 8',
    'person':'M4 21 Q4 14 12 14 Q20 14 20 21',
    'note':'M4 3 L20 3 L20 15 L14 21 L4 21 Z M14 20 L14 15 L20 15 M8 8 L16 8 M8 12 L12 12',
    'archive':'M2 4 L22 4 L22 9 L2 9 Z M4 9 L4 20 L20 20 L20 9 M10 13 L14 13',
    'inbox':'M2 13 L6 5 L18 5 L22 13 L22 20 L2 20 Z M2 13 L8 13 Q9 17 12 17 Q15 17 16 13 L22 13',
    'down':'M6 9 L12 15 L18 9',
    'up':'M6 15 L12 9 L18 15',
    'shirt':'M8 3 Q12 10 16 3 L22 7 L20 12 L17 11 L17 21 L7 21 L7 11 L4 12 L2 7 Z',
    'moon':'M21 15 C12 19 6 10 11 3 C1 4 0 20 12 21 Q18 21 21 15 Z M17 3 L17 9 M14 6 L20 6',
    'wait':'M5 3 L19 3 M5 21 L19 21 M7 3 Q7 10 12 12 Q17 10 17 3 M7 21 Q7 14 12 12 Q17 14 17 21',
    'jump':'M10 5 L5 5 Q3 5 3 7 L3 19 Q3 21 5 21 L17 21 Q19 21 19 19 L19 14',
    'search':'M15 15 L21 21',
    'scan':'M8 3 L3 3 L3 8 M16 3 L21 3 L21 8 M3 16 L3 21 L8 21 M21 16 L21 21 L16 21',
}


def draw(q,key,c,t):
    gold='#ffda94' if c=='#fff6df' else '#cf8543'
    def stroke(shape,width=1.85,colour=c):
        ink(q,shape,Qt.NoBrush,colour,width)
    if key in _STROKES:
        stroke(_STROKES[key])
    if key=='done':
        q.drawEllipse(QPointF(12,12),9.5,9.5)
    elif key=='gear':
        q.translate(12,12)
        q.rotate(45*t)
        q.setPen(pen(c,1.8))
        q.setBrush(Qt.NoBrush)
        q.drawEllipse(QPointF(),3.2,3.2)
        points=[]
        for i in range(8):
            for a,r in ((-.34,8),(-.16,10.4),(.16,10.4),(.34,8)):
                u=i*pi/4+a
                points.append(f'{r*cos(u):.2f} {r*sin(u):.2f}')
        stroke('M'+' L'.join(points)+' Z',1.65)
    elif key=='person':
        q.drawEllipse(QPointF(12,7),4,4)
    elif key=='search':
        q.drawEllipse(QPointF(10,10),7,7)
    elif key=='jump':
        q.translate(t,-t)
        stroke('M11 13 L20 4 M13 4 L20 4 L20 11')
    elif key=='wait':
        ink(q,'M9 18 L12 15 L15 18 Z',gold)
    elif key=='plane':
        q.translate(12-3*(1-t),12+3*(1-t))
        q.rotate(18*(1-t))
        q.scale(.62+.38*t,.62+.38*t)
        q.translate(-12,-12)
        ink(q,'M2 10 L21 3 L14 22 L10 14 Z',c,c,1.2)
        stroke('M10 14 L19 5',1.4,'#ae363b')
    elif key in ('mail','letters'):
        # Flap hinges up and the insert rises behind the two front folds.
        if key=='letters':
            stroke('M5 4 L22 4 L22 16',1.7)
            q.translate(-1,1)
            q.scale(.94,.94)
        ink(q,'M2 7 L22 7 L22 21 L2 21 Z','#f3d4aa',c,1.65)
        if t>.54:
            y=9-5*(t-.54)/.46
            ink(q,f'M5 16 L5 {y} L19 {y} L19 16 Z','#fffdf7',c,1.4)
            stroke(f'M8 {y+3} L16 {y+3}',1.4,gold)
        ink(q,'M2 7 L12 15 L22 7 L22 21 L2 21 Z','#fff7e9',c,1.6)
        if key=='mail':
            stroke('M3 20 L9 13 M21 20 L15 13',1.25)
            tip=15-14*min(t/.64,1)
            if t<=.54:
                ink(q,f'M2 7 L12 {tip} L22 7 Z','#fff9e8',c,1.65)
            else:
                stroke('M2 7 L5 5 M19 5 L22 7',1.45)
            blossom(q,12,14.5,3.2,'#c0393d')
    elif key in ('sound','mute'):
        stroke('M3 9 L7 9 L12 5 L12 19 L7 15 L3 15 Z')
        stroke('M16 9 Q19 12 16 15 M19 6 Q24 12 19 18' if key=='sound' else
               'M16 10 L21 15 M16 15 L21 10')
    elif key=='scan':
        stroke('M7 8 L17 8 M7 12 L17 12 M7 16 L13 16',1.7)
        if t:
            y=12-8*cos(2*pi*t)
            stroke(f'M2 {y} L22 {y}',2.2,'#dc423a')
    elif key=='check':
        # Trace the short stroke before the long upstroke.
        u=min(1,t*3)
        v=max(0,(t*3-1)/2)
        stroke(f'M3 12 L{3+6*u} {12+6*u} L{3+6*u+12*v} {12+6*u-13*v}',2.6)


@lru_cache(maxsize=192)
def glyph(key,colour='#88493e',frame=0):
    if not key:
        return QIcon()
    pm=QPixmap(96,96)
    pm.fill(Qt.transparent)
    with QPainter(pm) as q:
        q.setRenderHint(QPainter.Antialiasing)
        q.scale(4,4)
        draw(q,key,colour,frame/30)
    pm.setDevicePixelRatio(4)
    result=QIcon()
    for mode in (QIcon.Normal,QIcon.Active,QIcon.Selected):
        result.addPixmap(pm,mode)
    if key=='scan' and frame:
        result.addPixmap(pm,QIcon.Disabled)
    return result


def field_mark(key,caption,edit):
    mark=QLabel(edit.parentWidget())
    mark.setBuddy(edit)
    mark.setAccessibleName(caption)
    mark.setToolTip(caption)
    mark.setAlignment(Qt.AlignCenter)
    mark.setPixmap(glyph(key).pixmap(QSize(21,21),edit.devicePixelRatioF()))
    return mark


class ActionButton(QPushButton):
    """Hover and scan use a single clock per active button. Never delay the command."""
    def __init__(self,key,name,role='tool',size=32,parent=None):
        super().__init__(parent)
        self.setObjectName(role)
        self.setFixedSize(size,size)
        self.setCursor(Qt.PointingHandCursor)
        self.setIconSize(QSize(22,22))
        self.key=''
        self.busy=False
        self.motion=QVariantAnimation(self)
        self.motion.valueChanged.connect(self.draw_frame)
        self.toggled.connect(self.refresh)
        self.symbol(key,name)

    def symbol(self,key,name,tip=None):
        self.setAccessibleName(name)
        self.setToolTip(tip or name)
        if key==self.key:
            return
        self.motion.stop()
        self.key=key
        if key=='check' and self.isVisible():
            self.animate(0,30,270)
        else:
            self.refresh()
            if key=='plane' and self.isVisible():
                self.animate(0,30,210)

    def refresh(self,*_):
        self.draw_frame(30 if self.key in ('check','plane') else 0)

    def draw_frame(self,value):
        light=self.objectName() in ('top','primary','send')
        colour='#fff6df' if light else '#ae3339' if self.isChecked() or self.key=='mail' else '#794337'
        self.setIcon(glyph(self.key,colour,round(value)))

    def animate(self,a,b,duration,repeat=False):
        self.motion.stop()
        if a==b:
            self.draw_frame(b)
            return
        if not self.style().styleHint(QStyle.SH_Widget_Animate):
            self.draw_frame(8 if repeat else b)
            return
        self.motion.setDuration(duration)
        self.motion.setEasingCurve(QEasingCurve.Linear if repeat else QEasingCurve.InOutCubic)
        self.motion.setStartValue(float(a))
        self.motion.setEndValue(float(b))
        self.motion.setLoopCount(-1 if repeat else 1)
        self.draw_frame(a)
        self.motion.start()

    def scanning(self,busy):
        self.busy=busy
        self.motion.stop()
        if busy and self.isVisible():
            self.animate(0,30,950,True)
        else:
            self.refresh()

    def event(self,e):
        result=super().event(e)
        if e.type() in (QEvent.Enter,QEvent.Leave,QEvent.FocusIn,QEvent.FocusOut):
            if self.key in ('gear','mail','jump','scan') and not self.busy and self.isVisible():
                target=30 if self.underMouse() or self.hasFocus() else 0
                self.animate(self.motion.currentValue() or 0,target,260)
        return result

    def hideEvent(self,event):
        self.motion.stop()
        self.refresh()
        super().hideEvent(event)
