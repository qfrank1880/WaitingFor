"""Articulated fox ears and brush in the messenger's 850-unit stage."""
from math import sin
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainterPath
from .colorway import ORIGINAL
from .motion import ease, pulse, ink, grad


def ears(q, x, y, clock, *, yaw=0., pitch=0., alert=0., wind=0., rear=0., fur=ORIGINAL, hat=0.):
    """Root on the skull. A profile has a foreshortened far ear."""
    q.save()
    q.translate(x,y)
    q.rotate(pitch)
    profile=abs(yaw)
    near=-1 if yaw>0 else 1
    for side in (-near,near):
        far=profile if side!=near else 0.
        flick=pulse((clock+side*.095)%3.7,1.08,1.16,1.34)
        q.save()
        # Long swept tips, a recessed inner shell and overlapping locks of down.
        # Both roots stay behind the head. The brim presses the tips outward
        # against the hair, damping the alert flick before the hat settles.
        fold=ease(hat,0.,.88)
        q.translate(side*(151-91*profile)-yaw*9,21+far*13+fold*34)
        q.scale(side*(1-.21*profile-.23*far),1-.14*far)
        free=2+2.1*sin(clock*3.5+side)-12*alert+9*flick-19*yaw*side*wind
        q.rotate(free*(1-fold)+(79+1.3*sin(clock*3+side))*fold)
        q.scale(1-.49*fold,1-.47*fold)
        outline=('M-104 -9 C-94 -112 -4 -187 89 -234 '
                 'Q114 -249 125 -263 Q119 -240 116 -204 '
                 'C112 -141 139 -87 107 -39 Q120 -44 129 -59 '
                 'Q125 -23 97 -4 Q108 -3 117 -9 Q97 18 70 25 L-73 37 Z')
        ink(q,outline,grad(107,-244,16,20,fur.tip,fur.mid,fur.fur,fur.root),fur.line,3.8)
        ink(q,'M-91 -59 C-53 -147 23 -185 93 -230 Q44 -186 30 -162 L50 -175 Q7 -138 -16 -84 Z',
            grad(8,-206,5,-44,fur.shine,fur.shade))
        ink(q,'M104 -215 C108 -161 136 -95 95 -45 Q110 -83 102 -115 L98 -96 Q101 -161 95 -158 Z',
            grad(96,-206,115,-76,fur.mid,fur.rim,fur.shade))
        ink(q,'M-33 -126 Q-17 -145 -3 -151 L-9 -141 L11 -155 L1 -141 L-22 -125 L-18 -134 Z',fur.gleam)
        # Turn the pinna away gradually while the head passes the back view.
        q.save()
        q.setOpacity(q.opacity()*(1-ease(rear,.12,.74))*(1-.45*far))
        ink(q,'M-63 -35 C-33 -112 6 -145 89 -204 C70 -153 113 -82 63 -29 Q-2 10 -63 -35 Z',
            grad(73,-191,39,-7,fur.hollow,fur.rose,fur.blush),fur.edge,3)
        ink(q,'M-39 -47 Q-11 -134 81 -193 Q58 -165 55 -134 L61 -150 Q58 -105 33 -82 Z',
            grad(59,-166,40,-69,fur.hollow,fur.rose))
        ink(q,'M-63 -12 Q-59 -61 -24 -96 Q-30 -85 -27 -73 C-15 -101 31 -127 50 -155 Q56 -135 45 -108 Q62 -118 68 -133 C71 -102 68 -85 58 -70 Q71 -76 78 -92 Q82 -38 46 -16 Q70 -21 74 -31 Q66 -4 28 14 Z',
            grad(33,-142,19,10,fur.down,fur.soft,fur.low),fur.seam,2)
        ink(q,'M-38 -62 C-20 -71 0 -113 42 -132 Q17 -110 12 -91 L28 -104 Q8 -68 16 -43 Q4 -58 -4 -68 Z',fur.snow)
        ink(q,'M23 -42 Q37 -86 61 -101 Q44 -82 45 -68 Q56 -74 63 -79 Q54 -57 23 -42 Z',fur.down)
        ink(q,'M-52 -58 C-21 -74 12 -130 70 -145 Q36 -125 21 -94 L34 -101 Q7 -73 -52 -58 Z',
            grad(61,-145,-22,-60,fur.down,fur.soft,fur.low),fur.seam,1.7)
        ink(q,'M-28 -38 Q17 -92 88 -102 Q55 -94 35 -68 L45 -71 Q13 -42 -28 -38 Z',
            grad(71,-104,13,-39,fur.down,fur.soft,fur.low),fur.seam,1.8)
        ink(q,'M-6 -28 Q47 -66 83 -63 Q42 -47 43 -38 Q18 -19 -6 -28 Z',
            grad(22,-65,9,-28,fur.down,fur.soft,fur.low),fur.seam,1.5)
        q.restore()
        ink(q,'M78 -225 Q112 -249 121 -257 Q109 -230 103 -210 L102 -221 L84 -193 L87 -206 L62 -178 Z',fur.tip)
        ink(q,'M99 -185 Q124 -104 95 -59 Q109 -103 99 -147 L97 -139 Z',fur.rim)
        ink(q,'M-34 -135 Q18 -199 96 -235 Q41 -205 -34 -135 Z',fur.shine)
        q.restore()
    q.restore()


def _tail_glints(q,shape,wash):
    """Warm reflected light on the raised locks, in the moving tail's coordinates."""
    # The silhouette clip is already active. Let both ends of each stroke
    # fade out, keeping the dark root and the very tip intact.
    ink(q,shape((280,6),(355,-154,396,-167,475,-202),
        (538,-232,538,-281,532,-340),(578,-260,520,-149,453,-94),
        (481,-133,477,-131,477,-143),(410,-77,350,-27,280,6)),
        wash((542,-301),(316,-38),('#00ffc392','#46eca47d','#25e2a186','#00d68a71')))
    ink(q,shape((344,-103),(399,-177,470,-176,514,-238),
        (505,-218,498,-208,481,-194),(493,-199),
        (454,-166,414,-167,344,-103)),
        wash((510,-233),(348,-104),('#12ffbf95','#80ffc18f','#06ffae8d')))
    ink(q,shape((493,-102),(555,-165,580,-173,591,-248),
        (595,-205,572,-149,543,-125),(559,-149),
        (546,-138,522,-115,493,-102)),
        wash((588,-248),(512,-106),('#00ffa784','#49f4ae94','#00ee9980')))
    ink(q,shape((426,67),(523,37,537,-24,591,-51),
        (568,-35,553,-18,545,0),(558,-9),(530,17,505,51,426,67)),
        wash((583,-52),(434,66),('#00e59687','#38e8a69b','#00de9889')))
    ink(q,shape((406,121),(526,87,539,0,602,-32),
        (578,-12,553,30,534,52),(546,33),(502,86,463,107,406,121)),
        wash((595,-30),(449,102),('#10d29279','#3cda9785','#00ba7e84')))
    ink(q,shape((507,-164),(544,-196,565,-218,536,-319),
        (557,-271,568,-231,548,-200),(555,-217),(533,-181,524,-178,507,-164)),
        wash((541,-315),(522,-169),('#00efb290','#44f7b496','#04d6a08e')))


def _soft_coat(q, outer, pt, shape, fur):
    """Root to tip shading, then locks that move on the same spine as the tail."""
    shaft,under,body,bloom,end=fur.plume
    # Let the darkest locks fall under the hair. Keep the tip continuous
    # with the midtone, including at the compressed part of the turn.
    ink(q,outer,grad(*pt(180,118),*pt(552,-280),shaft,under,body,bloom,end))
    q.save()
    q.setClipPath(outer,Qt.IntersectClip)
    def wash(start,finish,tones):
        return grad(*pt(*start),*pt(*finish),*tones)
    def glaze(alpha,color):
        return f'#{alpha:02x}'+color[1:]
    edge=fur.line
    light=fur.soft
    shadow=wash((435,-141),(393,158),[glaze(0,edge),glaze(41,edge),glaze(153,edge)])
    ink(q,outer,shadow)
    # Three deep partings and a softly lit upper ridge.
    ink(q,shape((84,65),(227,139,353,71,423,-51),
        (400,6,386,31,355,53),(469,14,520,-60,562,-160),
        (545,-60,483,9,431,48),(497,37,562,-14,602,-70),
        (576,22,484,88,376,108),(290,132,171,129,84,65)),
        wash((490,-160),(348,113),[glaze(25,edge),glaze(105,edge),glaze(5,edge)]))
    ink(q,shape((152,126),(261,173,421,134,516,49),
        (482,89,453,101,429,114),(492,113,550,74,592,34),
        (534,150,332,208,152,126)),glaze(67,edge))
    ink(q,shape((238,37),(315,-31,348,-176,474,-201),
        (522,-223,549,-271,530,-346),(575,-280,529,-205,479,-177),
        (504,-183,522,-201,535,-216),(490,-139,389,-132,343,-48),
        (370,-107,392,-118,423,-140),(362,-119,322,3,238,37)),
        wash((540,-303),(323,-35),[glaze(111,light),glaze(51,light),glaze(0,light)]))
    # Vary the width and brightness of individual locks. No random
    # per-frame noise, even while switching profile direction.
    for x,y,x1,y1,x2,y2,tx,ty,w in (
        (210,77,371,32,297,-64,470,-166,25),
        (298,69,394,11,382,-85,505,-150,19),
        (360,62,471,-9,445,-82,580,-193,38),
        (403,51,531,3,545,-85,593,-157,14),
        (372,116,489,93,536,33,590,-24,24),
        (289,133,409,141,471,78,522,55,15),
        (215,139,280,168,357,158,391,148,12),
        (476,-138,522,-162,576,-217,541,-312,18)):
        lock=shape((x,y),(x1,y1,x2,y2,tx,ty),(x2+w,y2+w*.81,x1+w*.6,y1+w*.3,x,y))
        ink(q,lock,wash((x,y),(tx,ty),[glaze(0,light),glaze(46,light),glaze(4,light)]))
        line=shape((x,y),(x1,y1,x2,y2,tx,ty))
        ink(q,line,Qt.NoBrush,glaze(75,edge),1.4)
    ink(q,shape((338,-65),(362,-113),(360,-99),(387,-127),(380,-111),
        (402,-123),(366,-82),(369,-95),(355,-76),(356,-86)),glaze(74,light))
    ink(q,shape((391,-112),(414,-146),(417,-136),(448,-155),
        (425,-130),(426,-138)),glaze(49,light))
    _tail_glints(q,shape,wash)
    q.restore()
    ink(q,outer,Qt.NoBrush,edge,2.65)
    ink(q,shape((392,166),(450,186,528,117,534,102),
        (508,144,451,171,392,166)),under,edge,1.1)


def brush(q,frame,clock,fur=ORIGINAL):
    """Sweep the tail behind the waist, lagging the pivot, then curl at rest."""
    p=frame.pose
    r=frame.runner
    t=r.time if r else 0.
    # Extend at the push-off. Turn the root first, then the plume.
    run=ease(t,.276,.411)-ease(t,1.429,1.828)
    bend=pulse(t,1.175,1.408,1.674)
    turn=pulse(t,.569,.69,.828)
    root=1-2*(ease(t,.274,.355)-ease(t,.59,.721))
    tip=1-2*(ease(t,.302,.393)-ease(t,.65,.782))
    wave=sin(1.94*clock-.4)
    flutter=sin(3.88*clock-1.16)
    beat=sin(2*r.step-.85) if r else 0.
    x=-20+28*pulse(t,.295,.453,.592)-56*pulse(t,.736,.84,1.18)
    y=584+12*frame.peek+p.bob-41*run-32*bend-8*beat
    q.save()
    q.translate(x,y)
    q.rotate(-4*wave*(1-run)*(1-.7*frame.peek)+2*beat*run+9*p.lift+6*frame.shock-7*frame.peek)
    # Local control points follow a curved spine. Taper and tuft edges stay
    # attached when a late paint skips the middle of the about-face.
    lift=26*sin(1.94*clock-1.25)+14*flutter
    recoil=43*pulse(t,1.335,1.535,1.715)-17*pulse(t,1.536,1.706,1.837)
    def pt(a,b):
        u=a/600
        weight=ease(u,.16,.91)
        side=root+(tip-root)*weight
        dx=a*(.955+.035*frame.peek+.154*run+.032*wave*(1-run))
        dy=b + (194*run-128*bend+30*beat*run-51*frame.shock+171*frame.peek)*u*u
        return -side*dx,dy-turn*weight*85+(lift*(1-.65*frame.peek)-recoil)*ease(u,.42,1.)
    def shape(start,*curves):
        f=QPainterPath()
        f.moveTo(*pt(*start))
        for c in curves:
            if len(c)==2:
                f.lineTo(*pt(*c))
            else:
                f.cubicTo(*pt(*c[:2]),*pt(*c[2:4]),*pt(*c[4:]))
        return f
    # A continuous brush with three lobes, each turning into finer guard
    # hairs. The outer wisps move with the same delayed spine as the coat.
    outer=shape((6,8),(137,68,247,27,315,-83),
        (349,-137,397,-166,464,-195),(530,-223,543,-282,532,-337),
        (566,-310,581,-260,574,-214),(590,-230,591,-244,591,-250),
        (625,-206,598,-134,579,-103),(600,-114,608,-127,610,-131),
        (621,-79,567,-47,571,-12),(577,-23,593,-29,602,-32),
        (598,48,520,101,471,114),(499,115,507,111,526,104),
        (484,153,402,168,361,167),(377,178,388,180,406,182),
        (296,213,123,166,6,59),(6,8))
    if fur.plume:
        _soft_coat(q,outer,pt,shape,fur)
        q.restore()
        return
    a,b=pt(426,-174)
    c,d=pt(373,172)
    ink(q,outer,grad(a,b,c,d,fur.flare,fur.fire,fur.red,fur.wine),fur.contour,3.6)
    q.save()
    q.setClipPath(outer,Qt.IntersectClip)
    ink(q,shape((0,70),(221,136,373,103,455,-17),
        (431,34,413,54,379,75),(453,55,548,4,572,-87),
        (559,-13,492,76,400,93),(483,83,530,47,579,4),
        (534,131,346,186,228,161),(167,167),(0,102)),
        grad(a,b,c,d,fur.red,fur.dark,fur.wine))
    ink(q,shape((198,26),(306,-26,299,-143,469,-192),
        (431,-166,393,-138,381,-102),(404,-122),
        (331,-51,339,24,198,26)),
        grad(a,b,c,d,fur.sun,fur.light,fur.scarlet))
    ink(q,shape((283,71),(357,40,379,-46,448,-84),
        (413,-42,413,-3,341,50),(353,31),
        (329,51,312,63,283,71)),grad(a,b,c,d,fur.light,fur.fire,fur.red))
    ink(q,shape((140,111),(279,134,360,90,398,45),
        (365,105,234,148,140,111)),fur.wisp)
    ink(q,shape((292,149),(392,144,449,101,516,66),
        (493,92,470,110,434,121),(476,115),
        (436,132,384,155,292,149)),grad(a,b,c,d,fur.light,fur.wisp,fur.dark))
    ink(q,shape((320,-79),(334,-108),(335,-94),(367,-125),(362,-110),
        (385,-123),(351,-82),(352,-96),(322,-65)),fur.spark)
    # The pale tip follows the longer locks into the chestnut fur.
    a,b=pt(531,-283)
    c,d=pt(503,107)
    ink(q,shape((338,-180),(420,-168,398,-106,444,-63),
        (432,-88,434,-100,437,-117),(455,-55,516,-66,511,9),
        (522,-4,525,-14,524,-39),(543,-15,542,49,498,79),
        (562,68,578,32,632,26),(668,-399),(389,-387),(338,-180)),
        grad(a,b,c,d,fur.cream,fur.silk,fur.haze,fur.dusk),fur.cut,2)
    ink(q,shape((542,-304),(546,-236,479,-209,434,-183),
        (458,-187),(442,-165,435,-146,451,-121),
        (456,-157,506,-169,538,-225),(525,-190),
        (559,-230,553,-277,542,-304)),fur.ivory)
    ink(q,shape((567,-244),(577,-169,490,-158,475,-103),
        (496,-125),(477,-67,576,-105,588,-220),
        (565,-169),(579,-204,578,-228,567,-244)),fur.peach)
    ink(q,shape((549,-116),(533,-77,535,-67,511,-42),
        (539,-59,564,-82,569,-110),(556,-93),
        (559,-115,558,-123,564,-147)),fur.silk)
    ink(q,shape((547,12),(573,-19,532,-46,597,-116),
        (566,-72,583,-35,547,12)),grad(a,b,c,d,fur.cream,fur.silk,fur.haze))
    q.restore()
    ink(q,outer,Qt.NoBrush,fur.outline,3.5)
    ink(q,shape((392,166),(450,186,528,117,534,102),
        (508,144,451,171,392,166)),fur.red,fur.outline,1.1)
    q.restore()
