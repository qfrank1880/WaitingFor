"""A small non-activating reader, drawn in the same coordinates as the hands."""
from dataclasses import dataclass
from math import sin, pi
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPixmap, QTextLayout, QTextOption
from .motion import ease, grad, ink, pen, pulse


@dataclass(frozen=True)
class Letter:
    key: object
    title: str
    text: str
    stamp: str
    demo: bool = False


SAMPLE=Letter(None, "社团排练", "排练改到周五晚上七点。\n教室还是上次那间，门口见！", "试演", True)


def font(size, bold=False):
    f=QFont("Microsoft YaHei UI")
    f.setPixelSize(size)
    f.setWeight(QFont.DemiBold if bold else QFont.Normal)
    return f


def rows(text):
    result=[]
    option=QTextOption()
    option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
    for paragraph in text.splitlines():
        if not paragraph.strip():
            continue
        content=paragraph.replace("\t"," ")
        layout=QTextLayout(content,font(17))
        layout.setTextOption(option)
        layout.beginLayout()
        while True:
            line=layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(276)
            # Qt indexes UTF-16 code units, including supplementary characters.
            start=line.textStart()*2
            result.append(content.encode("utf-16-le")[start:start+line.textLength()*2].decode("utf-16-le"))
        layout.endLayout()
    return result or ["请到来源查看。"]


def blossom(q,x,y,r,color):
    q.save()
    q.translate(x,y)
    q.setPen(Qt.NoPen)
    q.setBrush(QColor(color))
    for j in range(5):
        q.drawEllipse(QPointF(0,-.55*r),.44*r,.53*r)
        q.rotate(72)
    q.setBrush(QColor("#d7a454"))
    q.drawEllipse(QPointF(),.25*r,.25*r)
    q.restore()


def box(q,x,y,w,h,r,fill,stroke=None):
    q.setBrush(QColor(fill) if isinstance(fill,str) else fill)
    q.setPen(pen(stroke,1) if stroke else Qt.NoPen)
    q.drawRoundedRect(QRectF(x,y,w,h),r,r)


def text(q,x,y,s,size,color,bold=False):
    q.setPen(QColor(color))
    q.setFont(font(size,bold))
    q.drawText(QPointF(x,y),s)


def paper(q,letter,page,scroll):
    box(q,3,5,350,218,5,'#253a1a12')
    box(q,0,0,350,218,5,grad(0,0,80,217,'#fffbea','#fff8e9','#f9e8cc'),'#bc8754')
    q.setBrush(Qt.NoBrush)
    q.setPen(pen('#a9c18c53',1))
    q.drawRoundedRect(QRectF(8,8,334,202),3,3)
    q.setPen(pen('#62b88c5f',.8))
    for y in (56,85,112,139,166):
        q.drawLine(30,y,320,y)
    q.save()
    q.setOpacity(.23)
    ink(q,'M341 98 Q335 144 260 171 M307 147 Q288 142 280 129 M323 132 Q329 114 322 101',
        Qt.NoBrush,'#b37b45',1.5)
    for x,y,r in [(323,101,9),(280,128,12),(299,149,8),(274,165,6),(331,122,7)]:
        blossom(q,x,y,r,'#cd7569')
    q.restore()
    blossom(q,39,34,10,'#b84639')
    title=QFontMetricsF(font(18,True)).elidedText(' '.join(letter.title.split()),Qt.ElideRight,178)
    text(q,58,40,title,18,'#712e2a',True)
    text(q,249,39,letter.stamp,13,'#89603e')
    q.setPen(pen('#925847',1.5))
    q.drawLine(309,29,320,40)
    q.drawLine(309,40,320,29)
    lines=rows(letter.text)
    pages=(len(lines)+3)//4
    page=min(page,pages-1)
    for j,s in enumerate(lines[page*4:page*4+4]):
        text(q,32,79+j*27,s,17,'#3c2923')
    if pages>1:
        text(q,33,191,'‹   '+str(page+1)+' / '+str(pages)+'   ›',14,'#973a32',True)
    q.save()
    q.translate(269,175)
    if letter.demo:
        ink(q,'M5 8 L12 15 L19 8',Qt.NoBrush,'#973a32',2)
    else:
        ink(q,'M10 5 L5 5 Q3 5 3 7 L3 19 Q3 21 5 21 L17 21 Q19 21 19 19 L19 14 M11 13 L20 4 M13 4 L20 4 L20 11',
            Qt.NoBrush,'#973a32',1.9)
    q.restore()


def roll(q,x):
    box(q,x-4,-11,8,240,4,'#854629','#72432b')
    box(q,x-7,-2,14,222,3,grad(x-6,0,x+7,0,'#a4622d','#ffe3a3','#b97535','#784126'),'#854f2f')
    for y in (4,202):
        box(q,x-7,y,14,12,1,'#a43630','#7a2726')
        box(q,x-7,y+4,14,2,0,'#ebc375')


def page_layer(letter,page,scroll,dpr):
    # Shape the text once before turning the sheet. Keep a two-pixel margin
    # for the ink and the drop shadow. The reader owns the only reference.
    layer=QPixmap(round(358*dpr),round(228*dpr))
    layer.setDevicePixelRatio(dpr)
    layer.fill(Qt.transparent)
    with QPainter(layer) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.translate(2,2)
        paper(painter,letter,page,scroll)
    return layer


def draw_letter(q,w,cy,t,scroll,letter,page=0,layer=None):
    # Final letter is 350 x 218 device-independent pixels, inset from the right.
    if t<.32:
        return
    q.save()
    q.translate(w-366,cy-109)
    travel=ease(t,.32,.79)
    up=sin(pi*travel)
    if scroll:
        spread=ease(t,.71,1.33)
        q.translate(175-121*(1-travel),109+10*(1-travel)-58*up)
        q.rotate((1-travel)*-88+up*8)
        s=.15+.85*travel
        q.scale(s,s)
        q.translate(-175,-109)
        half=8+160*spread
        if spread>0:
            q.save()
            q.setClipRect(QRectF(175-half,-1,2*half,223),Qt.IntersectClip)
            if layer is None:
                paper(q,letter,page,True)
            else:
                q.drawPixmap(-2,-2,layer)
            q.restore()
        roll(q,175-half)
        roll(q,175+half)
        if spread<.95:
            q.setOpacity(1-spread)
            box(q,150,99,50,19,3,'#b74432')
            blossom(q,175,109,11,'#fff6e5')
    else:
        # Rear pocket, hinged triangular flap, loose pages, then front flap.
        flap=ease(t,.65,.98)
        rise=ease(t,.88,1.38)
        fan=pulse(t,.89,1.15,1.48)
        q.save()
        q.translate(175-121*(1-travel),125-6*(1-travel)-62*up+57*rise)
        q.rotate(13*up-4*rise)
        scale=.14+.86*travel
        q.scale(scale,scale)
        q.setOpacity(1-ease(t,1.09,1.37))
        box(q,-110,-55,220,111,5,'#ba8858','#935e3f')
        hinge=sin(pi*(.5-flap))
        if hinge<0:
            ink(q,f'M-110 -55 L0 {-55+82*hinge} L110 -55 Z','#f7daad','#b88049',1.5)
        for i in (2,1,0):
            q.save()
            q.translate(0,-10-72*rise-i*5*rise)
            q.rotate((i-1)*11*fan)
            box(q,-99,-36,198,79,3,'#fff8de','#bd915e')
            q.restore()
        ink(q,'M-110 -55 L0 18 L110 -55 L110 55 L-110 55 Z',
            grad(0,-55,0,52,'#ffedc7','#efcb9d'),'#b37c46',1.6)
        ink(q,'M-110 55 L0 -10 L110 55 Z','#ffebc8','#bd8554',1.3)
        if hinge>=0:
            ink(q,f'M-110 -55 L0 {-55+82*hinge} L110 -55 Z','#fff3d3','#b37c46',1.6)
            blossom(q,0,-55+69*hinge,16,'#b23f35')
        q.restore()
        if t>.94:
            q.translate(175,109+24*(1-rise)-27*fan)
            q.scale(.48+.52*rise,.39+.61*rise)
            q.rotate(-5*fan)
            q.translate(-175,-109)
            q.setOpacity(ease(t,.94,1.11))
            for i in (2,1):
                q.save()
                q.translate(175,165)
                q.rotate((1 if i==1 else -1)*(7*fan+1.1))
                box(q,-175,-165,350,218,5,'#f3dfc4','#bf956a')
                q.restore()
            if layer is None:
                paper(q,letter,page,False)
            else:
                q.drawPixmap(-2,-2,layer)
    q.restore()
