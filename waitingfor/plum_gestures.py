"""Timing, expression tracks and registered profile cels for the messenger."""
from math import sin, pi
from pathlib import Path
from PySide6.QtGui import QImageReader, QPixmap, QPainter
from PySide6.QtCore import Qt, QRectF
from .motion import HEAD_RATIO, Plum, Pose, ease, pulse, pose, path, joint
from .shuttle import BRIM
from .profile_rig import ProfileRig
from .embroidery import stitched
from .colorway import costume, FURS
from .plum_expression import painted_head, pastry


def hold(u,a,b,c,d):
    return ease(u,a,b)-ease(u,c,d)


def sample(state,elapsed,duration,clock,previous=None,still=False):
    if still:
        return pose(state,elapsed,duration,clock,None,True)
    u=min(1,elapsed/duration)
    breath=sin(2*pi*clock/3.85)
    bob=3.8*breath
    swing=1.7*sin(2*pi*clock/3.85-.76)
    blend=.48
    if state=="awake":
        def glance(x):
            return -hold(x,.258,.344,.438,.507)+hold(x,.515,.584,.678,.774)
        blink=max(hold(u,.131,.153,.211,.236),hold(u,.71,.727,.743,.768))
        turn=glance(u)
        p=Pose(lean=11*glance(u-.021),bob=bob,tilt=5+3.3*turn,nod=3*blink,
               eyes=(1-blink)*(.93+.05*abs(turn)),look=9*glance(u+.038),turn=turn,
               ly=554+bob*.7,ry=554+bob*.7,swing=swing+7*(glance(u-.027)-turn),
               relax=.67-.27*abs(turn),resting=1)
    elif state=="F0":
        asleep=.75*pulse(u,.01,.06,.125)+hold(u,.128,.198,.433,.458)
        dip=hold(u,.185,.362,.423,.474)
        up=pulse(u,.429,.468,.548)
        settle=pulse(u,.491,.541,.603)
        hands=hold(u,.43,.476,.638,.739)
        peek=hold(u,.52,.563,.596,.632)-hold(u,.622,.655,.672,.702)
        grin=hold(u,.683,.728,.813,.902)
        y=555+bob-75*hands-12*up
        p=Pose(lean=-11*dip+5*peek,bob=bob+9*dip-15*up+3*settle,tilt=5-8*dip+1.7*settle+1.5*peek,
               nod=27*dip-7*up,eyes=(1-asleep+.117*up)*(1-grin),look=8*peek,turn=peek,
               mouth=.41*up+.5*grin,left=18+18*hands,right=18+18*hands,ly=y,ry=y,
               swing=swing+4*dip-3.2*settle,happy_lids=grin,relax=.58*(1-grin),brow=up,
               doze=asleep,resting=1-hands)
    elif state=="E0":
        up=ease(u,.068,.211)
        first=hold(u,.223,.296,.336,.437)
        second=hold(u,.621,.693,.727,.827)
        bite=first+second
        happy=hold(u,.261,.307,.418,.493)+hold(u,.675,.705,.787,.853)
        savour=hold(u,.416,.487,.534,.586)
        chew=hold(u,.311,.355,.545,.61)+hold(u,.706,.752,.891,.978)
        glance=hold(u,.007,.045,.088,.16)-hold(u,.556,.588,.604,.643)
        glint=pulse(u,.116,.198,.264)
        # The contact precedes the missing piece. The second bite reaches a little
        # deeper. Keep the bag upright between bites and move the jaw independently.
        jaw=chew*sin(2*pi*(15*u+.12*sin(21*u)))
        y=555-78*up-55*first-68*second+bob*.85+4*chew+11*ease(u,.775,.932)
        x=18+17*up
        p=Pose(bob=bob+3*bite-4*glint,tilt=5+2*glance-1.5*chew,nod=8*bite+4*savour+2.6*jaw,
               look=7*glance,look_down=5*up*(1-bite),gleam=glint,
               eyes=(1-min(1,happy+savour))*(1+.10*glint-.08*chew),happy_lids=happy,
               mouth=.73*pulse(u,.194,.272,.31)+.57*pulse(u,.61,.68,.707),
               cheek=.78*chew+.22*jaw,left=x,right=x,ly=y-3*first-4*second,ry=y,
               snack=ease(u,.079,.149),swing=swing+2*bite,relax=.22,resting=1-up,
               bites=int(u>=.31)+int(u>=.707),grip_angle=4*first+7*second-2*chew)
        blend=.28
    elif state in ("E1","F1"):
        cover=state=="E1"
        p=Pose(bob=-5,tilt=1.8,nod=-3,eyes=1.09,brow=.85,mouth=.22,
               left=15 if cover else 34,ly=381 if cover else 516,
               right=85 if cover else 34,ry=519 if cover else 516,
               cover=float(cover),cheek=.64 if cover else 0,swing=-4)
        blend=duration*.96
    elif state=="F2":
        p=Pose(bob=7,tilt=4,nod=6,eyes=.02,left=98,right=98,ly=499,ry=499,
               coat=ease(u,0,.78),hat=ease(u,.1,.97),swing=4)
        blend=duration*.83
    elif state=="F3":
        ready=pulse(u,.164,.271,.342)
        rise=pulse(u,.295,.395,.628)
        settle=pulse(u,.539,.655,.79)
        smile=hold(u,.21,.287,.62,.711)
        lift=hold(u,.26,.414,.56,.753)
        blink=hold(u,.616,.70,.739,.816)
        y=502-18*ease(u,.022,.158)+13*ready-21*lift+4*settle+bob*.58
        p=Pose(lean=7*rise,bob=bob*.68+10*ready-22*rise+6*settle,tilt=5-3.8*smile,
               nod=6*ready-5*rise+6*settle,eyes=(1-min(1,smile+blink))*(1+.09*rise),happy_lids=smile,
               brow=.4*rise,mouth=.52*pulse(u,.023,.144,.26)+.93*hold(u,.277,.36,.56,.662),lift=lift,
               left=76,right=76,ly=y,ry=y,hat=1,coat=1,
               letter=ease(u,.005,.116),toe=lift,swing=swing+5*rise-3*settle)
        blend=min(.29,duration*.17)
    else:
        p=Pose(bob=bob*.6,tilt=4,eyes=1-hold(elapsed%4.1,1.17,1.27,1.31,1.45),
               left=76,right=76,ly=488+bob*.5,ry=488+bob*.5,
               coat=1,hat=1,letter=1,swing=swing*.6,relax=.2)
    return previous.toward(p,ease(elapsed,0,blend)) if previous else p





class PlumGestures(Plum):
    @staticmethod
    def head_joint(q,p):
        # Match the 514-unit front brim to the registered sprint drawings.
        q.translate(p.lean,p.bob+p.nod)
        joint(q,373,397,p.tilt,BRIM/514 if p.hat>=1 else HEAD_RATIO)

    def _sheet(self,folder,name,cols,rows):
        file=folder/name
        if not file.is_file():
            file=Path(__file__).resolve().parents[1]/'assets'/'messenger'/name
        reader=QImageReader(str(file))
        w,h=reader.size().toTuple()
        if min(w,h)<240 or w*h>8_000_000 or abs(w*rows-h*cols)>8:
            raise ValueError(f'{name} 需要 {cols} × {rows} 方格')
        sheet=QPixmap.fromImage(costume(reader.read(), self.palette))
        if sheet.isNull() or not sheet.hasAlphaChannel():
            raise ValueError(f'{name} 需要透明背景')
        return tuple(sheet.copy(round(i*w/cols),round(j*h/rows),
                                round((i+1)*w/cols)-round(i*w/cols),
                                round((j+1)*h/rows)-round(j*h/rows))
                     for j in range(rows) for i in range(cols))

    def __init__(self,folder,palette="original"):
        self.folder=folder
        self.palette=palette
        self.fur=FURS[palette]
        super().__init__(folder,palette)
        self.courier=self._sheet(folder,'courier.png',4,4)
        self.hurry=self._sheet(folder,'hurry.png',4,4)
        self.reactions=self._sheet(folder,'reactions.png',2,2)
        self._plain={k:getattr(self,k) for k in ('courier','hurry','reactions')}
        self.set_embroidery(True)
        self.locks=tuple(self.lock_layer(mask) for mask in (
            'M55 190 L260 190 L281 312 L283 375 L255 435 L268 486 L232 538 L225 580 L40 582 Z',
            'M410 188 L584 185 L588 580 L459 556 L434 510 L414 466 L433 418 L409 368 Z',
            'M281 9 L407 9 L403 53 L349 44 L319 74 L300 51 Z'))

    def set_embroidery(self,enabled):
        if self.embroidered==enabled and hasattr(self,'profile'):
            return
        for key,sheet in self._plain.items():
            setattr(self,key,stitched(sheet,key) if enabled else sheet)
        self.profile=ProfileRig(self)
        self.embroidered=enabled

    def lock_layer(self,mask):
        cel=self.reactions[0]
        result=QPixmap(cel.size())
        result.fill(Qt.transparent)
        with QPainter(result) as q:
            q.setRenderHint(QPainter.Antialiasing)
            q.scale(cel.width()/627,cel.height()/627)
            q.setClipPath(path(mask))
            q.drawPixmap(0,0,cel)
        return result

    def long_hair(self,q,p,t):
        # Each lock is attached at the temple, with a small delayed sway.
        q.save()
        q.translate(373+p.lean,-71+p.bob+.46*p.nod)
        q.scale(1.37,1.37)
        q.translate(-337,0)
        for i,x in enumerate((228,438)):
            q.save()
            joint(q,x,266,.52*p.swing+.85*sin(t*2-.4*i))
            q.drawPixmap(QRectF(0,0,627,627),self.locks[i],QRectF(self.locks[i].rect()))
            q.restore()
        q.restore()

    solid_hands=True
    sample=staticmethod(sample)
    head=painted_head
    pastry=pastry
