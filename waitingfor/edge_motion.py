"""Right-edge choreography. A scene is sampled by elapsed time, never frame count."""
from dataclasses import dataclass, replace
from math import pi, sin, cos
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QPainterPath

from .motion import Pose, ease, pulse, ink, pen, grad, layer, HAT, joint
from .plum_gestures import sample, hold
from .fox import brush, ears
from .shuttle import (PROFILE_START, DEPART, LEG, RAMP, PLANT, RETURN, ARRIVE,
                      FRONT, MARKS, Run, running, side_run, draw_registered)

STOPPING=.72
DASH=FRONT+.675
REACH = 1.86
RELEASE = .047
CYCLE = 8.2
READ = 1.48
IDLE = .014
STOP = .455


def reach_for(width,height):
    return max(.58,min(REACH,.24*width/height,width/height-.5))


@dataclass(frozen=True)
class Frame:
    pose: Pose
    distance: float           # inward from the right edge, in pet heights
    hop: float = 0
    trail: float = 0
    skid: float = 0
    shock: float = 0
    thrown: float = -1
    seed: Pose | None = None
    peek: float = 0
    runner: Run | None = None
    bridge: int = -1


def snack(t):
    # Finish the last corner, lower the empty wrapper, then fetch a new one.
    # A fresh cake is only substituted below the sleeve.
    s = t % CYCLE
    if s < 6.70:
        u = .145 + .725*s/6.70
        p = sample("E0",u*8,8,s*7.70/CYCLE)
        return replace(p,lean=-22-7*p.happy_lids,tilt=p.tilt-2,look=p.look-2,
                       snack=1,resting=0,left=35,right=35)
    last = snack(t-s+6.69999)
    new = snack(t-s+CYCLE+.00001)
    bite = hold(s,6.73,7.13,7.26,7.68)
    off = hold(s,7.32,7.69,7.82,8.17)
    chew = hold(s,7.15,7.31,7.89,8.18)
    p = last.toward(new,ease(s,6.7,8.2))
    y = p.ry-77*bite+64*off
    return replace(p,ly=y-4*bite,ry=y,grip_angle=7*bite,eyes=p.eyes*(1-bite),
                   nod=p.nod+9*bite+chew*2*sin(s*14),happy_lids=bite,
                   snack=1-off,bites=2 if s<7.76 else 0,
                   mouth=.55*pulse(s,6.73,7.04,7.17),cheek=p.cheek+.6*chew)


def idle(t):
    return Frame(snack(t),IDLE,peek=1)


def waiting(t):
    return sample("F4",t,100,t)


def _travel(t,start):
    # A single two-step cycle. Ease the first and last contact only.
    u=min(1.,max(0.,(t-start)/LEG))
    ramp=RAMP/LEG
    if u<ramp:
        return .5*u*u/(ramp*(1-ramp))
    if u>1-ramp:
        return 1-.5*(1-u)**2/(ramp*(1-ramp))
    return (u-.5*ramp)/(1-ramp)


def _caught(t,seed):
    # Keep the same startled cel from release through push-off.
    if t<RELEASE:
        return seed
    return Pose(caught=1,bites=seed.bites,look=-12*ease(t,.145,.245),
                coat=ease(t,0,.102),hat=ease(t,.028,.102))


def sprint(t,seed,reach=REACH,clock=None):
    clock=t if clock is None else clock
    if t>=DASH:
        return Frame(waiting(clock),STOP)
    if t<=0:
        return Frame(seed,IDLE,peek=1)
    reach=min(REACH,reach)
    # Fumble the hat, then launch in a single stroke.
    shock=hold(t,.034,.083,.166,.237)
    out=.85*ease(t,0,.19)+.15*ease(t,.13,.345)
    peek=1-ease(t,0,.207)
    left=ease(t,DEPART,PLANT)
    right=_travel(t,RETURN)
    drag=pulse(t,PLANT-.115,PLANT+.046,RETURN+.145)
    brake=pulse(t,ARRIVE-.105,ARRIVE,ARRIVE+.18)
    run=hold(t,RETURN-.035,RETURN+.085,ARRIVE-.09,FRONT)
    stop_at=min(STOPPING,STOP+.35*(reach-STOP))
    dist=(IDLE+(.5-IDLE)*out+(reach-.5)*left-(reach-stop_at)*right
          -(stop_at-STOP)*ease(t,1.579,1.774))
    steps=right
    stride_length=reach-(.5 if t<PLANT+.046 else stop_at)
    stride=sin(2*pi*steps)*run
    kick=cos(2*pi*steps)*run
    if t<=PROFILE_START:
        p=_caught(t,seed)
    else:
        p=Pose(swing=-7*run,stride=stride,kick=kick,brake=drag+brake,coat=1,hat=1)
    if t>=FRONT:
        u=(t-FRONT)/(DASH-FRONT)
        peak=pulse(u,.11,.44,.96)
        p=Pose(tilt=2,eyes=1,mouth=.31,left=18,right=18,ly=548,ry=548,coat=1,hat=1)
        y=488-36*peak
        offer=Pose(tilt=4-3*peak,eyes=1-peak,happy_lids=peak,
                   mouth=.84*peak,left=76,right=76,ly=y,ry=y,hat=1,coat=1,
                   letter=ease(u,.05,.29),lift=peak,toe=peak,relax=.2,
                   bob=-12*peak+.6*3.8*sin(2*pi*clock/3.85),swing=4*peak)
        p=p.toward(offer,ease(u,0,.285))
        p=p.toward(waiting(clock),ease(u,.79,1))
    hop=(-.047*pulse(t,.02,.124,.228)+.013*pulse(t,.19,.246,.31)
         +.032*(1-ease(t,RELEASE,.096))*(t>=RELEASE)
         +.013*pulse(t,FRONT-.055,FRONT+.043,FRONT+.155))
    bridge=int(t>=.164) if .102<=t<=PROFILE_START else -1
    thrown=(t-RELEASE)/.32 if seed.snack>.05 else -1
    wind=hold(t,DEPART,.393,.487,PLANT+.042)
    return Frame(p,dist,hop,trail=wind,skid=drag-brake,shock=shock,thrown=thrown,
                 seed=seed,peek=peek,runner=running(t,steps,run,drag,brake,stride_length),
                 bridge=bridge)


def handover(t,clock,extra,still=False):
    if still:
        return Frame(replace(waiting(0),letter=0),STOP+extra)
    glide=ease(t,0,.54)
    lift=pulse(t,0,.35,.62)
    swing=pulse(t,.25,.48,.79)
    p=waiting(clock)
    y=p.ly-54*lift+11*swing
    p=replace(p,ly=y,ry=y,tilt=p.tilt+6*lift,nod=9*swing,
              left=76+26*swing,right=76+26*swing,letter=1-ease(t,.30,.325),
              look=7*glide,turn=glide,cheek=0,mouth=.42*lift,
              stride=.52*sin(4*pi*glide),kick=.53*sin(5*pi*glide),
              swing=p.swing-6*lift,eyes=p.eyes*(1-swing),happy_lids=swing)
    return Frame(p,STOP+extra*glide,-.035*lift)


def _draw_gust(q,frame,h):
    # In screen space, the wake lags the accelerating figure, then unravels
    # while the outside foot plants. Only the launch generates wind.
    a=frame.trail
    u=(frame.runner.time-DEPART)/(PLANT-DEPART)
    q.save()
    q.scale(h/850,h/850)
    q.setOpacity(.90*a)
    q.translate(138+315*ease(u,.60,1.14),373)
    q.scale(.28+.77*ease(u,0,.65),1)
    for x,y,length,bend,width in (
        (94,-188,716,-52,11),(186,-142,535,-38,5),(45,-65,1033,-58,19),
        (119,38,752,-34,6),(-34,169,947,-74,16),(102,214,552,-26,7)):
        q.save()
        q.translate(x,y+13*sin(u*7+y))
        s=length*(.89+.10*sin(5*u+y))
        p=QPainterPath(QPointF(0,0))
        p.quadTo(.27*s,bend-width,s,bend)
        p.quadTo(.27*s,bend+width,0,0)
        ink(q,p,grad(0,0,s,0,'#79ffffff','#fffdf4','#00f9f3dc'))
        q.restore()
    # A pair of curved slipstream marks, broken around the tips of the veil.
    q.translate(202+60*u,2)
    ink(q,'M128 -136 C416 -204 847 -101 654 -36 C802 -106 410 -178 128 -136 Z',
        '#ecfff8e2')
    ink(q,'M22 183 Q417 200 629 61 Q470 199 22 183 Z','#e4fffdf5')
    q.restore()


def draw_messenger(q,rig,frame,w,center,h,clock,scroll=False,count=0):
    x=w-frame.distance*h
    y=center-h/2+frame.hop*h
    p=frame.pose
    q.save()
    q.translate(x,y)
    if frame.trail:
        _draw_gust(q,frame,h)
    q.save()
    q.scale(h/850,h/850)
    brush(q,frame,clock,rig.fur)
    q.restore()
    q.save()
    if p.caught and frame.bridge<0:
        # The original startled pose remains visible as the kasa drops in.
        q.scale(h/850,h/850)
        q.translate(0,565)
        q.rotate(-37*frame.peek+1)
        q.translate(0,-565)
        ears(q,0,170,clock,alert=frame.shock,fur=rig.fur,hat=ease(p.hat,.06,.73))
        # Solid, shadowed underside behind the crown. The front rim is
        # drawn over the bangs with the very same hinge and descent.
        def falling_hat():
            q.setOpacity(ease(p.hat,.36,.67))
            q.translate(-1000,14-101*(1-p.hat))
            joint(q,1000,90,-14*(1-p.hat),1.045)
        q.save()
        falling_hat()
        ink(q,'M753 169 Q790 7 1000 14 Q1210 16 1247 173 Q1000 239 753 169 Z',
            grad(1000,44,1000,200,'#734236','#63383a','#b87a51'),'#653c39',2)
        q.restore()
        cel=rig.reactions[1]
        q.drawPixmap(QRectF(-422,11,844,844),cel,QRectF(cel.rect()))
        q.save()
        falling_hat()
        ink(q,'M753 169 Q790 7 1000 14 Q1210 16 1247 173 Q1000 71 753 169',
            grad(1000,30,1000,167,'#f3d9ac','#835244'))
        layer(q,rig.base,HAT)
        q.restore()
    elif frame.bridge>=0:
        q.scale(h/850,h/850)
        q.translate(0,565)
        q.rotate(-37*frame.peek+1+.24*p.look)
        ears(q,0,-437,clock,alert=frame.shock,fur=rig.fur,hat=1.)
        m=MARKS['hurry'][frame.bridge]
        draw_registered(q,rig.hurry[frame.bridge],m,0,-326,0)
    elif frame.runner:
        q.scale(h/850,h/850)
        side_run(q,rig,p,frame.runner,clock)
    else:
        q.translate(0,h*.665)
        q.rotate(-38*frame.peek)
        q.translate(0,-h*.665)
        q.save()
        q.translate(0,4)
        q.scale(h/850,h/850)
        q.translate(-360,73)
        rig.head_joint(q,p)
        ears(q,360,172,clock,alert=p.lift,fur=rig.fur,hat=p.hat)
        q.restore()
        rig.paint(q,0,h,replace(p,scroll=int(scroll)),clock)
    q.restore()
    q.scale(h/850,h/850)
    if frame.shock:
        q.save()
        q.translate(-280-96*frame.peek,132)
        q.rotate(-17)
        size=.57+.22*frame.shock
        q.scale(size,size)
        q.setOpacity(frame.shock)
        # Small hand-inked impact rays; no exclamation text on the desktop.
        for a in (-49,-12,22):
            q.save()
            q.rotate(a)
            length=117 if a==-12 else 84
            burst=f'M-4 8 L-19 {-length+18} L10 {-length} L6 7 Z'
            ink(q,burst,'#fff8de','#fff8de',14)
            ink(q,burst,'#ffce51','#472237',5)
            q.restore()
        q.restore()
    if frame.skid:
        for j in range(3):
            q.save()
            a=abs(frame.skid)
            q.setOpacity(.86*a)
            sign=-1 if frame.skid>0 else 1
            q.translate(sign*(128+42*j+60*a),812-10*j-30*(1-a))
            q.scale(a*(1-.17*j),a*(1-.17*j))
            ink(q,'M-46 0 Q-48 -26 -28 -24 C-25 -61 18 -55 22 -29 Q59 -33 44 1 Z',
                '#fff9eb','#c4a497',2.4)
            q.restore()
    if 0<=frame.thrown<1:
        a=frame.thrown
        # Release is measured in screen coordinates, not relative to the runner.
        origin=frame.seed
        q.save()
        q.translate(850*frame.distance-91-1320*a,
                    552-515*a+1030*a*a-850*frame.hop)
        q.rotate(-15-405*a)
        scale=1-ease(a,.78,1)
        q.scale(scale,scale)
        rig.pastry(q,origin,clock)
        q.restore()
    if count>1:
        q.setPen(pen('#fff1c5',6))
        q.setBrush(QColor('#a93830'))
        q.drawEllipse(QPointF(203,166),54,54)
        font=q.font()
        font.setPixelSize(48)
        font.setBold(True)
        q.setFont(font)
        q.drawText(149,112,108,108,Qt.AlignCenter,str(min(count,99)))
    q.restore()
