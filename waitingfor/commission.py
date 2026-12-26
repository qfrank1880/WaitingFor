"""The outgoing note, its fold and the fox's acknowledgement. No chat data here."""
from math import sin, pi
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QPainterPath
from .edge_motion import Frame, draw_messenger
from .motion import Pose, ease, grad, ink, pen, pulse
from .stationery import blossom, box, text
from .embroidery import cuff

DURATION=2.65
PAGE_W=394
PAGE_H=274

# Hold the fox's expression during flight. Paper and seal use continuous time.
_ACK_KEYS=(0,4,8,12,16,20,23,26,29,31,33,35,37,39,42,44,46,48,50,52,54,59,66,71,73,75,77,79)


def actor_time(t):
    if t<0:
        return t
    return next(k for k in reversed(_ACK_KEYS) if k<=round(t*30))/30


def paper(q):
    q.save()
    for i in (6,4,2):
        box(q,1-i/2,3-i/2,PAGE_W+i,PAGE_H+i,10,'#17362232')
    box(q,0,0,PAGE_W,PAGE_H,8,grad(20,0,339,280,'#fffdf4','#fff8e9','#fae7cb'),'#a96746')
    q.setBrush(Qt.NoBrush)
    q.setPen(pen('#a6ca9562',1))
    q.drawRoundedRect(QRectF(7,7,PAGE_W-14,PAGE_H-14),5,5)
    q.setPen(pen('#54b07954',1))
    for y in (111,163):
        q.drawLine(25,y,369,y)
    q.drawLine(55,33,174,33)
    q.drawLine(220,33,339,33)
    blossom(q,197,33,12,'#b74340')
    q.restore()


def envelope(q,t):
    # The page folds inward. The two triangular flaps meet at the seal.
    fold=ease(t,0,.34)
    q.save()
    q.translate(0,-10*sin(pi*fold))
    q.scale(1-.44*fold,1-.57*fold)
    x,y=PAGE_W/2,PAGE_H/2
    box(q,-x,-y,PAGE_W,PAGE_H,7,grad(0,-y,0,y,'#fffaf0','#f5d6ab'),'#955336')
    q.setPen(pen('#d8b898',1.5))
    for dy in (-52,-14,24,62):
        q.drawLine(-130,dy,130,dy)
    reveal=ease(t,.02,.21)
    ink(q,f'M-197 137 L0 {137-161*reveal} L197 137 Z',
        grad(0,0,0,135,'#fffbed','#f4dbb7'),'#bd8155',1.6)
    flap=ease(t,.085,.30)
    ink(q,f'M-197 -137 L0 {-137+166*flap} L197 -137 Z',
        grad(0,-136,0,24,'#fff8e3','#ffe5b7'),'#b7764b',2)
    if flap>.52:
        blossom(q,0,-137+158*flap,32*flap,'#b83e36')
    q.restore()


def plane(q,fold):
    # The nose faces the fox. The far wing lifts before the near wing.
    wing=fold*26
    a=grad(0,-39,0,26,'#fffef8','#ffedc9','#daa269')
    ink(q,f'M-57 0 L52 {-10-wing} L23 0 L26 26 Z',a,'#924737',1.5)
    ink(q,'M-57 0 L26 26 L13 6 Z','#ba7153','#94503d',1.2)
    ink(q,f'M-57 0 L{51+6*fold} {4-12*fold} L13 12 L26 26 Z',
        grad(0,-7,4,24,'#fffdf4','#ffe2ab'),'#a55c39',1.3)
    ink(q,f'M-57 0 L52 {-10-wing} L9 1 Z','#fffaf0','#b47047',1.1)
    blossom(q,23,-10,6.2,'#bf4b43')


def actor(q,rig,cx,cy,h,t,clock):
    # t < 0 is writing. Receive on screen right and salute on screen left.
    catch=pulse(t,.72,1.18,1.67)
    dip=pulse(t,1.14,1.31,1.60)
    salute=ease(t,1.37,1.79)-ease(t,2.32,2.64)
    fly=ease(t,.37,1.17)
    smile=pulse(t,1.18,1.31,1.54)
    blink=pulse(clock%3.9,2.17,2.24,2.34) if t<0 else 0.
    p=Pose(tilt=3.8*(1-fly)-8*catch+4*salute,
           nod=16*dip-6*salute,bob=4*sin(clock*3)+18*dip-9*salute,
           eyes=1-max(smile,blink),happy_lids=smile,
           look=5*(1-fly),look_down=-4*catch,brow=salute,gleam=.72*salute,
           left=26+139*salute,ly=535-231*salute-40*catch,
           right=24+117*catch+20*salute,ry=535-113*catch-42*salute,
           cover=salute,mouth=.14+.46*catch+.59*salute,swing=3*sin(clock*2)+9*dip,
           toe=.7*salute,commission=1)
    draw_messenger(q,rig,Frame(p,0),cx,cy,h,clock)
    if salute>=.5:
        # A raised cuff crosses in front of the temple as the wrist rises.
        q.save()
        q.translate(cx,cy-h/2+4)
        q.scale(h/850,h/850)
        q.translate(17-p.left,73+p.ly)
        ink(q,'M-29 1 Q-70 51 -72 131 Q-11 169 61 140 L32 16 Q5 -1 -29 1 Z',
            grad(-53,2,48,101,'#ffede2','#fffaf2','#edc7c4','#af7989'),'#784047',3.3)
        ink(q,'M-29 10 Q-53 79 -53 112 Q-64 80 -29 10 Z M32 18 Q17 53 13 100 Q29 52 32 18 Z',
            grad(-38,16,0,116,'#fff9e6','#ffc790','#ffc3b8'))
        ink(q,'M-32 10 Q-18 33 34 24',Qt.NoBrush,'#b43f45',6)
        if rig.embroidered:
            cuff(q,-22,106,18)
        ink(q,'M-26 6 Q-37 -12 -16 -32 L41 -37 Q50 -32 37 -27 L13 -21 L33 -20 Q37 -15 23 -12 L12 1 Q-3 18 -26 6 Z',
            grad(0,-32,4,8,'#fff2e3','#ffc6b3'),'#7d4243',2.6)
        ink(q,'M-22 -13 L13 -21 M-21 -4 L9 -12',Qt.NoBrush,'#cd8679',1.8)
        q.restore()
    return (cx+(17+p.right)*h/850,cy-h/2+4+(73+p.ry)*h/850)


def performance(q,rig,x,y,clock,t,caption):
    cx,cy=x-126,y+PAGE_H/2+4
    beat=actor_time(t)
    hand=actor(q,rig,cx,cy,190,beat,clock+(beat-t))
    if t<0:
        return
    u=ease(t,.42,1.19)
    start=x+PAGE_W/2,y+PAGE_H/2
    end=hand[0]+5,hand[1]-4
    def flight(f):
        return (start[0]+(end[0]-start[0])*f,
                start[1]+(end[1]-start[1])*f-108*sin(pi*f))
    if .43<t<1.5:
        q.save()
        q.setOpacity(.85*(1-ease(t,1.11,1.5)))
        trace=QPainterPath()
        for i in range(39):
            pt=flight(u*i/38)
            if i:trace.lineTo(*pt)
            else:trace.moveTo(*pt)
        line=pen('#ffe2aa',2.2)
        line.setDashPattern([2.,4.])
        q.setPen(line)
        q.setBrush(Qt.NoBrush)
        q.drawPath(trace)
        q.restore()
    px,py=flight(u)
    fold=ease(t,.31,.59)
    if fold<1:
        q.save()
        q.translate(px,py)
        q.rotate(11*fold)
        q.scale(1-.72*fold,1-.82*fold)
        q.setOpacity(1-ease(fold,.48,1))
        envelope(q,t)
        q.restore()
    if .31<t<1.57:
        q.save()
        q.translate(px,py)
        q.rotate(28*sin(2*pi*u+.91)*(1-ease(u,.77,1))-9*u)
        scale=(.54+.46*fold)*(1-.47*u)*(1-ease(t,1.28,1.57))
        q.scale(scale,scale)
        q.setOpacity(ease(fold,.2,.7))
        plane(q,fold)
        q.restore()
    if t>1.16:
        q.save()
        q.setOpacity(ease(t,1.16,1.26)*(1-ease(t,1.41,1.63)))
        for dx,dy in ((7,-38),(37,-43),(48,7)):
            q.save()
            q.translate(end[0]+dx+18*ease(t,1.25,1.54),end[1]+dy)
            ink(q,'M0 -11 Q2 -2 9 0 Q1 1 0 11 Q-1 1 -9 0 Q-1 -1 0 -11 Z','#fff4c6','#d98343',1.4)
            q.restore()
        q.restore()
    if t>1.48 and not caption:
        # The seal lands in time with the salute. The check is drawn in two strokes.
        q.save()
        settle=ease(t,1.48,1.78)
        q.translate(x+32,y+98+12*(1-settle))
        q.setOpacity(settle*(1-ease(t,2.31,2.64)))
        scale=.65+.35*settle+.12*sin(pi*settle)
        q.scale(scale,scale)
        blossom(q,0,0,26,'#f4c893')
        blossom(q,0,0,23,'#b6313d')
        q.setPen(Qt.NoPen)
        q.setBrush(QColor('#b6313d'))
        q.drawEllipse(QPointF(),8,8)
        a=ease(t,1.65,1.77)
        b=ease(t,1.77,1.97)
        if a>0:
            ink(q,f'M-9 0 L{-9+6*a} {6*a} L{-9+6*a+13*b} {6*a-14*b}',Qt.NoBrush,'#fff6df',3.3)
        q.restore()
    if t>1.48 and caption:
        q.save()
        q.setOpacity(ease(t,1.48,1.7)*(1-ease(t,2.34,2.64)))
        q.translate(x+17,y+88+10*(1-ease(t,1.48,1.7)))
        box(q,0,0,224,68,14,'#fff8e8','#bd774e')
        ink(q,'M1 37 L-13 45 L1 50','#fff8e8','#bd774e',1)
        blossom(q,25,34,9,'#b83d37')
        text(q,43,40,caption,13,'#80513f')
        q.restore()
