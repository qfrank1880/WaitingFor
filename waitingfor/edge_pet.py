"""Edge messenger. Controller owns matches, the view never disposes a card."""
from pathlib import Path
from dataclasses import replace
from .colorway import NAMES, TAILS
from time import monotonic
import winsound

from PySide6.QtCore import QSettings, Qt, Signal, QPoint, QRectF
from PySide6.QtGui import QPainter, QActionGroup
from PySide6.QtWidgets import QApplication

from .edge_motion import (READ, STOP, Frame, idle, waiting, reach_for,
                          handover, draw_messenger)
from .exposure import DURATION, delivery, next_change
from .pet import Pet, Skin, DEFAULT
from .plum_gestures import PlumGestures
from .mail_art import MENU
from .tempo import scene_time
from .stationery import SAMPLE, Letter, draw_letter, page_layer, rows


class EdgePet(Pet):
    receive_requested = Signal()
    scene_changed = Signal()

    def __init__(self, external, folder):
        settings=QSettings(str(Path(folder)/"messenger.ini"),QSettings.IniFormat)
        key=settings.value("body_palette_24", "original", type=str)
        super().__init__(external, key if key in NAMES else "original")
        self.timer.stop()
        self.frames.stop()
        self.timer.timeout.disconnect()
        self.timer.timeout.connect(self._demo_alert)
        self.frames.timeout.disconnect()
        self.frames.setSingleShot(True)
        self.frames.timeout.connect(self._tick)
        self.settings=settings
        self.scroll=self.settings.value("paper","envelope")=="scroll"
        self.sound=self.settings.value("sound",True,type=bool)
        self._playing=False
        self.letter=None
        self._reading_from=0.
        self.page=0
        self.seed=idle(0).pose
        self._read_key="Ctrl+Alt+R"
        action=self.controls.addAction("收信",self.receive_requested.emit)
        self.controls.removeAction(action)
        self.controls.insertAction(self.source_action,action)
        self.receive_action=action
        self.full_action.setText("完整试演")
        self.try_action.setText("直接送信")
        self.cancel_demo=self.controls.addAction("结束试演",self._cancel)
        self.controls.removeAction(self.cancel_demo)
        self.controls.insertAction(self.full_action,self.cancel_demo)
        paper=self.controls.addMenu("信纸装扮")
        self.paper_group=QActionGroup(self)
        for name,value in [("梅印信封",False),("金边卷轴",True)]:
            a=paper.addAction(name)
            self.paper_group.addAction(a)
            a.setCheckable(True)
            a.setChecked(value==self.scroll)
            a.triggered.connect(lambda _,v=value:self.set_scroll(v))
        tail_menu=self.controls.addMenu("尾巴颜色")
        self.tail_group=QActionGroup(self)
        for key,(name,_) in TAILS.items():
            a=tail_menu.addAction(name)
            self.tail_group.addAction(a)
            a.setData(key)
            a.setCheckable(True)
            a.triggered.connect(lambda _,k=key:self.set_tail(k))
        saved=settings.value("tail_24","tea",type=str)
        self.set_tail(saved if saved in TAILS else "tea", persist=False)
        palette_menu=self.controls.addMenu("身体配色")
        self.palette_group=QActionGroup(self)
        for key,name in NAMES.items():
            a=palette_menu.addAction(name)
            self.palette_group.addAction(a)
            a.setData(key)
            a.setCheckable(True)
            a.setChecked(key==self.skin.rig.palette)
            a.triggered.connect(lambda _,k=key:self.set_palette(k))
        self.trim_action=self.controls.addAction("梅花金线")
        self.trim_action.setCheckable(True)
        self.trim_action.setChecked(settings.value("embroidery_26",True,type=bool))
        self.skin.rig.set_embroidery(self.trim_action.isChecked())
        self.trim_action.toggled.connect(self.set_trim)
        self.sound_action=self.controls.addAction("送信提示音")
        self.sound_action.setCheckable(True)
        self.sound_action.setChecked(self.sound)
        self.sound_action.toggled.connect(self.set_sound)
        last=next(a for a in self.controls.actions() if a.text()=="退出等回音")
        self.controls.removeAction(last)
        self.controls.addSeparator()
        self.controls.addAction(last)
        for a in self.controls.actions():
            if a.text()=="回到主屏右下角":
                a.setText("回到主屏右边缘")
        self.organize_controls()
        self.home()
        self._switch("eat")

    def organize_controls(self):
        menu=self.controls
        menu.setStyleSheet(MENU)
        old={a.text():a for a in menu.actions()}
        old["打开等待看板"].setText("打开信箱")
        old["回到主屏右边缘"].setText("回到主屏")
        self.source_action.setText("查看来源")
        self.done_action.setText("已回")
        self.sound_action.setText("提示音")
        self.outfits=menu.addMenu("装扮")
        self.extras=menu.addMenu("更多")
        for sub,actions in (
            (self.outfits,[self.trim_action,old["信纸装扮"],old["尾巴颜色"],old["身体配色"],
                           old["打开换装文件夹"],old["重新加载素材"]]),
            (self.extras,[self.visible_action,old["回到主屏右边缘"],self.try_action,self.full_action])):
            sub.setStyleSheet(MENU)
            for a in actions:
                menu.removeAction(a)
                sub.addAction(a)
                if a.menu():
                    a.menu().setStyleSheet(MENU)
        menu.removeAction(self.sound_action)
        menu.insertAction(self.focus_action,self.sound_action)
        menu.removeAction(old["退出等回音"])
        menu.addSeparator()
        menu.addAction(old["退出等回音"])

    def set_key(self,key):
        self._read_key=key
        self._actions()

    def _actions(self):
        super()._actions()
        if not hasattr(self,"cancel_demo"):
            return
        self.cancel_demo.setVisible(self.preview)
        self.receive_action.setEnabled(bool(self.count or self.preview))
        self.receive_action.setVisible(bool(self.count or self.preview))
        for a in (self.source_action,self.keep_action,self.done_action):
            a.setVisible(bool(self.count))
        verb="收起信纸" if self.letter else "收信"
        self.receive_action.setText(f"{verb}    {self._read_key}")
        self.setToolTip("")
        self.setAccessibleName("收信" if self.state=="hold" else "等回音")

    def home(self):
        self._screen=QApplication.primaryScreen()
        self._fraction=.30
        self.ensure_visible()

    def ensure_visible(self,*_):
        if not hasattr(self,"_screen"):
            return
        if self._screen not in QApplication.screens():
            self._screen=QApplication.primaryScreen()
        if self._screen is None:
            return
        area=self._screen.availableGeometry()
        self.h=min(self.skin.height, max(80,round(area.height()*.58)))
        self.reach=reach_for(area.width(),self.h)
        if self.state=="eat":
            width=round(self.h*.78)
        elif self.state=="hold":
            width=round(self.h*1.24)
        else:
            width=max(round((self.reach+1.02)*self.h),round(383+1.24*self.h))
        width=min(width,area.width())
        height=min(area.height(),max(336,round(self.h*1.76)))
        cy=area.top()+round(self._fraction*area.height())
        y=max(area.top(),min(cy-height//2,area.bottom()+1-height))
        self.setFixedSize(width,height)
        self.move(area.right()+1-width,y)

    def reload_skin(self):
        try:
            new=Skin.load(self.external if (self.external/"skin.json").exists() else DEFAULT,
                          self.skin.rig.palette)
            if not isinstance(new.rig,PlumGestures):
                raise ValueError("需使用原图集")
        except (OSError,ValueError,KeyError,TypeError,IndexError,OverflowError,RecursionError):
            self.warning.emit("已保留原素材。右侧试稿需使用 plum-gestures 图集。")
            return False
        self.skin=new
        self.skin.rig.set_embroidery(self.trim_action.isChecked())
        self.set_tail(self.tail_key,persist=False)
        self.preview=False
        self._switch("hold" if self.count else "eat")
        return True

    def _stop_sound(self):
        if self._playing:
            self._playing=False
            try:
                winsound.PlaySound(None,0)
            except RuntimeError:
                pass

    def _cue(self):
        if not self.sound or self.focus_mode or not self.visible_action.isChecked():
            return
        sound=self.external/"arrival.wav"
        if not sound.is_file():
            sound=DEFAULT/"arrival.wav"
        try:
            winsound.PlaySound(str(sound),winsound.SND_FILENAME|winsound.SND_ASYNC|winsound.SND_NODEFAULT)
            self._playing=True
        except (RuntimeError,OSError):
            self.warning.emit("提示音播放失败，送信动画仍可用。")

    def set_sound(self,enabled):
        self.sound=enabled
        self.settings.setValue("sound",enabled)
        if not enabled:
            self._stop_sound()

    def set_trim(self,enabled):
        self.skin.rig.set_embroidery(enabled)
        self.settings.setValue("embroidery_26",enabled)
        self.update()

    def set_tail(self,key,persist=True):
        if key not in TAILS:
            return
        self.tail_key=key
        rig=self.skin.rig
        rig.fur=rig.fur._replace(plume=TAILS[key][1])
        for a in self.tail_group.actions():
            a.setChecked(a.data()==key)
        if persist:
            self.settings.setValue("tail_24",key)
            self.update()

    def set_palette(self,key):
        # Preserve the current letter, delivery clock and queue when switching.
        old=self.skin.rig
        if key==old.palette or key not in NAMES:
            return
        try:
            rig=PlumGestures(old.folder,key)
        except (OSError,ValueError):
            self.warning.emit("换色失败，已保留原配色。请检查换装文件夹。")
        else:
            self.skin=replace(self.skin,rig=rig)
            rig.set_embroidery(self.trim_action.isChecked())
            self.set_tail(self.tail_key,persist=False)
            self.settings.setValue("body_palette_24",key)
            self.update()
        for a in self.palette_group.actions():
            a.setChecked(a.data()==self.skin.rig.palette)

    def set_scroll(self,enabled):
        self.scroll=enabled
        self.settings.setValue("paper","scroll" if enabled else "envelope")
        if self.state=="read":
            self._reading_from=0.
            self._started=monotonic()
            self._refresh_timer()
        self.update()

    def _refresh_timer(self):
        self.frames.stop()
        if (self.visible_action.isChecked() or self.state=="read") and not self.focus_mode:
            self._fps=min(self.skin.fps,40 if self.state in ("eat","hold") else 120)
            self._deadline=monotonic()
            self._request_frame()

    def _request_frame(self):
        # Keep fractional milliseconds, skip missed deadlines after a blocked UI.
        now=monotonic()
        if self.state=="dash":
            due=self._started+next_change(now-self._started)
            self.frames.start(max(1,round((due-now)*1000)))
            return
        self._deadline+=max(1,round((now-self._deadline)*self._fps))/self._fps
        self.frames.start(max(1,round((self._deadline-now)*1000)))

    def _switch(self,state):
        self.timer.stop()
        self._page_layer=None
        if state!="read" and not self.visible_action.isChecked():
            self.hide()
        if state!="dash":
            self._stop_sound()
        if state!="read":
            self.letter=None
            self.page=0
        self.state=state
        self._started=monotonic()
        self.ensure_visible()
        self._actions()
        self._refresh_timer()
        self.scene_changed.emit()
        self.update()

    def set_enabled(self,enabled):
        self.preview=False
        self.setVisible(enabled)
        self._switch("hold" if self.count else "eat")

    def disconnected(self):
        if self.count:
            self._switch("hold")

    def set_focus_mode(self,active):
        self.focus_mode=active
        self.preview=False
        self._switch("hold" if self.count else "eat")

    def _start_run(self):
        self.seed=self._frame(monotonic()).pose if self.state=="eat" else idle(2).pose
        self._switch("dash")
        self._cue()

    def demo(self):
        if not self.count and not self.focus_mode:
            self.visible_action.setChecked(True)
            self.preview=True
            self._start_run()

    def showcase(self):
        if not self.count and not self.focus_mode:
            self.visible_action.setChecked(True)
            self.preview=True
            self._switch("eat")
            self.timer.start(4900)

    def _demo_alert(self):
        if self.preview and not self.count:
            self._start_run()

    def _cancel(self):
        if self.preview:
            self.preview=False
            self._switch("eat")

    def reconcile(self,key):
        # A new match must never replace visible text without another explicit request.
        if self.preview:
            return
        if self.letter and self.letter.key!=key:
            self._switch("hold" if key is not None else "eat")

    def sync(self,count,*,alert=False):
        prev=self.count
        self.count=count
        if count and not prev:
            self.preview=False
            if alert and self.visible_action.isChecked() and not self.focus_mode:
                self._start_run()
            else:
                self._switch("hold")
        elif prev and not count:
            self._switch("eat")
        else:
            self._actions()
            self.update()

    def acknowledge_inline(self):
        if self.state in ("dash","read") and not self.preview:
            self._switch("hold")

    def take_demo(self):
        if self.preview:
            if self.state=="eat":
                self._demo_alert()
            self._take(SAMPLE)

    def receive(self,key,title,body,stamp):
        if self.count:
            self._take(Letter(key,title,body,stamp))

    def _take(self,letter):
        if self.state=="read":
            self._close_paper()
        elif self.state in ("dash","hold"):
            hidden=not self.visible_action.isChecked()
            self.letter=letter
            # First paint already contains the fully open page. Only the
            # last settling movement remains. Outfit previews can replay it.
            self._reading_from=1.38
            self._switch("read")
            if hidden:
                self.show()

    def _close_paper(self):
        if self.preview:
            self._cancel()
        else:
            self._switch("hold" if self.count else "eat")

    def _tick(self):
        wall=monotonic()-self._started
        if self.state=="dash" and wall>=DURATION:
            self._switch("hold")
        elif self.state=="read" and self._reading_from+scene_time(wall)>=READ:
            self.frames.stop()
        elif not self.frames.isActive() and not self.focus_mode and (
                self.visible_action.isChecked() or self.state=="read"):
            self._request_frame()
        self.update()

    def _frame(self,now):
        return self._sample(now)[0]

    def _sample(self,now):
        elapsed=scene_time(now-self._started)
        clock=0 if self.focus_mode else scene_time(now-self._origin)
        if self.state=="dash":
            return delivery(now-self._started,self.seed,self.reach,scene_time(self._started-self._origin))
        if self.state=="read":
            return handover(elapsed+self._reading_from,clock,368/self.h,self.focus_mode),clock
        if self.state=="hold":
            return Frame(waiting(clock),STOP),clock
        return idle(2.8 if self.focus_mode else elapsed),clock

    def paintEvent(self,event):
        now=monotonic()
        with QPainter(self) as q:
            q.setRenderHints(QPainter.SmoothPixmapTransform|QPainter.Antialiasing)
            frame,clock=self._sample(now)
            draw_messenger(q,self.skin.rig,frame,self.width(),self.height()/2,
                           self.h,clock,self.scroll,
                           self.count if self.state=="hold" else 0)
            if self.letter:
                beat=READ if self.focus_mode else self._reading_from+scene_time(now-self._started)
                layer=None
                if .45<=beat<READ:
                    key=(self.page,self.scroll,self.devicePixelRatioF())
                    if self._page_layer is None or self._page_layer[0]!=key:
                        self._page_layer=(key,page_layer(self.letter,*key))
                    layer=self._page_layer[1]
                else:
                    self._page_layer=None
                draw_letter(q,self.width(),self.height()/2,beat,self.scroll,self.letter,self.page,layer)

    def mouseMoveEvent(self,e):
        if self._press is not None and e.buttons() & Qt.LeftButton:
            pos=e.globalPosition().toPoint()
            if self._moving or (pos-self._press).manhattanLength()>=QApplication.startDragDistance():
                self._moving=True
                self._screen=QApplication.screenAt(pos) or self._screen
                a=self._screen.availableGeometry()
                self._fraction=max(0,min(1,(pos.y()-a.top())/a.height()))
                self.ensure_visible()

    def _page(self,delta):
        if self.letter:
            self.page=max(0,min((len(rows(self.letter.text))-1)//4,self.page+delta))
            self.update()

    def wheelEvent(self,e):
        if self.letter:
            self._page(1 if e.angleDelta().y()<0 else -1)

    def mouseReleaseEvent(self,e):
        if e.button()!=Qt.LeftButton or self._press is None:
            return
        self._press=None
        if self._moving:
            self._moving=False
            return
        if self.letter:
            pt=e.position()-QPoint(self.width()-366,self.height()//2-109)
            if QRectF(292,10,54,47).contains(pt):
                self._close_paper()
            elif QRectF(224,167,112,43).contains(pt):
                demo=self.preview
                self._close_paper()
                if not demo:
                    self.source_requested.emit()
            elif QRectF(10,166,134,46).contains(pt):
                self._page(1 if pt.x()>71 else -1)
        elif self.state in ("hold","dash"):
            self.receive_requested.emit()
        else:
            self.opened.emit()

    def shutdown(self):
        self._page_layer=None
        self.letter=None
        self._stop_sound()
        self.settings.sync()
        super().shutdown()
