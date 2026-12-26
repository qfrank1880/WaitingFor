"""Action-specific overlays for the original plum atlases (all anchors in source pixels)."""
from PySide6.QtCore import QPointF, Qt, QRectF
from PySide6.QtGui import QColor, QPainterPath, QRadialGradient
from .motion import HAIR, HAT, ease, grad, ink, joint, layer, path, pen


# One continuous patch, bounded by the ORIGINAL cheek and bang contours.
# The eyes never draw coloured ovals over the cheeks.
FACE = ('M240 335 L254 286 L277 249 Q289 297 336 320 L312 298 '
        'Q342 326 381 321 L374 313 Q403 290 408 224 Q428 252 460 264 '
        'L487 287 Q486 336 450 349 Q466 355 477 346 Q467 367 458 367 '
        'Q432 400 376 403 Q290 411 268 383 L287 377 Q257 379 240 335 Z')
IRIS = (
    'M271 324 C272 292 320 287 326 321 C336 367 268 371 271 324 Z',
    'M406 305 C406 267 452 266 461 298 C471 341 407 352 406 305 Z'
)
CAKE = (
    'M348 431 Q347 410 366 401 Q375 394 397 398 L428 392 L425 418 L429 427 L384 446 Z',
    'M1029 462 Q1029 443 1036 436 L1040 440 L1046 439 L1052 436 L1057 437 '
    'L1063 431 L1067 433 L1072 424 Q1084 426 1091 438 L1101 435 L1101 451 L1088 464 L1044 477 Z',
    'M1030 462 L1032 454 L1044 455 L1054 451 L1060 452 L1066 449 L1071 452 '
    'L1082 444 L1088 447 L1095 444 L1101 445 L1100 454 L1059 471 L1040 473 Z'
)
PAPER='M-45 -39 L-4 -28 L44 -45 L36 19 L-25 26 Z'


def blush(q,x,y,r,power):
    g=QRadialGradient(x,y,r)
    g.setColorAt(0,QColor(249,134,119,int(power)))
    g.setColorAt(1,QColor(255,172,157,0))
    q.setPen(Qt.NoPen)
    q.setBrush(g)
    q.drawEllipse(QPointF(x,y),r,r)


def eye(q, atlas, p, side):
    """The two lids meet along a single changing curve. No repeated lid outlines."""
    q.save()
    x,y=(298,325) if side<0 else (434,301)
    q.translate(x,y)
    q.rotate(-10)
    q.scale(side,1)
    k=min(1.14,max(0.,p.eyes))
    joy=p.happy_lids
    # Endpoints and controls go down together for sleep. On a smile, the
    # bottom lid rises to meet the top one instead. The lashes taper at both ends.
    yi=12-17*k-3*joy
    yo=11-16*k-6*joy
    arc=25-65*k-37*joy
    rim=arc+73*k
    top=QPainterPath(QPointF(-35,yi))
    top.cubicTo(-21,arc,20,arc-2,43,yo)
    if k>.013:
        aperture=QPainterPath(top)
        aperture.cubicTo(39,rim+10*k, -26,rim+10*k,-35,yi)
        q.save()
        q.setClipPath(aperture,Qt.IntersectClip)
        ink(q,aperture,grad(0,-32,0,33,'#975c5a','#f5dad6','#fff9f5','#fff6f1'))
        q.save()
        q.translate(side*(p.look+2*p.turn),p.look_down)
        q.scale(side,1)
        q.scale(1-.55*p.alarm,1-.55*p.alarm)
        # The irises and their highlights are taken from the same painted face.
        q.save()
        q.rotate(10)
        q.translate(-x,-y)
        layer(q,atlas,IRIS[0 if side<0 else 1])
        q.setClipPath(path(IRIS[0 if side<0 else 1]),Qt.IntersectClip)
        q.translate(x,y)
        q.rotate(-10)
        # Keep the reflected light clipped to the moving iris and both lids.
        ink(q,'M-19 11 Q-5 22 17 12 Q4 29 -14 21 Z',
            grad(0,11,0,24,'#00ffedc2','#80ffe7a8','#31ffbe7e'))
        ink(q,'M-20 -6 Q-12 -15 -5 -12 Q-11 -12 -20 -3 Z','#a1fff8e5')
        ink(q,'M11 9 Q15 7 18 8 Q17 12 13 12 Z','#c7fff6dc')
        q.restore()
        if p.gleam>.001:
            q.setOpacity(.83*p.gleam)
            q.translate(4,3)
            q.scale(.5+.5*p.gleam,.5+.5*p.gleam)
            ink(q,'M0 -10 Q1 -1 7 0 Q1 1 0 10 Q-1 1 -7 0 Q-1 -1 0 -10','#ffffda')
        q.restore()
        shade=QPainterPath(top)
        shade.cubicTo(23,arc+24,-19,arc+24,-35,yi)
        ink(q,shade,grad(0,.73*arc+.27*yi,0,.73*arc+.27*yi+16,'#78432832','#00282229'))
        q.restore()
    crease=QPainterPath(QPointF(-30,yi-9))
    crease.cubicTo(-16,arc-10,19,arc-10,33,yo-9)
    ink(q,crease,Qt.NoBrush,'#58ba645c',1.35)
    # Soft brown root, short corner lashes, highlight on the lash line.
    lash=QPainterPath(QPointF(-36,yi+1))
    lash.cubicTo(-22,arc-3-k,19,arc-5-k,42,yo-2)
    lash.quadTo(47,yo-1,51,yo-6)
    lash.quadTo(49,yo+2,42,yo+4)
    lash.cubicTo(20,arc+4+3*k,-20,arc+3+k,-36,yi+1)
    ink(q,lash,grad(-20,arc-4,26,yo+3,'#63423c','#351e26','#653835'))
    if k>.55:
        q.save()
        q.setOpacity(ease(k,.55,.97)*.66)
        wing=QPainterPath(QPointF(34,yo-7))
        wing.quadTo(44,yo-5,47,yo-14)
        wing.quadTo(46,yo-4,37,yo-2)
        ink(q,wing,'#653835')
        bottom=QPainterPath(QPointF(21,23))
        bottom.quadTo(34,19,38,11)
        ink(q,bottom,Qt.NoBrush,'#b7756b',1.1)
        q.restore()
    q.restore()





def expression(q,atlas,p):
    q.save()
    q.setClipPath(path(FACE),Qt.IntersectClip)
    ink(q,FACE,grad(347,241,370,404,'#f3c9be','#ffe3d9','#ffe9e0','#ffe1d8','#ffe1d9'))
    for x,y in [(289,367),(446,341)]:
        blush(q,x,y,50,74+42*p.happy_lids+23*p.cheek)
        q.setBrush(QColor('#93fff8ef'))
        q.drawEllipse(QPointF(x-2,y-6),3.8,1.5)
        for dx in (-8,0,8):
            q.setPen(pen('#47d37569',1.5))
            q.drawLine(QPointF(x+dx,y+6),QPointF(x+dx+3,y-2))
    q.translate(2.2*p.turn,0)
    q.save()
    q.translate(0,-4*p.brow+3*p.doze-5*p.alarm)
    ink(q,'M250 264 Q276 240 306 245 M389 229 Q421 212 455 231',Qt.NoBrush,'#99664443',2.3)
    q.restore()
    for sign in (-1,1):
        eye(q,atlas,p,sign)
    q.translate(374+2*p.cheek,366-3*p.mouth+2*p.cheek)
    q.rotate(-10)
    top=p.mouth
    fullness=p.cheek
    if p.alarm>.01:
        q.save()
        q.scale(.55+.54*top,.32+.78*top)
        ink(q,'M-14 8 C-17 -6 -9 -14 0 -13 C12 -14 16 2 13 10 Q11 15 0 13 Q-14 16 -14 8',
            grad(0,-12,0,14,'#983d44','#ef8f7e','#ffab95'),'#9b4240',1.7)
        q.restore()
    elif top>.028:
        q.save()
        q.scale((.36+.67*ease(top,0,.77))*(1-.27*p.alarm),.057+top+.22*p.alarm)
        ink(q,'M-22 -9 Q-2 -12 21 -10 C24 4 14 26 1 27 Q-19 27 -22 -9 Z',
            grad(0,-10,0,27,'#a84950','#f49388','#ffada1'),'#983e43',1.8)
        ink(q,'M-18 -8 Q-2 -11 14 -9 Q1 -4 -18 -8','#fff4ec')
        q.restore()
    else:
        q.save()
        span=16-8*p.relax-6*p.doze-6*fullness
        peak=9-8*p.relax-3*p.doze+2*fullness
        line=QPainterPath(QPointF(-span,0))
        line.quadTo(0,peak,span,-.6)
        ink(q,line,Qt.NoBrush,'#9b524a',2)
        q.restore()
    if fullness>.001:
        q.setOpacity(fullness)
        ink(q,'M10 -5 Q13 -1 10 3',Qt.NoBrush,'#b0665a',1.6)
        q.setPen(pen('#b16a32',.9))
        q.setBrush(QColor('#edaf5b'))
        q.drawEllipse(QPointF(27,4),2.4,2)
    q.restore()


def painted_head(self,q,p):
    if p.hat<.95 and hasattr(self,'locks'):
        q.save()
        q.setOpacity(1-p.hat)
        joint(q,340,34,-.46*p.swing)
        q.drawPixmap(QRectF(-112,-62,878,878),self.locks[2],QRectF(self.locks[2].rect()))
        q.restore()
    layer(q,self.base,HAIR)
    # Broken warm key light over the crown, with a cooler return at the sides.
    ink(q,'M186 170 Q227 57 335 54 C243 78 219 148 210 174 L206 152 Z M388 53 Q485 62 535 174 Q457 77 388 53 Z',
        grad(236,65,247,181,'#11ffe4ba','#62ffba8c','#09ffb171'))
    ink(q,'M203 155 Q229 113 257 119 L245 125 L279 117 L258 133 L260 125 L223 145 L235 133 Z M456 118 L473 122 L465 115 Q505 123 515 157 L492 139 L494 146 Z',
        grad(225,121,228,155,'#78ffe6c2','#45ffb782','#0affd5b8'))
    ink(q,'M255 98 Q226 141 223 203 M281 87 Q236 161 240 197 M476 139 Q511 176 493 243 M485 139 Q523 187 501 255',
        Qt.NoBrush,'#5ff2ba90',1.1)
    ink(q,'M533 230 Q560 298 481 342 Q542 301 533 230 Z M226 282 Q243 331 264 350 Q229 326 226 282 Z',
        '#45dfbbd8')
    # Fine reflected strands follow the head joint and the original parting.
    ink(q,'M359 59 Q305 76 288 150 Q296 83 359 59 Z M364 59 Q414 63 449 145 Q413 77 364 59 Z',
        '#42f0b9ab')
    ink(q,'M287 155 C310 120 335 132 347 144 L333 141 L339 148 L320 142 L316 149 L310 144 Z M398 133 Q428 117 447 128 L441 130 L447 134 L429 131 L429 137 L418 132 Z',
        '#25ffd6c1')
    ink(q,'M322 108 Q276 193 349 284 Q291 229 302 160 Z M432 116 Q464 162 453 224 Q458 169 432 116 Z',
        '#2befc3b3')
    # Keep the original pin, tassel and temple lock. No second outline at the brow.
    expression(q,self.base,p)
    if p.alarm>.01:
        for x,y,scale in [(216,267,1.1),(492,231,.78),(473,327,.59)]:
            q.save()
            q.setOpacity(p.alarm)
            q.translate(x,y+21*(1-p.alarm))
            q.scale(scale,scale)
            ink(q,'M0 -17 C-4 -5 -17 11 0 14 C17 11 4 -5 0 -17 Z',
                grad(0,-14,0,13,'#90a5ca','#d6edf6','#fefefa'),'#696680',1.5)
            ink(q,'M-5 4 Q-5 9 0 9',Qt.NoBrush,'#ffffff',2.4)
            q.restore()
    if p.hat>.001:
        q.save()
        q.setOpacity(p.hat)
        joint(q,350,85,-.67*p.tilt)
        layer(q,self.base,HAT,-651,2-59*(1-p.hat))
        q.restore()


def pastry(self,q,p,t):
    """Rigid grip below the pastry. Bite count is held until the wrapper leaves."""
    q.save()
    # The bag slips into the right sleeve as that hand lowers.
    q.setOpacity(1)
    q.translate(0, -22*(1-p.snack))
    q.setClipPath(path('M-60 -91 L45 -91 Q42 -21 55 1 L51 34 L-60 34 Z'),Qt.IntersectClip)
    q.translate(103*(1-p.snack),48*(1-p.snack))
    q.rotate(34*(1-p.snack))
    q.rotate(p.grip_angle)
    stage=p.bites
    if stage==0:
        layer(q,self.food,CAKE[0],-388,-467)
    else:
        layer(q,self.food,CAKE[stage],-1065,-496)
        if stage==2:
            ink(q,'M-36 -38 Q-35 -53 -27 -50 Q-23 -44 -16 -47 Q-9 -41 -4 -45 Q4 -44 8 -50 Q14 -48 19 -55 Q29 -62 34 -52 L30 -40 L-13 -28 Z',
                grad(-6,-55,-6,-30,'#e29b49','#ffd08a','#eca14b'),'#ac622c',1.2)
            ink(q,'M-31 -42 Q-27 -49 -22 -43 Q-14 -46 -10 -41 Q-4 -45 2 -44 Q9 -50 13 -47 Q25 -58 29 -52 L25 -45 L-19 -34 Z',
                grad(-6,-49,-6,-32,'#6d2e34','#8e4444','#4f212c'),'#722e30',1.4)
            for x,y in [(-23,-41),(-14,-40),(4,-42),(12,-45),(21,-48)]:
                q.setPen(pen('#702d34',1))
                q.setBrush(QColor('#ac5950'))
                q.drawEllipse(QPointF(x,y),3,2.5)
    # The original wrapper has two painted hands on it, even when one hand
    # leaves the wrapper. Draw the paper separately so either hand can let go.
    ink(q,PAPER,grad(-33,-39,31,25,'#efcfb2','#ffecd5','#f0d5b9','#d6b298'),'#8b5e4d',1.7)
    ink(q,'M-42 -36 L-4 -26 L40 -42 L-5 -22 Z','#75fff7db')
    ink(q,'M-25 24 L14 6 L35 17 L10 12 Z','#31ad7b65')
    ink(q,'M-25 24 L1 -6 L-9 12 Z','#54fff6e0')
    q.restore()
