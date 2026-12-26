"""Registered courier cels, side sprint and recovery. Clock is seconds from hit."""
from dataclasses import dataclass
from math import sin, cos, radians, pi
from PySide6.QtCore import QRectF
from .motion import ease, pulse
from .fox import ears

PROFILE_START=.275
DEPART=.329
LEG=.560
RAMP=.074
PLANT=DEPART+.260
RETURN=PLANT+.110
ARRIVE=RETURN+LEG
FRONT=1.845
CUT_IN=PLANT-.062
CUT_OUT=RETURN+.102
BRAKE_IN=ARRIVE-.067
# Rigid projected brim span, excluding the streaming veil. The tilt of
# the original brim is accounted for in the reference measurement.
BRIM=538.


@dataclass(frozen=True)
class Registration:
    cx: float         # horizontal centre of the rigid hat
    top: float        # top of hat (not hair or flying cloth)
    brim: float       # end-to-end brim length, measured along its slope
    toe: float        # supporting shoe
    floor: float

    @property
    def scale(self):
        return BRIM/self.brim


R=Registration
MARKS={
    'courier':(
        R(146,25,198,94,280), R(144,24,197,138,292),
        R(144,25,197,99,279), R(142,24,197,133,291),
        R(172,19,201,235,279), R(171,21,200,181,287),
        R(171,19,201,242,285), R(172,21,200,194,287),
        R(148,23,188,74,283), R(153,16,185,142,292),
        R(156,20,184,116,288), R(190,25,189,76,281),
        R(124,25,185,230,287), R(169,23,185,140,289),
        R(199,42,197,125,288), R(178,22,196,183,289)),
    'hurry':(
        R(158,17,189,158,307), R(157,16,192,158,307),
        R(152,19,203,95,307), R(137,31,199,222,301),
        R(136,26,191,82,297), R(138,27,191,152,301),
        R(178,28,193,235,297), R(182,29,194,139,302),
        R(130,23,193,40,290), R(142,21,184,48,294),
        R(141,20,190,63,295), R(215,39,186,27,288),
        R(176,25,195,136,303), R(170,22,195,201,302),
        R(154,14,202,162,304), R(154,14,202,158,304))
}


@dataclass(frozen=True)
class Run:
    yaw: float
    hip_yaw: float
    lean: float
    cut: float
    step: float
    speed: float
    brake: float
    lag: float
    stride_length: float
    time: float


def facing(t):
    return (-90*ease(t,PROFILE_START,DEPART)+180*ease(t,CUT_IN,CUT_OUT-.04)
            -90*ease(t,1.590,1.794))


def running(t,steps,run,cut,brake,stride_length):
    if t<=PROFILE_START or t>=FRONT:
        return None
    lean=(-22*ease(t,.285,.396)+22*ease(t,.46,.545)
          +44*ease(t,.548,.714)-28*ease(t,.764,.87)
          -34*ease(t,1.094,1.237)+64*ease(t,1.265,1.475)
          -51*ease(t,1.509,1.705)+5*ease(t,1.705,FRONT))
    return Run(facing(t),facing(t-.036),lean,cut,steps*2*pi,run,brake,
               sin(radians(facing(t-.07))),stride_length,t)


TURN=((.564,'hurry',8),(.598,'courier',8),(.631,'hurry',9),
      (.663,'courier',9),(.695,'courier',10),(.728,'hurry',10),
      (.763,'courier',11),(CUT_OUT,'hurry',11))
# Bound the first and last steps explicitly. Clipping a periodic gait
# at the pivot and brake used to leave a nearly invisible final footfall.
STRIDES=((.846,'hurry',6),(.903,'courier',6),(.945,'hurry',7),
         (1.002,'courier',7),(1.045,'hurry',7),(1.101,'courier',4),
         (1.144,'hurry',6),(BRAKE_IN,'courier',5))
RECOVER=((1.29,'courier',12),(1.361,'courier',13),(1.415,'hurry',12),
         (1.527,'courier',14),(1.579,'hurry',12),(1.647,'hurry',13),
         (1.717,'courier',15),(1.794,'hurry',14),(FRONT,'hurry',15))


def _pose_at(r):
    t=r.time
    if t<DEPART:
        return 'hurry',2
    if t<CUT_IN:
        # One extended silhouette through the entire launch, no gait cycle.
        return 'courier',2
    seq=TURN if t<CUT_OUT else STRIDES if t<BRAKE_IN else RECOVER
    return next((key,i) for end,key,i in seq if t<end)


def registration(r):
    sheet,i=_pose_at(r)
    m=MARKS[sheet][i]
    t=r.time
    x=(-92*ease(t,PROFILE_START,.401)+236*ease(t,.431,.775)
       -63*ease(t,.775,.904)-143*ease(t,1.092,1.250)
       +244*ease(t,1.25,1.475)-182*ease(t,1.5,1.736))
    if t<DEPART:
        return sheet,i,m,x,255+48*ease(t,PROFILE_START,DEPART),r.lean*.61
    if t<CUT_IN:
        # One shallow flight arc. The head, hair and step all travel together.
        a=ease(t,DEPART,CUT_IN)
        return sheet,i,m,x,303-42*sin(pi*a)-21*a,r.lean
    if t<CUT_OUT:
        angle=(r.lean-44*ease(t,.606,.712))*.37
        x+=57*pulse(t,.688,.773,.838)
        if sheet=='hurry' and i==9:
            angle=1
        if i==11:
            angle=-1.2
        _,dy=shoe_offset(m,angle)
        y=821-dy-(10 if sheet=='hurry' and i==9 else 0)
    elif t<BRAKE_IN:
        x+=57*pulse(t,.688,.773,.838)
        # No drawing-dependent offsets here. Only the lower body changes cels.
        y=304-18*sin(r.step)**2+9*(1-ease(t,CUT_OUT,.90))
        angle=r.lean*.61
        settle=ease(t,1.09,BRAKE_IN)
        y+=(290-y)*settle
        angle+=(-5-angle)*settle
    else:
        angle=(-9*pulse(t,1.152,1.233,1.305)-5*pulse(t,1.599,1.685,1.787))
        if 1.29<=t<1.579:
            if sheet=='courier' and i==14:
                angle=-1+12*pulse(t,1.415,1.476,1.527)
            else:
                angle=-7+20*ease(t,1.29,1.415)-13*ease(t,1.527,1.579)
            dx,dy=shoe_offset(m,angle)
            x,y=-28-dx,821-dy
        elif t>=1.579:
            y=265+30*pulse(t,1.604,1.673,1.732)
        else:
            y=821-shoe_offset(m,angle)[1]
    return sheet,i,m,x,y,angle


def shoe_offset(m,angle):
    a=radians(angle)
    dx=(m.toe-m.cx)*m.scale
    dy=(m.floor-m.top)*m.scale-210
    return dx*cos(a)-dy*sin(a), dx*sin(a)+dy*cos(a)


def draw_registered(q,cel,m,x,y,angle):
    # A single uniform scale per drawing. No animated zoom or facial warping.
    q.save()
    q.translate(x,y)
    q.rotate(angle)
    s=m.scale
    q.drawPixmap(QRectF(-m.cx*s,-m.top*s-210,313.5*s,313.5*s),
                 cel,QRectF(cel.rect()))
    q.restore()


def side_run(q,rig,p,r,clock=0.):
    key,i,m,x,y,angle=registration(r)
    q.save()
    q.translate(x,y)
    q.rotate(angle)
    t=r.time
    rear=pulse(t,.561,.661,.766)
    yaw=sin(radians(r.yaw))
    ears(q,0,-118,clock,yaw=yaw,wind=ease(t,.294,.38)-ease(t,1.23,1.53),
         alert=pulse(t,1.175,1.29,1.537),rear=rear,fur=rig.fur,hat=1.)
    q.restore()
    if CUT_OUT<=r.time<BRAKE_IN:
        base=MARKS['courier'][5]
        q.save()
        q.translate(x,y)
        q.rotate(angle)
        q.translate(-base.cx*base.scale,-base.top*base.scale-210)
        q.scale(base.scale,base.scale)
        rig.profile.paint(q,(key,i),r.step)
        q.restore()
        return
    draw_registered(q,getattr(rig,key)[i],m,x,y,angle)
