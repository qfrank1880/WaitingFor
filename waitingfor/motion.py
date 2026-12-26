"""Plum trial rig. Angles in degrees, time in seconds, anchors in atlas pixels.

Each joint has its own trajectory. Rendering is stateless so a delayed paint can
sample the current pose without advancing notifications or replaying lost frames.
"""
from dataclasses import dataclass, fields
from functools import lru_cache
from math import sin, cos, pi
import re
from . import embroidery

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen, QPixmap, QPainter, QImageReader


def ease(x, start=0., end=1.):
    u = min(1., max(0., (x-start)/(end-start)))
    return u*u*(3-2*u)


def pulse(x, start, peak, end):
    return ease(x, start, peak) - ease(x, peak, end)


@dataclass(frozen=True)
class Pose:
    lean: float = 0
    bob: float = 0
    tilt: float = 0
    nod: float = 0
    look: float = 0
    eyes: float = 1
    mouth: float = 0
    cheek: float = 0
    lift: float = 0
    left: float = 18
    ly: float = 555
    right: float = 18
    ry: float = 555
    cover: float = 0
    snack: float = 0
    coat: float = 0
    hat: float = 0
    letter: float = 0
    toe: float = 0
    swing: float = 0
    happy_lids: float = 0
    relax: float = 0
    brow: float = 0
    doze: float = 0
    resting: float = 0
    look_down: float = 0
    gleam: float = 0
    bites: int = 0
    grip_angle: float = 0
    turn: float = 0
    alarm: float = 0
    stride: float = 0
    kick: float = 0
    brake: float = 0
    scroll: float = 0
    caught: float = 0
    commission: float = 0

    def toward(self, other, t):
        if t >= 1:
            return other
        # A missing piece is permanent while the same pastry remains visible.
        return Pose(*(max(self.bites,other.bites) if f.name=='bites' else
                      getattr(self, f.name)*(1-t) + getattr(other, f.name)*t
                      for f in fields(Pose)))


def pose(state, elapsed, duration, clock, previous=None, still=False):
    if still:
        return (Pose(left=76, right=76, ly=488, ry=488, coat=1, hat=1, letter=1)
                if state in ('F3', 'F4') else Pose(eyes=.84))
    u = min(1., elapsed/duration)
    t = clock
    breath = sin(2*pi*t/3.25)
    sway = sin(2*pi*t/5.4)
    phase = t % 8.1
    blink = max(pulse(phase, 1.6, 1.69, 1.82), pulse(phase, 5.25, 5.34, 5.48),
                pulse(phase, 5.57, 5.64, 5.75))
    x, y = 5*sway, 5*breath
    angle = 4+3.4*sin(1.16*t-.7)
    wind = 4.4*sin(2.45*t-.9) + 2*sin(4.43*t)
    blend = .42
    if state == 'awake':
        glance = pulse(u, .12, .21, .47) - pulse(u, .54, .67, .86)
        p = Pose(x+6*glance, y, angle+3*glance, 2*breath, 6*glance, 1-blink,
                 ly=552+y, ry=552+y, swing=wind)
    elif state == 'F0':
        sleep = ease(u, .04, .25) - ease(u, .79, .96)
        dip = pulse(u, .28, .46, .57) + pulse(u, .61, .76, .86)
        p = Pose(x-7*sleep, y+7*sleep, angle-11*sleep+5*dip, 14*sleep+14*dip,
                 0, (1-blink)*(1-sleep), .19*dip, ly=555+y, ry=555+y, swing=wind-5*dip)
    elif state == 'E0':
        # Bring the paper bag up, peek sideways, take two bites and chew.
        up = ease(u, .025, .24)
        bite = pulse(u, .27, .36, .48) + pulse(u, .64, .74, .85)
        chew = pulse(u, .37, .49, .67) + pulse(u, .75, .87, 1.)
        glance = pulse(u, .03, .19, .32) - pulse(u, .45, .55, .69)
        hand = 550 - 87*up - 56*bite + 3*breath
        width = 18 + 17*up
        p = Pose(x*.45, y+5*bite, angle-6*glance, 11*bite+4*chew*sin(32*t),
                 7*glance, (1-.95*bite)*(1-.18*chew), .58*bite, chew,
                 left=width, right=width, ly=hand, ry=hand, snack=ease(u,.025,.19),
                 swing=wind+6*bite)
        blend = .24
    elif state == 'E1':
        p = Pose(3, -6, -2, -3, 0, 1.08, .22, .9, left=18, ly=387, right=94,
                 ry=523, cover=1, swing=-10)
        blend = duration*.89
    elif state == 'F1':
        p = Pose(2, -9, -3, -4, 0, 1.09, .33, left=36, right=36,
                 ly=527, ry=527, swing=-7)
        blend = duration*.92
    elif state == 'F2':
        p = Pose(0, 12, 5, 8, 0, .04, .15, left=106, right=106, ly=497, ry=497,
                 coat=ease(u, .04, .76), hat=ease(u,.18,.94), swing=10)
        blend = duration*.78
    elif state == 'F3':
        spring = pulse(u, .015, .195, .46)
        settle = pulse(u, .37, .5, .68)
        joy = ease(u, 0, .17) - ease(u,.64,.96)
        hand = 505 - 36*ease(u,.04,.23) + 18*ease(u,.65,.99) + 6*settle + y*.55
        p = Pose(x*.5+8*spring, -15*spring+7*settle+y*.55, 5-7*spring+4*settle,
                 -4*spring+6*settle, 0, 1-pulse(u,.56,.61,.69), .9*joy,
                 lift=joy, left=76, right=76, ly=hand, ry=hand, coat=1, hat=1,
                 letter=ease(u,0,.126), toe=ease(u,.045,.235)-ease(u,.66,.96),
                 swing=wind+13*spring-6*settle)
        blend = duration*.115
    else:
        p = Pose(x*.6, y*.68, 4+2*sway, 1.4*breath, 2*sway, 1-blink,
                 left=76, right=76, ly=488+y*.64, ry=488+y*.64,
                 coat=1, hat=1, letter=1, swing=wind*.7)
        blend = .32
    return previous.toward(p, ease(elapsed, 0, blend)) if previous else p


@lru_cache(maxsize=128)
def path(commands):
    """Absolute M/L/Q/C/Z paths in the two trial atlases."""
    tokens = iter(re.findall(r'[MLQCZ]|-?[0-9.]+(?:[eE][+-]?[0-9]+)?', commands))
    result = QPainterPath()
    functions = {'M': (result.moveTo, 2), 'L': (result.lineTo, 2),
                 'C': (result.cubicTo, 6), 'Q': (result.quadTo, 4), 'Z': (result.closeSubpath, 0)}
    for cmd in tokens:
        fn, count = functions[cmd]
        fn(*(float(next(tokens)) for _ in range(count)))
    return result


def pen(color, width):
    return QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


def ink(q, shape, fill, outline=None, width=2.8):
    q.setPen(pen(outline, width) if outline else Qt.NoPen)
    q.setBrush(QColor(fill) if isinstance(fill, str) else fill)
    q.drawPath(path(shape) if isinstance(shape, str) else shape)


def grad(x, y, x2, y2, *colors):
    result = QLinearGradient(x, y, x2, y2)
    for i, color in enumerate(colors):
        result.setColorAt(i/(len(colors)-1), QColor(color))
    return result


HEAD_RATIO = .95  # Draft 09, neck anchored


def joint(q, x, y, angle=0, scale=1):
    q.translate(x, y)
    q.rotate(angle)
    if scale != 1:
        q.scale(scale, scale)
    q.translate(-x, -y)


class Atlas:
    """Compile each rigid part once on the GUI thread, per skin."""
    def __init__(self, filename, palette="original"):
        from .colorway import costume
        reader = QImageReader(str(filename))
        size = reader.size()
        if (size.width(), size.height()) != (2022, 778):
            raise ValueError('试稿分层坐标需要原始图集')
        self.sheet = QPixmap.fromImage(costume(reader.read(), palette))
        if not self.sheet.hasAlphaChannel():
            raise ValueError('试稿图集需有透明背景')
        self.parts = {}

    def part(self, mask):
        if mask not in self.parts:
            shape = path(mask)
            box = shape.boundingRect().toAlignedRect()
            texture = QPixmap(box.size())
            texture.fill(Qt.transparent)
            with QPainter(texture) as painter:
                painter.setRenderHint(QPainter.Antialiasing)
                painter.translate(-box.x(), -box.y())
                painter.setClipPath(shape)
                painter.drawPixmap(box, self.sheet, box)
            self.parts[mask] = (box.x(), box.y(), texture)
        return self.parts[mask]


def layer(q, sheet, mask, dx=0., dy=0.):
    x, y, part = sheet.part(mask)
    q.drawPixmap(QPointF(x+dx, y+dy), part)


DARK = '#482939'
EDGE = '#774349'
HAIR = 'M68 1 L620 1 L620 407 L503 421 L465 420 Q438 420 425 396 Q379 411 323 407 L309 420 Q282 454 227 433 L213 415 L93 415 Z'
TAIL = 'M62 447 L110 439 Q160 411 205 418 L220 420 L268 421 L302 410 L309 439 L291 477 L284 519 L262 573 L233 657 L227 687 L61 687 Z'
BANGS = 'M245 300 L252 176 L406 167 L411 230 Q411 279 375 313 L385 321 Q340 326 314 299 L331 320 Q292 302 277 228 L256 301 Z'
HAT = 'M730 10 L1261 10 L1261 207 L1234 196 Q1255 166 1190 128 Q1114 87 1000 85 Q849 85 771 147 Q746 170 763 190 L737 208 Z'
VEIL = 'M691 251 L862 108 L1132 110 L1313 246 L1313 486 L1120 467 L1135 391 L1205 350 L1135 165 L853 170 L762 356 L875 424 L834 452 L730 454 L690 411 Z'


class Plum:
    """Rigid atlas pieces plus articulated sleeves, eyelids and facial features."""
    solid_hands = False
    embroidered = False
    def __init__(self, folder, palette="original"):
        from .colorway import pigment
        from functools import partial
        self.dye=partial(pigment,palette)
        self.base = Atlas(folder / 'change.png', palette)
        self.food = Atlas(folder / 'snack.png', palette)

    def paint(self, q, w, h, p, t):
        q.save()
        q.translate(w/2, 4)
        q.scale(h/850, h/850)
        q.translate(-360, 73)
        # Kasa veil behind the hair. Its inertia lags the heavier brim.
        if p.hat > .001:
            q.save()
            q.setOpacity(p.hat)
            self.head_joint(q, p)
            q.save()
            joint(q,350,85,-.67*p.tilt)
            q.translate(0,2-59*(1-p.hat))
            ink(q,'M98 176 Q156 32 356 52 Q541 53 601 169 Q606 218 505 233 L160 221 Q89 200 98 176 Z',
                grad(292,71,290,231,'#744638','#9e7664','#c89f82'),'#784837',3)
            q.restore()
            joint(q, 350, 120, .27*p.swing)
            layer(q, self.base, VEIL, -653, -58*(1-p.hat)+2*sin(t*3))
            q.restore()
        if hasattr(self,'long_hair'):
            self.long_hair(q,p,t)
        else:
            q.save()
            q.translate(p.lean, p.bob)
            joint(q, 236, 431, p.swing*.79 - p.tilt*.36)
            layer(q, self.base, TAIL)
            q.restore()
        self.body(q, p)
        for s, d, y in [(-1,p.left,p.ly),(1,p.right,p.ry)]:
            self.sleeve(q,s,p,d,y)
        q.save()
        self.head_joint(q, p)
        self.head(q, p)
        q.restore()
        self.arms(q, p, t)
        if p.lift > 0:
            for x, y, delay in [(104,285,0), (598,196,.7), (575,483,2.4)]:
                q.save()
                q.translate(x, y+12*cos(t*6+delay))
                s = p.lift*(.77+.32*sin(t*9+delay))
                q.scale(s,s)
                ink(q,'M0 -25 Q3 -3 17 0 Q3 2 0 25 Q-3 3 -17 0 Q-3 -3 0 -25 Z',
                    '#fff3bc','#dc9854',2)
                q.restore()
        q.restore()

    @staticmethod
    def head_joint(q, p):
        q.translate(p.lean, p.bob+p.nod)
        joint(q, 373, 397, p.tilt, HEAD_RATIO)

    def head(self, q, p):
        layer(q, self.base, HAIR)
        # Plane behind the swinging tassels, below the fixed plum blossom.
        ink(q,'M152 267 L196 259 L208 345 Q178 352 150 341 Z',
            grad(151,266,197,342,'#68464e','#533842','#553840'))
        q.save()
        joint(q,178,259,-p.tilt*.87+p.swing)
        layer(q,self.base,'M166 259 L191 259 L203 339 L154 340 Z')
        q.restore()
        layer(q,self.base,'M141 210 Q177 169 218 211 L215 248 Q191 277 151 259 Z')
        self.eye(q, 298, 325, p, -1)
        self.eye(q, 434, 301, p, 1)
        layer(q, self.base, BANGS)
        # Restore the temple lock above the lid, retaining the original silhouette.
        layer(q,self.base,'M401 194 Q429 248 461 263 L486 284 L489 317 L510 317 L515 222 Z')
        layer(q,self.base,'M222 265 L255 252 L248 299 L240 322 L224 332 Z')
        # Jaw and lips stay registered to the same chin even while looking around.
        q.save()
        q.translate(374, 365)
        q.rotate(-10)
        q.setPen(Qt.NoPen)
        q.setBrush(grad(-23,0,23,0,'#ffe3da','#ffe5da','#ffe3db'))
        q.drawEllipse(QPointF(0,0),23,9)
        if p.doze>.01 and p.mouth<.065:
            q.scale(1-.73*p.doze,1-.56*p.doze)
            ink(q,'M-16 1 Q0 10 17 -1',Qt.NoBrush,'#994a4a',2.6+2*p.doze)
        elif p.mouth > .065:
            q.scale(.69+.31*p.mouth, p.mouth)
            ink(q,'M-22 -10 Q-4 -14 21 -10 C26 3 15 28 0 28 Q-19 26 -22 -10 Z',
                grad(0,-10,0,26,'#a3424a','#f5978e','#ffb1a3'),'#993d44',2)
            ink(q,'M-17 -9 Q-3 -12 16 -9 Q0 -4 -17 -9','#fff5e9')
        else:
            q.scale((1-.74*p.cheek)*(1-.47*p.relax),1-.68*p.relax)
            ink(q,'M-16 1 Q0 10 17 -1',Qt.NoBrush,'#994a4a',2.6)
        if p.cheek > .01:
            q.setOpacity(p.cheek)
            ink(q,'M18 -9 Q10 -2 18 8',Qt.NoBrush,'#b76c5a',2.4)
            q.setBrush(QColor('#e99b49'))
            q.drawEllipse(QPointF(38,9),3.7,3.7)
        q.restore()
        if p.hat > .001:
            q.save()
            q.setOpacity(p.hat)
            joint(q,350,85,-.67*p.tilt)
            layer(q,self.base,HAT,-651,2-59*(1-p.hat))
            q.restore()

    @staticmethod
    def eye(q, x, y, p, side):
        q.save()
        q.translate(x,y)
        q.rotate(-10)
        if side < 0:
            q.scale(-1,1)
        # Both lashes and sclera use the same upper lid arc.
        k = p.eyes
        curve = p.happy_lids
        # Keep the original brow and temple. Cover only the illustrated open eye.
        patch=('M-39 -12 Q-21 -45 15 -42 Q43 -38 57 -9 L60 0 Q49 31 17 36 Q-20 41 -41 15 Z'
               if side<0 else
               'M-39 -17 Q-20 -49 16 -41 Q40 -39 56 -12 L59 -5 Q53 28 20 36 Q-18 41 -42 14 Z')
        ink(q,patch,grad(0,-41,0,37,'#ffdfd5','#ffe7de','#ffe2da','#ffdcd2'))
        if k<.68 and curve<.5:
            q.save()
            q.setOpacity((1-ease(k,.04,.68))*(1-2*curve))
            ink(q,'M-36 10 Q-2 24 39 11 Q3 27 -36 10','#e7b5aa')
            q.restore()
        eye = QPainterPath()
        eye.moveTo(-43,18-23*k-9*curve)
        eye.cubicTo(-25,34-94*k-47*curve,33,34-89*k-47*curve,48,15-20*k-9*curve)
        eye.cubicTo(40,32+5*k-45*curve,-28,34+9*k-45*curve,-43,18-23*k-9*curve)
        q.save()
        q.setClipPath(eye,Qt.IntersectClip)
        q.setOpacity(ease(k, .02, .2))
        q.fillPath(eye,grad(0,-34,0,32,'#c69392','#fff3f3','#fffbf4'))
        q.translate(side*p.look,2)
        q.setPen(pen('#673440',2.4))
        q.setBrush(grad(0,-32,0,31,'#321d30','#643342','#b56943','#ffca6a'))
        q.drawEllipse(QPointF(0,0),28,33)
        q.setPen(Qt.NoPen)
        for xx, yy, rx, ry, col in [(0,-4,9,17,'#793e2336'),(0,22,16,8,'#aaffdc82'),
                                     (-14,12,4,4,'#ffca81'),(15,-10,6,4,'#aa9981aa'),
                                     (side*-6,-17,6,6,'#fffafa'),(side*3,-10,2,2,'#fffdfc'),
                                     (10,23,3,4,'#fff8c1')]:
            q.setBrush(QColor(col))
            q.drawEllipse(QPointF(xx, yy),rx,ry)
        q.restore()
        lash = QPainterPath()
        lash.moveTo(-44,18-23*k-9*curve)
        lash.cubicTo(-21,32-98*k-49*curve,30,32-99*k-49*curve,52,10-21*k-9*curve)
        lash.lineTo(62,5-23*k-9*curve)
        lash.quadTo(55,17-15*k-9*curve,45,21-13*k-9*curve)
        lash.cubicTo(29,38-87*k-44*curve,-23,40-90*k-44*curve,-44,18-23*k-9*curve)
        ink(q,lash,DARK,'#3c2330',1.6)
        if p.brow>.01:
            q.setOpacity(p.brow*.55)
            ink(q,'M-24 -41 Q-6 -54 14 -46',Qt.NoBrush,'#905c5c',1.8)
        q.restore()

    def body(self, q, p):
        # The right sole stays planted. The left toe arcs out from under the pleats.
        q.save()
        self.step(q,p,-1)
        q.translate(-113*p.toe,-49*p.toe)
        joint(q,345,714,42*p.toe)
        ink(q,'M321 669 L373 669 L372 716 L317 719 Z','#ecd6d0',EDGE)
        layer(q,self.base,'M312 701 L375 704 L375 753 L310 753 Z')
        q.restore()
        q.save()
        self.step(q,p,1)
        layer(q,self.base,'M377 700 L438 700 L438 753 L377 753 Z')
        q.restore()
        q.save()
        joint(q,377,697,p.lean*.17)
        for i in range(-4,4):
            def hem(n):
                return (378+36*n - 15*p.toe + 2.5*n*abs(p.stride),
                        705-2.8*n*n-20*p.toe*max(0,-n/4)-13*abs(p.stride)-5*n*p.kick)
            x1, y1 = hem(i)
            x2, y2 = hem(i+1)
            pleat = QPainterPath()
            pleat.moveTo(378+14*i,473)
            pleat.lineTo(x1-1,y1-(i % 2)*3)
            pleat.quadTo((x1+x2)/2,(y1+y2)/2+1,x2+1,y2-(i % 2)*3)
            pleat.lineTo(378+14*(i+1),473)
            pleat.closeSubpath()
            ink(q,pleat,grad(x1,480,x1+12,y1,self.dye('#7e2731'),self.dye('#9a303a'),
                            self.dye('#c45053' if i%2 else '#af4144')),self.dye('#662334'),2.8)
            if self.embroidered:
                embroidery.panel(q,pleat,x1,y1,x2,y2,i)
        if self.embroidered:
            embroidery.spray(q,hem)
        q.restore()
        q.save()
        q.translate(p.lean,p.bob)
        ink(q,'M299 453 Q323 370 380 379 Q445 396 456 455 L425 493 L329 493 Z',
            grad(315,402,379,459,'#b89ea7','#fff9f0','#ead9df'),EDGE)
        layer(q,self.base,'M301 457 Q312 390 378 396 Q434 390 457 451 L406 460 L348 460 Z')
        ink(q,'M324 459 L432 459 L431 497 L323 497 Z',
            grad(324,459,430,485,*map(self.dye,('#842b37','#c95557','#8f2831'))),EDGE,3)
        layer(q,self.food,'M348 489 L426 488 L422 534 L435 570 L386 579 L345 569 L357 520 Z',-8,-11)
        if p.commission:
            # Close the notch in the sash that the folded sleeves usually hide.
            ink(q,'M323 458 Q378 461 432 458 L432 496 Q376 500 323 496 Z',
                grad(323,460,435,492,*map(self.dye,('#933135','#c85950','#942731'))),'#702734',2.5)
            ink(q,'M327 463 Q380 466 428 463',Qt.NoBrush,'#e48262',1.7)
            ink(q,'M324 492 Q377 489 431 492',Qt.NoBrush,'#792834',3)
        # Open gold-edged panels swing down independently of the hakama.
        if p.coat > .001:
            q.save()
            q.setOpacity(p.coat)
            q.translate(-656,-13*(1-p.coat))
            for s, mask in [
                (-1,'M978 414 L1007 414 Q1018 506 992 649 Q933 644 884 602 L911 557 L929 572 Q987 578 996 493 L989 465 L970 445 Z'),
                (1,'M1069 415 L1088 413 L1094 458 L1077 491 Q1072 560 1145 570 L1158 555 L1182 604 Q1144 639 1081 649 Q1053 498 1069 415 Z')
            ]:
                q.save()
                joint(q,1034+s*42,432,-s*(12*(1-p.coat)+3*p.lift)+p.swing*.24)
                q.save()
                q.translate(1034,0)
                q.scale(s,1)
                ink(q,'M43 440 Q88 421 98 492 L135 587 L73 607 L45 541 Z',
                    grad(45,442,95,593,'#fff8f0','#efddcf','#fdf0db'))
                q.restore()
                layer(q,self.base,mask)
                q.restore()
            layer(q,self.base,'M1006 469 L1069 469 L1065 576 L1005 576 Z')
            q.restore()
        if self.embroidered:
            embroidery.clasp(q)
        q.restore()

    @staticmethod
    def step(q,p,side):
        if not (p.stride or p.kick or p.brake):
            return
        x=376+side*31
        lift=max(0,side*p.kick)
        dx=side*(p.stride*78+40*p.brake)
        dy=-54*lift-7*abs(p.stride)
        ink(q,f'M{x-22} 628 L{x+22} 628 L{x+dx+22} {715+dy} L{x+dx-22} {715+dy} Z',
            grad(x,650,x,718,'#d7b8b2','#fff5eb'),EDGE,2.4)
        q.translate(dx,dy)
        joint(q,x,711,side*(21*p.stride-14*p.brake)-13*p.kick)

    def sleeve(self, q, s, p, distance, y):
        if p.commission and distance>64:
            # Join the raised cuff to the shoulder. The salute draws its own forearm.
            high=s<0 and p.cover>=.5
            q.save()
            q.translate(377+p.lean,435+p.bob)
            q.scale(s,1)
            a=distance
            dy=y-(435+p.bob)
            end=dy+(123 if high else 99)
            ink(q,f'M39 -23 Q75 -42 {a+8} {dy+1} L{a+20} {end-37} Q{a+6} {end+3} {a-43} {end-1} Q60 62 39 -23 Z',
                grad(61,-14,77,85,'#c4a4ac','#fff9ef','#efd6d6','#b88d9c'),'#794550',3.2)
            ink(q,f'M54 -11 Q73 21 {a-23} {end-13} Q71 52 54 -11 Z','#42996975')
            q.restore()
            if high:
                return
        q.save()
        q.translate(377+p.lean,0)
        if s < 0:
            q.scale(-1,1)
        x = distance
        ay = 435 + p.bob
        k = p.coat
        end = y + (69+max(0,551-y)*.37)*(1-.32*k)
        hem = max(111 + .22*(x-40) + s*p.swing*.53,x+23)
        drape = QPainterPath()
        drape.moveTo(49,ay-27)
        drape.cubicTo(104,ay-16, 104, y-10, hem+21,end-30)
        drape.quadTo(hem+4,end+3,hem-11,end+7)
        drape.cubicTo(min(x-18,hem-42),end-13,x-36,y+38,x-18,y-3)
        drape.quadTo(28,ay+41,49,ay-27)
        tones=map(self.dye,('#b59aa7','#fffbf4','#f6e6e5','#cdb6c3','#fff7ed'))
        ink(q,drape,grad(38,ay,hem+15,end,*tones),EDGE,3.8)
        if k:
            q.save()
            q.setOpacity(k)
            ink(q,drape,grad(39,ay,hem,end,'#c09d8b','#fff8e6','#edd7c5','#fffae7'),EDGE,3)
            q.restore()
        fold = QPainterPath()
        fold.moveTo(60, ay+7)
        fold.quadTo(86,ay+26, x+15, y-11)
        fold.quadTo(103,ay+13,60,ay+7)
        ink(q,fold,'#30613f57')
        if self.embroidered:
            embroidery.sleeve_trim(q,drape,x,y,hem,end)
        seam = QPainterPath()
        seam.moveTo(x+15,y-12)
        seam.quadTo(x+14,y+38,hem-7,end-7)
        q.setPen(pen('#fffbfa',14))
        q.drawPath(seam)
        line = pen(self.dye('#ac4144'),7)
        line.setDashPattern([3,1.6])
        q.setPen(line)
        q.drawPath(seam)
        if k:
            q.save()
            q.setOpacity(k)
            q.setPen(pen('#dbab64',7))
            q.drawPath(seam)
            q.restore()
        q.translate(x,y+7)
        q.rotate(-18)
        q.setOpacity(1-p.resting)
        ink(q,'M-18 -12 Q-3 -43 19 -25 Q39 7 4 41 Q-18 30 -18 -12 Z',
            grad(0,-22,14,33,'#573445','#856071','#ceafbd'),'#fff2e6',4)
        q.restore()

    def pastry(self,q,p,t):
        joint(q,0,0,-4+3*sin(t*5),.62+.38*p.snack)
        layer(q,self.food,'M342 428 L349 426 Q357 392 399 398 L428 392 L425 420 L433 422 L423 488 L363 495 L343 457 Z',-388,-467)

    def arms(self, q, p, t):
        x = 377+p.lean
        if p.snack > .001:
            q.save()
            q.setOpacity(p.snack)
            q.translate(x+p.right-35, p.ry+22*(1-p.snack))
            self.pastry(q,p,t)
            q.restore()
        elif p.letter > .001:
            q.save()
            q.setOpacity(p.letter)
            q.translate(x, p.ly)
            joint(q,0,0,0,.76+.24*p.letter+.075*p.lift)
            if p.scroll:
                ink(q,'M-78 -32 L78 -32 L78 7 L-78 7 Z',
                    grad(0,-32,0,7,'#b98340','#fff0c2','#cb904d'),'#7f4934',3)
                for s in (-1,1):
                    q.fillRect(62*s-5,-34,10,44,QColor('#9c4037'))
                ink(q,'M-9 -34 L9 -34 L9 10 L-9 10 Z','#be443b')
                layer(q,self.base,'M1692 451 L1733 451 L1733 489 L1692 489 Z',-1712,-485)
            else:
                layer(q,self.base,'M1640 437 L1783 437 L1783 503 L1640 503 Z',-1712,-489)
            q.restore()
        for s, d, y in [(-1,p.left,p.ly),(1,p.right,p.ry)]:
            if p.commission and s<0 and p.cover>=.5:
                continue
            q.save()
            q.translate(x+s*d,y)
            resting=float(p.resting>.72) if self.solid_hands else p.resting
            if self.solid_hands:
                q.rotate(s*(32*p.resting*(1-p.resting)-6*p.cover))
            if resting:
                q.save()
                q.setOpacity(resting)
                if s<0:
                    layer(q,self.base,'M341 565 Q350 554 370 549 Q383 554 378 576 Q359 583 341 565 Z',-361,-553)
                else:
                    layer(q,self.base,'M380 570 Q379 550 391 549 L414 565 Q400 584 380 574 Z',-397,-553)
                q.restore()
                q.setOpacity(1-resting)
            if s < 0:
                opening=ease(p.cover,.24,.72)
                if self.solid_hands:
                    opening=float(p.cover>.36)
                if opening < 1:
                    q.setOpacity((1-opening)*(1-resting))
                    layer(q,self.food,'M333 470 Q335 439 365 452 L371 469 Q369 489 342 490 Z',-352,-469)
                if opening > 0:
                    q.setOpacity(opening*(1-resting))
                    q.rotate(-49*(1-p.cover))
                    layer(q,self.food,'M971 410 L980 385 L986 384 Q1000 362 1013 373 Q1023 388 988 438 Z',-994,-398)
            else:
                layer(q,self.food,'M441 470 Q442 441 411 452 L406 471 Q409 488 435 490 Z',-423,-469)
            q.restore()
