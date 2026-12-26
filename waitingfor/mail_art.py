"""Native artwork for the messenger's inbox. All coordinates in logical pixels."""
from dataclasses import replace

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QWidget,QAbstractButton

from .edge_motion import idle, draw_messenger
from .motion import grad, ink, pen
from .stationery import blossom, box

MENU = """
QMenu { background:#fff9ef; color:#4c3031; padding:5px;
        border:1px solid #d0aa83; font: 14px 'Microsoft YaHei UI'; }
QMenu::item { padding:7px 22px 7px 28px; border-radius:5px; }
QMenu::item:selected { background:#f5dfd2; color:#942e37; }
QMenu::item:disabled { color:#ab948b; }
QMenu::separator { background:#ebd6c3; height:1px; margin:4px 8px; }
"""

def blossom_branch(q,light=False):
    twig="#dbac7b" if light else "#ba8064"
    ink(q,"M-6 0 Q40 23 60 17 Q102 22 147 72 M45 17 Q65 39 83 54 M89 28 Q113 32 129 27 M102 39 Q111 55 109 66",Qt.NoBrush,twig,1.35)
    for i,(x,y,r) in enumerate(((21,10,11),(43,17,6),(67,19,10),(71,44,9),
                                 (84,55,4),(126,27,6),(107,43,11),(110,66,5),(145,71,4))):
        q.save()
        q.translate(x,y)
        q.rotate(i*34)
        blossom(q,0,0,r,("#f4b0a1","#ffe8c8","#f9cbac")[i%3] if light else "#d47b6c")
        q.restore()


class Banner(QWidget):
    def __init__(self,pet):
        super().__init__()
        self.pet=pet
        self.setFixedHeight(88)
        self.setProperty("moveWindow",True)
        self._cache=None

    def paintEvent(self,event):
        dpr=self.devicePixelRatioF()
        rig=self.pet.skin.rig
        key=(self.width(),dpr,rig,rig.embroidered,self.pet.tail_key)
        if not self._cache or self._cache[0]!=key:
            pm=QPixmap(round(self.width()*dpr),round(self.height()*dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            with QPainter(pm) as q:
                q.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
                self.draw(q,rig)
            self._cache=key,pm
        with QPainter(self) as q:
            q.drawPixmap(0,0,self._cache[1])

    def draw(self,q,rig):
        w=self.width()
        mask=QPainterPath()
        mask.addRoundedRect(QRectF(0,0,w,142),17,17)
        q.setClipPath(mask)
        q.fillRect(self.rect(),grad(0,25,w,128,"#772939","#a33e40","#c35b4a","#862b3d"))
        q.save()
        q.translate(w-176,-11)
        q.setPen(Qt.NoPen)
        q.setBrush(grad(0,10,0,114,"#ffe5b6","#eea677"))
        q.drawEllipse(QPointF(-2,66),58,58)
        for x,y,r in ((-119,25,2),(-94,42,3),(-66,18,1.6),(54,16,2.2),(91,70,3.2),(-155,56,1.6)):
            q.save()
            q.translate(x,y)
            q.scale(r,r)
            ink(q,'M0 -2 Q0 0 1 0 Q0 0 0 2 Q0 0 -1 0 Q0 0 0 -2 Z','#ffdf9b')
            q.restore()
        ink(q,"M-275 111 Q-222 98 -186 78 L-167 86 L-135 64 L-127 69 L-95 46 L-48 76 L10 47 L72 78 L123 50 L186 76 L186 115 Z","#4d682739")
        ink(q,"M-272 113 Q-188 106 -147 84 L-131 88 L-95 73 L-65 84 L0 57 L78 96 L151 64 L190 79 L190 116 Z","#94672639")
        q.save()
        q.translate(-111,60)
        ink(q,"M-23 0 Q0 5 23 0 L20 5 L13 6 L14 32 L10 32 L9 6 L-10 6 L-11 32 L-15 32 L-14 6 L-20 5 Z M-18 11 L18 11 L18 14 L-18 14 Z","#72303b")
        ink(q,"M-24 0 Q0 5 24 0",Qt.NoBrush,"#f3bb79",1.5)
        q.restore()
        q.restore()
        q.save()
        q.translate(w+3,52)
        q.scale(-.56,.56)
        q.rotate(-14)
        blossom_branch(q,True)
        q.restore()
        q.save()
        q.setOpacity(.85)
        q.translate(0,-3)
        q.scale(.85,.72)
        blossom_branch(q,True)
        q.restore()
        for j in range(3):
            q.setPen(pen("#80f6bc82",.9))
            q.setBrush(Qt.NoBrush)
            path=QPainterPath(QPointF(-4,66+j*4))
            path.cubicTo(w*.22,113+j*3,w*.42,46+j*5,w*.7,89+j*3)
            q.drawPath(path)
        fr=replace(idle(.9),peek=0)
        h=120
        draw_messenger(q,rig,fr,w-175+fr.distance*h,60,h,.9)
        q.fillRect(0,86,w,2,QColor("#e6af6d"))


class Blank(QAbstractButton):
    def __init__(self):
        super().__init__()
        self.setFixedSize(150,90)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("写信")
        self.setAccessibleName("写信")

    def paintEvent(self,event):
        with QPainter(self) as q:
            q.setRenderHint(QPainter.Antialiasing)
            q.translate(8,3)
            q.scale(.93,.93)
            q.setOpacity(.75)
            blossom_branch(q)
            q.setOpacity(1)
            raised=self.underMouse() or self.hasFocus()
            q.translate(66,40 if raised and not self.isDown() else 45)
            q.rotate(-4 if raised else -9)
            if raised:
                box(q,-37,-19,74,50,5,"#28a06545")
            box(q,-37,-22,74,50,5,"#f0d5b6","#c79168")
            ink(q,"M-36 26 L0 -2 L36 26",Qt.NoBrush,"#d6a580",1)
            ink(q,"M-37 -19 L0 10 L37 -19 Q37 -23 32 -23 L-32 -23 Q-37 -23 -37 -19 Z","#fff2d9","#bf8765",1)
            blossom(q,0,8,10,"#af4041")
