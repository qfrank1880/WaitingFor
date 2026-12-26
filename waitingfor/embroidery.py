"""Plum embroidery in local sleeve, sash, pleat and registered pose coordinates."""
from functools import lru_cache
from math import atan2, degrees

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QTransform


def _thread(q, colour, width):
    q.setBrush(Qt.NoBrush)
    q.setPen(QPen(QColor(colour), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))


@lru_cache(maxsize=1)
def _rosette():
    petal=QPainterPath()
    petal.moveTo(-2.1,-1.7)
    petal.cubicTo(-8.5,-12.1,8.5,-12.1,2.1,-1.7)
    petal.closeSubpath()
    flower=QPainterPath()
    flower.setFillRule(Qt.WindingFill)
    veins=QPainterPath()
    for j in range(5):
        turn=QTransform().rotate(72*j)
        flower.addPath(turn.map(petal))
        veins.moveTo(0,0)
        veins.lineTo(turn.map(QPointF(0,-4.8)))
    return flower,veins


def _plum(q,x,y,r,shade,edge,core):
    q.save()
    q.translate(x,y)
    q.scale(r/10,r/10)
    flower,veins=_rosette()
    _thread(q,edge,.85)
    q.setBrush(QColor(shade))
    q.drawPath(flower)
    _thread(q,core,1.1)
    q.drawPath(veins)
    q.setPen(Qt.NoPen)
    q.setBrush(QColor(core))
    q.drawEllipse(QPointF(),2.5,2.5)
    q.restore()


def _petal(q,x,y,angle,s,colour):
    q.save()
    q.translate(x,y)
    q.rotate(angle)
    q.scale(s,s)
    petal=QPainterPath()
    petal.cubicTo(-11,-14,11,-14,0,0)
    q.fillPath(petal,QColor(colour))
    q.restore()


def cuff(q,x,y,angle=0):
    q.save()
    q.translate(x,y)
    q.rotate(angle)
    _thread(q,'#c6c68b51',1.8)
    q.drawArc(-38,-43,48,56,-68*16,96*16)
    _plum(q,0,0,15,'#ffe1d7','#d98573','#c67a38')
    _plum(q,13,-17,7,'#d97970','#cb6861','#ffe4a7')
    _petal(q,-16,9,-44,.88,'#dfa178')
    _petal(q,-17,15,-91,.72,'#d88079')
    q.restore()


def sleeve_trim(q,drape,x,y,hem,end):
    q.save()
    q.setClipPath(drape,Qt.IntersectClip)
    _thread(q,'#dbd3a15c',2.1)
    seam=QPainterPath(QPointF(x+25,y-10))
    seam.quadTo(x+24,y+34,hem+1,end-14)
    q.drawPath(seam)
    cuff(q,.41*x+.59*hem+8,.45*y+.55*end-14,-12)
    q.restore()


def clasp(q):
    q.save()
    q.translate(378,508)
    for side in (-1,1):
        q.save()
        q.scale(side,1)
        _thread(q,'#954334',5)
        loop=QPainterPath()
        loop.cubicTo(33,-26,32,15,6,6)
        loop.cubicTo(13,14,7,25,15,36)
        q.drawPath(loop)
        _thread(q,'#f4be6f',2.6)
        q.drawPath(loop)
        _petal(q,15,35,170,1.25,'#ffd598')
        q.restore()
    _plum(q,0,0,14,'#ffe0a2','#8a4135','#bf4938')
    q.restore()


def panel(q,path,x1,y1,x2,y2,i):
    # The embroidered border bends and also changes light at each pleat.
    q.save()
    q.setClipPath(path,Qt.IntersectClip)
    q.translate(x1,y1)
    q.rotate(degrees(atan2(y2-y1,x2-x1)))
    width=((x2-x1)**2+(y2-y1)**2)**.5
    for y,c,w in ((-10,'#88302e',9),(-12,'#f7c27e' if i%2 else '#d29260',3.4),
                  (-6,'#e89476',1.5)):
        _thread(q,c,w)
        q.drawLine(QPointF(-13,y),QPointF(width+13,y))
    q.restore()


def spray(q,hem):
    # The branch grows from the outer fold, leaving the central pleats open.
    q.save()
    x,y=hem(-2)
    q.translate(x,y)
    q.rotate(degrees(atan2(hem(-1)[1]-y,hem(-1)[0]-x)))
    stem=QPainterPath(QPointF(39,-17))
    stem.cubicTo(2,-26,-12,-13,-20,-80)
    stem.moveTo(-15,-52)
    stem.quadTo(-9,-62,3,-65)
    stem.moveTo(-9,-38)
    stem.quadTo(-25,-36,-39,-46)
    stem.moveTo(13,-21)
    stem.quadTo(23,-23,32,-35)
    _thread(q,'#eab076',2.6)
    q.drawPath(stem)
    _plum(q,-12,-44,20,'#ffe7ce','#c57958','#df8a45')
    _plum(q,-21,-77,11,'#f8b09a','#e69c69','#fff1c0')
    _plum(q,18,-29,10,'#f9c5a3','#df855e','#aa4738')
    _petal(q,0,-64,59,1.3,'#ffd88d')
    _petal(q,-35,-45,-44,.86,'#ffce9b')
    _petal(q,36,-38,43,.85,'#ffcba1')
    q.restore()
    q.save()
    q.translate(*hem(2))
    _plum(q,14,-34,11,'#ffd6b4','#ce735a','#c87d43')
    _petal(q,1,-48,-37,1.16,'#f2b776')
    _petal(q,-1,-35,-98,.92,'#ffdbc5')
    q.restore()


# Visible pieces of the *front* hem, in 313.5-unit cell space. A gap means
# the jacket, lifted shoe or a folded-back pleat occludes the thread.
_CELLS={
    'reactions': {1: ((111,270, 155,291, 205,270),(131,264))},
    'courier': {
        2: ((100,244, 127,285, 167,263),(119,247)),
        4: ((152,258, 178,281, 233,234),(192,250)),
        5: ((161,253, 202,277, 231,246),(198,251)),
        6: ((161,257, 186,274, 236,238),(193,248)),
        7: ((181,254, 209,277, 240,243),(211,249)),
        8: ((104,254, 151,292, 204,251),(152,264)),
        9: ((85,248, 110,259, 149,228),None),
        10: ((110,232, 130,228, 180,265),None),
        11: ((147,263, 188,280, 238,233),(184,257)),
        12: ((135,254, 198,275, 238,221),(155,252)),
        13: ((107,233, 143,282, 188,247),(121,237)),
        14: ((94,244, 121,282, 160,251),(125,256)),
        15: ((105,243, 146,271, 211,235),(153,244))},
    'hurry': {
        0: ((108,277, 163,300, 226,277),(149,274)),
        1: ((106,277, 162,300, 219,277),(131,274)),
        2: ((99,260, 146,297, 207,284),(122,260)),
        6: ((128,252, 163,285, 227,244),(189,255)),
        7: ((132,248, 176,295, 238,247),(189,262)),
        8: ((83,266, 140,295, 212,250),(150,268)),
        9: ((72,248, 119,274, 165,241),None),
        10: ((103,234, 138,244, 164,260),None),
        11: ((93,233, 120,265, 152,246),None),
        12: ((105,251, 144,289, 195,258),(124,254)),
        13: ((104,247, 131,286, 202,260),(156,263)),
        14: ((106,274, 162,294, 213,274),(133,272)),
        15: ((116,276, 162,299, 212,276),(134,274))}
}


_FRONT={
    ('reactions',1): (157,199,132,207,183,207),
    ('hurry',0): (169,221,107,213,231,213),
    ('hurry',1): (164,217,None,None,None,None),
    ('hurry',14): (162,214,88,199,230,203),
    ('hurry',15): (165,216,128,223,201,223),
}


def stitched(sheet,name):
    result=list(sheet)
    for i,(curve,motif) in _CELLS[name].items():
        cel=sheet[i].copy()
        with QPainter(cel) as q:
            q.setRenderHint(QPainter.Antialiasing)
            q.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            q.scale(cel.width()/313.5,cel.height()/313.5)
            seam=QPainterPath(QPointF(*curve[:2]))
            seam.quadTo(*curve[2:])
            _thread(q,'#e9aa71',1.3)
            q.drawPath(seam)
            if motif:
                _plum(q,*motif,5.8,'#ffe2c3','#c57958','#d28549')
            if (name,i) in _FRONT:
                x,y,lx,ly,rx,ry=_FRONT[name,i]
                if i!=15:  # joined hands occlude the knot
                    _plum(q,x,y,5.3,'#ffe0a2','#8a4135','#bf4938')
                if lx is not None:
                    for cx,cy in ((lx,ly),(rx,ry)):
                        _plum(q,cx,cy,4.6,'#ffe1d7','#d98573','#c67a38')
        result[i]=cel
    return tuple(result)
