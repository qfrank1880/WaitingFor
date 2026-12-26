"""Original desktop miko. Separate tracks for gaze, expression, grip and weight.
All coordinates are in a 420 x 460 stage. The visitor's left is always negative X.
"""
from dataclasses import dataclass, fields
from functools import lru_cache
from math import sin, cos, pi
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QPainterPath, QLinearGradient, QRadialGradient, QPen
from .motion import path, ease, pulse


def hold(x, a, b, c, d):
    return ease(x,a,b)-ease(x,c,d)


@dataclass(frozen=True, slots=True)
class Act:
    turn: float = 0
    gaze: float = 0
    lids: float = 1
    joy: float = 0
    mouth: float = 0
    smile: float = 0
    chew: float = 0
    bow: float = 0
    tilt: float = 0
    bob: float = 0
    lean: float = 0
    trail: float = 0
    skirt: float = 0
    lx: float = 71
    ly: float = 311
    rx: float = 71
    ry: float = 311
    snack: float = 0
    bite: float = 0
    cover: float = 0
    coat: float = 0
    hat: float = 0
    letter: float = 0
    toe: float = 0
    sparkle: float = 0
    startle: float = 0

    def mix(self, after, t):
        if t >= 1:
            return after
        if t <= 0:
            return self
        return Act(*(getattr(self,f.name)*(1-t)+getattr(after,f.name)*t for f in fields(self)))


def sample(state, elapsed, duration, clock, previous=None, still=False):
    if still:
        return (Act(coat=1,hat=1,letter=1,lx=41,rx=41,ly=285,ry=285,smile=.36)
                if state in ('F3','F4') else Act())
    u = min(1.,elapsed/duration)
    w = 2*pi*clock/3.8
    breath = 1.75*sin(w)+.36*sin(2*w-.5)
    trail = .94*sin(w-.95)
    arm = 71+1.3*sin(w-.4)
    blend = min(.42,duration*.26)
    if state == "awake":
        def glance(v):
            return -hold(v,.244,.36,.421,.514)+hold(v,.511,.59,.663,.769)
        yaw = glance(u)
        lag = glance(u-.021)-yaw
        look = glance(u+.032)
        blink = max(hold(u,.139,.153,.181,.203),hold(u,.727,.738,.747,.764),
                    pulse(u,.798,.808,.825))
        p = Act(turn=yaw, gaze=look, lids=1-blink, tilt=1.4*yaw,
                bow=1.55*blink, lean=5*glance(u-.027), bob=breath, trail=trail+9*lag,
                skirt=lag*3, lx=arm, rx=arm, ly=311+breath, ry=311+breath)
    elif state == "F0":
        # Two sleepy blinks, a deeper nod, one small recoil, then an embarrassed smile.
        tired = .73*pulse(u,.015,.069,.127)+hold(u,.13,.192,.427,.459)
        nod = .28*pulse(u,.028,.075,.15)+hold(u,.19,.377,.414,.472)
        snap = pulse(u,.422,.463,.539)
        settle = pulse(u,.489,.535,.614)
        raised = hold(u,.426,.467,.66,.728)
        glance = hold(u,.538,.595,.648,.694)
        grin = hold(u,.674,.727,.81,.89)
        hands = 71-50*raised
        hand_y = 311-51*raised+breath-9*snap
        p = Act(turn=-.42*nod+.56*glance, gaze=-.45*nod+glance, lids=1-tired+.27*snap,
                joy=grin, mouth=.84*snap+.55*grin, smile=grin,
                bow=23*nod-5*snap, tilt=-10*nod+2.2*settle+2.1*grin,
                bob=breath+9*nod-9*snap+3*settle,lean=-9*nod,
                trail=trail+6*nod-7*settle+4*pulse(u,.532,.59,.69),
                skirt=3*nod-2*settle, lx=hands,rx=hands,ly=hand_y,ry=hand_y,
                startle=hold(u,.437,.463,.494,.542))
    elif state == "E0":
        # The pastry is held for a beat before each bite. Chewing moves the cheeks.
        up = ease(u,.035,.171)
        bite = hold(u,.216,.292,.36,.431)+hold(u,.622,.686,.739,.813)
        eyes = hold(u,.264,.296,.413,.488)+hold(u,.682,.709,.78,.841)
        chew = (hold(u,.352,.389,.528,.585)+hold(u,.738,.802,.925,.995))
        glance = -hold(u,0,.038,.091,.15)+hold(u,.493,.546,.572,.625)
        y = 305-33*up-28*bite+breath
        x = 70-48*up
        p = Act(turn=.27*glance,gaze=.95*glance,lids=1+.16*pulse(u,.11,.178,.245)-.23*chew,
                joy=eyes, mouth=.72*pulse(u,.194,.261,.312)+.64*pulse(u,.61,.67,.705),
                smile=eyes+.32*up,chew=chew*(.7+.3*cos(2*pi*u*17)),
                bow=5*bite,tilt=2*glance-3*chew,bob=breath+3*bite,
                trail=trail+2*bite, lx=x,rx=x,ly=y,ry=y,snack=ease(u,.026,.143),
                bite=.56*ease(u,.335,.37)+.44*ease(u,.725,.755))
    elif state in ("E1","F1"):
        eating = state == "E1"
        p = Act(lids=1.24, mouth=.23 if eating else .37,chew=.58 if eating else 0, tilt=-2, bob=-4,
                lx=6 if eating else 41,ly=223 if eating else 284,rx=59,ry=302,
                cover=float(eating),trail=-3,startle=.4)
        blend = duration*.96
    elif state == "F2":
        p = Act(lids=.035,bow=6,bob=5, lx=55,ly=284,rx=55,ry=284,
                coat=ease(u,0,.74),hat=ease(u,.08,.98),trail=3)
        blend = duration*.8
    elif state == "F3":
        # Right heel stays down. Smile opens after the letter is level.
        rise = pulse(u,.034,.24,.438)
        happy = hold(u,.227,.33,.586,.736)
        arms = 288-15*ease(u,.04,.23)+12*ease(u,.63,.963)+breath*.5
        p = Act(lids=1+.18*rise,joy=happy,smile=1,mouth=.57*rise+.87*happy,
                tilt=-3.3*happy,bow=-3*rise, bob=breath-7*rise+2*pulse(u,.39,.482,.57),
                lean=4*rise,trail=trail-4*rise+5*pulse(u,.245,.357,.506),
                skirt=3*pulse(u,.18,.31,.548),lx=41,rx=41,ly=arms,ry=arms,
                coat=1,hat=1,letter=ease(u,.002,.15),
                toe=hold(u,.075,.256,.661,.93),sparkle=hold(u,.2,.313,.568,.82))
        blend = min(duration*.17,.265)
    else:
        blink = hold(elapsed%4.23,1.18,1.27,1.33,1.47)
        p = Act(lids=1-blink,smile=.45,tilt=-1.2, bob=breath*.56,
                trail=trail*.6,lx=41,rx=41,ly=285+breath*.46,ry=285+breath*.46,
                coat=1,hat=1,letter=1)
    return previous.mix(p,ease(elapsed,0,blend)) if previous else p


# The same drawing primitives are used for desktop and video output.
@lru_cache(maxsize=256)
def col(c):
    return QColor(c)


@lru_cache(maxsize=256)
def stroke(c, width):
    return QPen(col(c),width,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin)


@lru_cache(maxsize=96)
def shade(a,b,*colors):
    g=QLinearGradient(0,a,0,b)
    for i,c in enumerate(colors):
        g.setColorAt(i/(len(colors)-1),col(c))
    return g


def brush(c):
    return col(c) if isinstance(c,str) else Qt.NoBrush if c is None else c


def draw(q,d,c=None,b=None,n=1.5):
    s=path(d) if isinstance(d,str) else d
    if c is not None:
        q.fillPath(s,brush(c))
    if b is not None:
        q.strokePath(s,stroke(b,n))


def dot(q,x,y,rx,ry,c,b=None,n=1):
    q.setBrush(brush(c))
    q.setPen(stroke(b,n) if b else Qt.NoPen)
    q.drawEllipse(QPointF(x,y),rx,ry)


def line(q,x,y,a,b,color,n=1):
    q.setPen(stroke(color,n))
    q.drawLine(QPointF(x,y),QPointF(a,b))


def plum(q,x,y,size,red=False):
    q.save()
    q.translate(x,y)
    q.scale(size/14,size/14)
    for _ in range(5):
        dot(q,0,-7,6.8,7.45,'#ce3540' if red else '#fff8f1',
            '#8b2434' if red else '#925e58',.94)
        q.rotate(72)
    for _ in range(5):
        line(q,0,0,0,-6,'#ecb452',1)
        dot(q,0,-6,1.3,1.3,'#f8cf74')
        q.rotate(72)
    dot(q,0,0,2.5,2.5,'#ffd880','#c9894b')
    q.restore()


INK='#291c2a'
HAIR='#281c28'
CLOTH='#613140'
SKIN='#fff0e4'
RED='#bd273e'
SILK='#fff9f5'
GOLD='#d89d51'


def back_hair(q,p):
    q.save()
    q.translate(p.lean*.78,p.bob*.72)
    q.rotate(p.trail*.22)
    draw(q,'M-90 167 C-106 199 -95 241 -127 280 Q-151 321 -125 354 Q-107 383 -64 366 L75 356 Q136 377 138 336 C159 307 105 258 101 187 Q91 148 57 144 Z',
         shade(160,381,'#301f2b','#392434','#533746'),HAIR,2.4)
    for sign in (-1,1):
        q.save()
        q.scale(sign,1)
        q.translate(92,195)
        q.rotate(sign*p.trail*.72-1.6+.15*p.bob)
        # Each curl has its own attachment and local motion.
        draw(q,'M-28 -22 C22 -18 11 48 37 77 C73 120 24 133 55 155 Q37 155 25 141 Q43 173 61 157 Q48 194 14 175 Q16 186 34 186 C-39 206 -65 111 -54 46 Z',
             shade(0,192,'#33232d','#432e3b','#59404c','#72505a'),HAIR,2.2)
        draw(q,'M6 16 C-4 82 56 62 36 145 C45 92 -5 95 6 16 M-15 59 Q-25 109 5 133 Q-5 111 4 99 Q-10 93 -15 59 M-27 140 Q-11 172 20 179 Q-7 184 -27 140','#4b312f40')
        draw(q,'M21 41 C59 106 81 79 44 151 C73 75 45 118 21 41','#654450',HAIR,1.2)
        draw(q,'M-13 10 Q-24 71 3 98 M7 112 Q-7 151 24 160 M0 167 Q-34 149 -21 118',None,'#8f34202e',1.6)
        draw(q,'M25 88 Q37 98 33 124 L29 114 L28 119 Z M-10 128 L-5 138 L-6 143 L-12 135 Z','#41643e50')
        q.restore()
    q.restore()


def hair_tie(q,p):
    q.save()
    q.translate(-98+p.lean,239+p.bob*.82)
    q.rotate(-10+p.trail*1.8)
    draw(q,'M-6 0 C-19 -12 -55 -2 -44 11 Q-38 23 -4 4 Q-33 23 -28 30 Q-17 36 0 5 L17 30 L24 23 L6 3 L17 -5 Z',
         shade(-5,28,'#d84042','#922738','#c83a46'),CLOTH,1.7)
    draw(q,'M-5 1 Q-46 1 -36 11 Q-31 16 -5 1','#672134')
    draw(q,'M-4 4 Q-6 25 -40 48 L-26 47 L-25 56 Q-2 36 3 4',RED,CLOTH,1.65)
    dot(q,0,0,8,7,'#d9433d',CLOTH,1.6)
    line(q,-2,-5,-4,4,GOLD,1)
    q.restore()


def eye(q,p,side):
    q.save()
    q.translate(37*side,198.5)
    q.scale(side*(1+.12*p.turn*side),1)
    k=p.lids*(1-p.joy)
    rest=10-14*p.joy
    # One shared edge for the eyelash and the clipping path.
    a=QPainterPath()
    a.moveTo(-18,rest-12*k)
    a.cubicTo(-13,rest+6-33*k-15*p.joy,10,rest+7-34*k-17*p.joy,21,rest-16*k)
    a.cubicTo(19,rest+6+7*k, -10,rest+7+6*k,-18,rest-12*k)
    if k>.02:
        q.save()
        q.setClipPath(a,Qt.IntersectClip)
        q.setOpacity(ease(k,.02,.24))
        draw(q,a,shade(-17,14,'#c79697','#fff6f4','#fffdfa'))
        q.translate(-2+side*(p.gaze-p.turn*.6)*5.8, 1+p.bow*.09)
        dot(q,0,0,13.55,17.4,shade(-15,16,'#271e2c','#5a3030','#a8562d','#ffba57'),'#5d3336',1)
        dot(q,0,-3,5.6,10.5,shade(-12,6,'#291a28','#642c2a'))
        draw(q,'M-11 5 Q1 15 11 4 Q10 18 0 17 Q-10 15 -11 5','#afefa752')
        dot(q,.2,12,7.4,3.7,'#edffd686')
        dot(q,side*-4,-9,3.45,3.1,'#fffdf4')
        dot(q,side*5,-6,1.38,1.25,'#fff1dc')
        dot(q,-8,6,1.54,1.54,'#ffe2a0')
        dot(q,7,9,1,1,'#fffaec')
        q.restore()
    lash=QPainterPath()
    lash.moveTo(-18,rest-12*k)
    lash.cubicTo(-14,rest+4-37*k-18*p.joy,11,rest+3.7-39*k-19*p.joy,22,rest-18*k-1)
    lash.lineTo(25,rest-19*k-3)
    lash.quadTo(24,rest-14*k,19,rest-11*k+1.2)
    lash.cubicTo(8,rest+9-32*k-16*p.joy,-12,rest+8-33*k-16*p.joy,-18,rest-12*k)
    draw(q,lash,'#331d29','#251721',.75)
    if k>.4:
        line(q,18,rest-19*k,20,rest-21*k-1,INK,1.1)
    q.translate(-1,-23-4*p.startle+3*(1-k))
    q.rotate(-1+4*p.joy)
    draw(q,'M-14 -2 Q-3 -6 10 -2 Q-4 -4 -14 -1','#6a3b3b','#74453d',.7)
    q.restore()


def face(q,p):
    q.save()
    q.translate(29*p.turn, 4*p.bow/12)
    q.scale(1-.09*p.turn*p.turn+.018*p.chew,1)
    dot(q,0,174,83,63,shade(136,235,'#f8cfc1','#ffede0','#ffe9db'))
    draw(q,'M-81 174 Q-79 240 0 240 Q84 238 81 172',shade(175,239,'#ffe8dc','#fff0e2','#ffebdd'),'#7c4942',1.3)
    for sign in (-1,1):
        cx=sign*52
        blush=QRadialGradient(cx,215,18+4*p.joy)
        blush.setColorAt(0,col('#91ff9485'))
        blush.setColorAt(1,col('#00ffac91'))
        dot(q,cx,215,18+6*p.joy,14,blush)
        for offset in (-5,0,5):
            line(q,cx+offset,216,cx+offset+1.8,212,'#77df8070',1)
        eye(q,p,sign)
    q.save()
    q.translate(p.turn*2,226-p.mouth*4)
    if p.mouth>.015:
        q.scale(.21+.23*ease(p.mouth,0,.34)+p.smile*.52+.16*p.startle, .04+p.mouth)
        draw(q,'M-13 -5 Q-3 -7 13 -5 C11 14 -10 18 -13 -5',
             shade(-6,10,'#9d3b49','#ee8078','#ffa08b'),'#8a3c3e',1.6)
        draw(q,'M-10 -4 Q0 -6 10 -4 Q1 -1 -10 -4','#fff8ed')
    else:
        q.scale(1+1.1*p.smile,1)
        lip=QPainterPath()
        lip.moveTo(-2.45,0)
        lip.quadTo(0,-.65+3.6*p.smile,2.45,0)
        draw(q,lip,None,'#854c46',1.4)
    if p.chew>.01:
        q.setOpacity(p.chew)
        draw(q,'M4 -3 Q2 0 4 3',None,'#aa6150',1.3)
        dot(q,13,0,1.8,1.7,'#edac50','#a85939',.7)
    q.restore()
    q.restore()


def hair(q,p):
    q.save()
    q.translate(p.turn*22,p.bow*.31)
    base=shade(62,247,'#422c35','#523743','#442d38','#352331')
    draw(q,'M-100 169 C-101 96 -51 66 -5 63 C49 60 104 91 102 172 L77 191 Q68 166 36 141 Q28 173 3 186 Q-31 173 -44 144 L-75 195 Z',base)
    for s in (-1,1):
        q.save()
        q.scale(s,1)
        q.translate(1.35*p.turn*s,0)
        draw(q,'M23 93 C92 91 120 196 81 232 L93 224 Q85 241 62 245 L67 238 L47 237 Q75 229 68 203 Q63 176 45 153 C55 168 54 176 57 179 Q30 167 23 133',
             base,HAIR,1.25)
        draw(q,'M59 120 C103 165 84 218 63 230 Q97 220 96 181 Q103 147 59 120','#4030212f')
        draw(q,'M73 158 Q90 192 65 226 M89 209 Q88 224 80 229',None,'#6d241522',1.35)
        draw(q,'M-1 87 Q19 59 53 101 Q22 73 0 87','#331e2b')
        draw(q,'M52 105 Q75 113 79 131 L73 129 L72 134 L66 129 L62 133 L55 123 L57 125 Z','#578f6572')
        dot(q,49,120,2.2,3.6,'#54795c6b')
        q.restore()
    q.translate(p.turn*6,p.bob*.18)
    q.translate(0,104)
    q.rotate(p.trail*.43)
    q.translate(0,-104)
    draw(q,'M-47 120 Q-45 166 -23 181 L-26 172 Q-14 190 4 192 L-1 185 Q12 195 20 187 Q13 185 11 179 C31 158 34 123 18 98',
         shade(107,194,'#503442','#4e3340','#402c38'),HAIR,1.6)
    draw(q,'M-24 104 Q-35 139 -24 167 Q-29 135 -24 104 M7 114 Q16 147 1 170 Q21 151 7 114','#66362230')
    draw(q,'M-18 127 L-12 132 L-9 126 L-4 131 L-2 126 L4 129 L3 139 L-4 137 L-9 141 L-10 136 L-17 140 Z','#597f6376')
    dot(q,10,132,2.4,3.8,'#5a966679')
    q.restore()
    # A two-piece lock hangs below each cheek. The pin stays on screen left.
    for s in (-1,1):
        q.save()
        q.translate(88*s+16*p.turn,184)
        q.scale(s,1)
        q.rotate(p.trail*.5*s)
        draw(q,'M-3 -13 C32 23 -14 52 7 71 Q-8 70 -11 57 Q-23 78 -7 88 C-32 86 -34 62 -16 43 Q-6 37 -8 17',
             shade(0,92,'#382330','#543344','#684856'),HAIR,1.7)
        draw(q,'M0 8 C9 44 -22 45 -20 74',None,'#7732202d',1.2)
        q.restore()
    q.save()
    q.translate(-84+18*p.turn,158+p.bow*.22)
    q.save()
    q.rotate(-p.tilt*.86+p.trail*1.9)
    for dx in (-4.5,4.5):
        line(q,dx,6,dx,27,'#a32134',2)
        dot(q,dx,24,3.1,3,'#ffcf69','#953e29')
        q.save()
        q.translate(dx,27)
        draw(q,'M0 0 Q4 2 4 25 Q0 27 -4 25 Q-4 2 0 0',shade(0,26,'#bc1c31','#ed4539'),'#652034',1.15)
        line(q,-1,5,-2,22,'#fd7955',.95)
        q.restore()
    q.restore()
    plum(q,0,0,16)
    plum(q,-13,12,8)
    q.restore()

def skirt(q,p):
    # Feet on a common ground line. Only the screen-left toe lifts.
    for s in (-1,1):
        q.save()
        up=p.toe if s<0 else 0
        q.translate(22*s-70*up,412-30*up)
        q.rotate(37*up)
        draw(q,'M-15 -36 L12 -35 L16 6 Q19 21 1 21 Q-19 22 -16 8 Z','#583039',INK,2.1)
        draw(q,'M-14 -28 L11 -30 L15 5 Q15 16 0 15 Q-17 15 -15 6 Z',shade(-8,14,'#dfccd2','#fffdf9'),'#74484e')
        draw(q,'M-16 1 Q-8 0 1 7 Q8 -1 15 0 L15 5 Q7 5 2 12 L0 14 Q-4 6 -16 6 Z','#c3333b','#84212e',1)
        q.restore()
    q.save()
    q.translate(0,p.bob*.24)
    q.rotate(p.skirt*.4)
    draw(q,'M-35 275 Q-53 330 -96 387 Q-10 435 96 387 Q50 324 35 275 Z','#7c2338',INK,2.1)
    def edge(i):
        return (i*22+1.1*p.skirt-8*p.toe,411-1.36*i*i-9*p.toe*max(0,-i/4))
    for i in range(-4,4):
        x,y=edge(i)
        a,b=edge(i+1)
        d=QPainterPath(QPointF(i*8+p.lean,278))
        d.quadTo(i*13+p.lean,341,x,y)
        d.quadTo((x+a)/2,(y+b)/2+3,a,b)
        d.quadTo((i+1)*13+p.lean,334,(i+1)*8+p.lean,278)
        d.closeSubpath()
        draw(q,d,shade(286,412,'#6f1e32','#b72843','#df4741' if i%2 else '#c4363c'),'#6d2435',1.55)
        line(q,i*9+p.lean,297,x*.86,y-17,'#42701a36',1.3)
    q.restore()


def torso(q,p):
    q.save()
    q.translate(p.lean,p.bob)
    draw(q,'M-30 221 L-51 259 L-35 287 L39 287 L50 249 L26 220 Z',
         shade(231,285,'#c5a6ae','#fff9f5','#eddade'),CLOTH,2)
    draw(q,'M-24 229 L0 262 L26 229 Z',SKIN,CLOTH)
    draw(q,'M-28 232 L-20 228 L9 259 L4 266 Z M27 231 L21 227 L-15 268 L-8 269 Z',RED,CLOTH)
    draw(q,'M-38 235 L-26 229 L5 265 L-2 276 Z M27 231 L37 235 L-4 282 L-19 282 Z',SILK,'#9a5c62',1.25)
    draw(q,'M-35 277 Q0 281 35 277 L37 297 L-36 297 Z',
         shade(277,298,'#971d38','#dc4145','#8c2135'),CLOTH,1.9)
    for s in (-1,1):
        q.save()
        q.scale(s,1)
        draw(q,'M2 296 L13 301 L21 338 L4 332 Z M0 294 Q35 276 25 309 Q18 308 0 300 Z',
             shade(289,334,'#dc3d42','#af273b','#d94743'),CLOTH,1.8)
        draw(q,'M5 297 L21 296 L10 300 Z','#a02a3c')
        q.restore()
    dot(q,0,297,6,7,'#d13939',CLOTH,1.7)
    if p.coat>.005:
        q.save()
        q.setOpacity(p.coat)
        for s in (-1,1):
            q.save()
            q.scale(s,1)
            q.rotate(-16*(1-p.coat)*.17)
            panel='M21 228 L44 236 Q50 309 91 354 Q63 378 24 377 Q14 305 21 228 Z'
            draw(q,panel,shade(222,378,'#d8bda6','#fffaf0','#e8cbb6','#fff7e9'),CLOTH,2.5)
            draw(q,'M24 234 Q16 304 27 373 Q59 373 88 353',None,GOLD,4.3)
            draw(q,'M29 234 Q21 290 31 370 Q62 368 83 351',None,'#e2b264',1.35)
            draw(q,'M30 351 Q44 326 73 342 M34 357 Q48 336 75 345 M47 362 Q67 352 74 355',None,'#d7a861',1.4)
            plum(q,48,345,10)
            plum(q,63,353,6)
            q.restore()
        line(q,-21,267,21,267,RED,3)
        for s in (-1,1):
            q.save()
            q.scale(s,1)
            draw(q,'M0 267 C22 247 24 284 1 268 Q11 279 10 307',None,RED,3.9)
            dot(q,10,307,3,5,RED,CLOTH)
            q.restore()
        plum(q,0,267,6,True)
        q.restore()
    q.restore()


def sleeve(q,p,s,x,y):
    q.save()
    q.translate(p.lean,0)
    q.scale(s,1)
    top=245+p.bob
    rise=ease(310-y,0,63)
    mid=74+3*rise
    end=y+39+35*rise+p.skirt*s
    d=QPainterPath(QPointF(24,top-12))
    d.cubicTo(60,top-13,mid+6,top+32,mid+20,end-17)
    d.quadTo(mid+6,end-2,mid-16,end)
    d.quadTo(x-24,y+32,x-16,y-8)
    d.quadTo(35,top+13,24,top-12)
    draw(q,d,shade(234,346,'#c4a7b4','#fffaf7','#efdee0','#fff9f5'),CLOTH,2)
    cuff=QPainterPath(QPointF(x-12,y-9))
    cuff.quadTo(x+6,y-13,mid+10,end-17)
    edge=QPainterPath(QPointF(x-11,y-4))
    edge.quadTo(x+12,y+8,mid+14,end-14)
    draw(q,cuff,None,'#a9797d',1.5)
    draw(q,edge,None,'#bc3241',2.8)
    line(q,mid-13,end-6,mid+12,end-17,'#e19787',1.65)
    if p.coat>.002:
        q.save()
        q.setOpacity(p.coat)
        draw(q,d,shade(242,349,'#bc998e','#fff9eb','#edccb7','#fff8eb'),CLOTH,2)
        draw(q,cuff,None,GOLD,4.2)
        q.restore()
    fold=QPainterPath(QPointF(46,top+7))
    fold.quadTo(mid-6,top+22,x-6,y-14)
    draw(q,fold,None,'#6ccfa8b6',2.1)
    q.translate(x,y-4)
    q.rotate(-25-26*rise)
    dot(q,0,0,12,9,'#643344',CLOTH,1.5)
    draw(q,'M-15 3 Q-20 -13 3 -12 Q14 -12 15 -3 Q-6 -10 -15 3',SILK,CLOTH,1.1)
    line(q,-12,-6,9,-10,RED,2)
    q.restore()


def hand(q,p,s,x,y):
    q.save()
    q.translate(p.lean+s*x,y+2)
    q.scale(s,1)
    grip=max(p.snack,p.letter,p.cover if s<0 else 0)
    q.rotate(-61*grip-12*p.startle)
    if s<0:
        q.scale(1+.16*p.cover,1+.19*p.cover)
    dot(q,0,-2,8.2,10.2,shade(-8,7,'#f7cab7','#fff0e1'),'#764145',1.7)
    draw(q,'M-6 -2 Q-12 1 -8 6 Q-6 9 -3 7 L3 8 Q10 5 8 -2',
         SKIN,'#774442',1.45)
    line(q,-4,7,-4,4,'#c78470',1)
    line(q,0,7,0,5,'#c78470',1)
    q.restore()


def parcels(q,p):
    if p.snack>.005:
        q.save()
        q.translate(p.lean+p.rx-22, p.ry-6+16*(1-p.snack))
        q.rotate(-6*(1-p.bite)+12*(1-p.snack))
        q.scale(.42+.58*p.snack,.42+.58*p.snack)
        q.setOpacity(ease(p.snack,0,.55))
        shape=path('M-26 2 Q-25 -26 13 -15 L25 -23 L22 -10 L27 2 L12 -4 Q-11 14 -26 2 Z')
        if p.bite>.01:
            cut=QPainterPath()
            cut.addEllipse(QPointF(-7,-20),12*p.bite,15*p.bite)
            shape=shape.subtracted(cut)
        draw(q,shape,shade(-20,6,'#ac4f24','#ffc15a','#ffdf80'),'#773927',1.6)
        dot(q,-17,-7,2.1,2.1,'#8e431e')
        draw(q,'M-13 -13 Q-9 -9 -11 -1 M-7 -7 L-2 -3 L4 -9 L10 -5 M-6 -2 L0 -9 L6 -3 L12 -8',None,'#ba6b2c',1.2)
        draw(q,'M-28 -4 L-6 1 L25 -6 L19 16 L-18 18 Z',shade(-5,19,'#ffefcb','#e5b888'),'#985a35',1.6)
        draw(q,'M-24 -4 L14 10 L20 2',None,'#cd9a64',1)
        q.restore()
    elif p.letter>.005:
        q.save()
        q.translate(p.lean, p.ly-5+11*(1-p.letter))
        q.setOpacity(ease(p.letter,0,.63))
        q.scale(.77+.23*p.letter,.5+.5*p.letter)
        d='M-46 -22 L46 -22 L46 21 L-46 21 Z'
        draw(q,d,shade(-22,22,'#fff6e7','#f6d6a4'),'#6b3540',2.5)
        draw(q,'M-44 19 L-8 -2 M44 19 L8 -2',None,'#c59c76',1.1)
        draw(q,'M-45 -21 L0 5 L45 -21','#fff3dc','#925343',1.7)
        plum(q,0,3,12,True)
        q.restore()


def kasa(q,p,front):
    if p.hat<.001:
        return
    q.save()
    q.setOpacity(p.hat)
    q.translate(p.turn*12, -29*(1-p.hat))
    if front:
        draw(q,'M-138 128 Q-115 69 -11 38 Q0 28 11 38 Q120 67 138 128 Q0 61 -138 128 Z',
             shade(36,129,'#c58b58','#fee3a9','#d59152'),CLOTH,2.2)
        for i in range(-6,7):
            v=i/6
            line(q,v*13,40,v*123,92+24*v*v,'#99b77a47',1.1)
        draw(q,'M-126 105 Q0 49 126 105 M-99 84 Q0 47 99 84 M-81 71 Q0 45 81 71',None,'#b2fff3ca',1.7)
        draw(q,'M-138 128 Q0 61 138 128',None,'#764336',7)
        draw(q,'M-138 128 Q0 61 138 128',None,'#ffdc9b',4.5)
    else:
        dot(q,0,126,138,56,'#b37854',CLOTH,2)
        for s in (-1,1):
            q.save()
            q.scale(s,1)
            q.rotate(p.trail*s*.6)
            draw(q,'M85 90 L128 117 Q139 195 168 230 Q184 242 167 250 Q153 253 165 270 Q172 288 139 284 Q99 300 73 273 Z',
                 '#dafff8ef','#955973',1.5)
            draw(q,'M119 115 Q129 219 160 239 Q132 223 146 273 Q109 202 119 115','#4caa92a7')
            q.restore()
    q.restore()


class Miko:
    sample=staticmethod(sample)

    @staticmethod
    def paint(q,w,h,p,t):
        q.save()
        q.translate(w/2,4)
        q.scale(h/460,h/460)
        dot(q,0,431,77-7*p.toe,6.5,'#212c2032')
        dot(q,0,431,53-6*p.toe,4,'#19221923')
        back_hair(q,p)
        hair_tie(q,p)
        skirt(q,p)
        torso(q,p)
        wrists=((-1,p.lx,p.ly),(1,p.rx,p.ry))
        for args in wrists:
            sleeve(q,p,*args)
        q.save()
        q.translate(p.lean,p.bob+p.bow)
        q.translate(0,234)
        q.rotate(p.tilt)
        q.translate(0,-234)
        kasa(q,p,False)
        draw(q,'M-105 201 C-124 28 120 10 107 196 Q104 240 64 241 Q0 239 -63 241 Q-101 237 -105 201 Z',
             shade(62,247,'#422c35','#523743','#442d38','#352331'),HAIR,2.5)
        face(q,p)
        hair(q,p)
        kasa(q,p,True)
        q.restore()
        parcels(q,p)
        for args in wrists:
            hand(q,p,*args)
        if p.sparkle>.01:
            for x,y,d in [(-121,187,.3),(117,205,.7),(138,161,.2),(-149,156,.6)]:
                q.save()
                q.translate(x,y-24*p.sparkle)
                q.rotate((1-p.sparkle)*54)
                size=(.68+.35*sin(t*6+d*6))*p.sparkle
                q.scale(size,size)
                if abs(x)<135:
                    plum(q,0,0,11)
                else:
                    draw(q,'M0 -14 Q1 -2 9 0 Q1 2 0 14 Q-2 1 -9 0 Q-2 -1 0 -14 Z','#fff8bd','#bb723c',1)
                q.restore()
        q.restore()
