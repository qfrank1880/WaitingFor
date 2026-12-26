"""Isolated 06 delivery, including the native WM_HOTKEY dispatcher. No live chat."""
import sys
from pathlib import Path
import json
import tempfile
import time
from types import SimpleNamespace as NS
from datetime import datetime, timezone
from unittest.mock import patch
import unittest
import ctypes
from ctypes import wintypes
if len(sys.argv)==3 and (Path(sys.argv[1])/"main.py").is_file():
    # tests/run_checks.py passes the source tree and a per-suite log path.
    sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
    sys.stdout=sys.stderr=Path(sys.argv[2]).open("w",encoding="utf-8",buffering=1)
    sys.argv=sys.argv[:1]
else:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication,QPushButton
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
import main
from isolated_reply_backend import isolate_origins
from waitingfor.edge_motion import (idle,sprint,DASH,CYCLE,STOP,RELEASE,REACH,
                                    reach_for,DEPART,LEG,RETURN)
from waitingfor.edge_pet import EdgePet
from waitingfor.exposure import DURATION, delivery, next_change
from waitingfor.tempo import real_time,scene_time,delivery_seconds,delivery_time
from waitingfor.shuttle import (PROFILE_START, PLANT, RAMP, FRONT, registration,
                                shoe_offset, MARKS, BRIM)
from waitingfor.stationery import rows
from waitingfor.reply_watch import NotificationGate

app=QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)
isolate_origins(main)

class EdgeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        self.sound=patch('waitingfor.edge_pet.winsound.PlaySound')
        self.play=self.sound.start()
        self.addCleanup(self.sound.stop)
        p=self.pet=EdgePet(self.path/'pet-skin',self.path)
        main.save_key_config(self.path,tuple(f'Ctrl+Shift+F{i}' for i in range(16,21)))
        with patch.object(main,"chinese_available",return_value=True):
            self.ctl=main.Controller(app,main.Store(self.path/'test.db'),self.path,pet=p,offline=True)
            self.ctl.images.waitForDone()
        self.addCleanup(self.ctl.close)
        self.id=self.ctl.store.add("青禾","排练")
        self.ctl.refresh()
        self.now=time.time()+2
        app.processEvents()

    def hit(self,body='周五排练',who='青禾'):
        self.ctl.reply_received(0,self.now,(who,),body)
        app.processEvents()

    def native_read(self):
        hot=self.ctl.hotkey
        self.assertEqual(len(hot.live),5)
        mods,vk,action=hot.live[hot.ID+4]
        self.assertEqual(action,"receive")
        api=ctypes.windll.user32
        api.PostThreadMessageW.argtypes=[wintypes.DWORD,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM]
        self.assertTrue(api.PostThreadMessageW(ctypes.windll.kernel32.GetCurrentThreadId(),
            0x312,hot.ID+4,mods | (vk<<16)))
        QTest.qWait(40)

    def step(self,elapsed):
        p=self.pet
        p._started=time.monotonic()-(delivery_seconds(elapsed) if p.state=='dash' else real_time(elapsed))
        p._tick()
        app.processEvents()
        self.assertFalse(p.grab().isNull())

    def test_fox_palette_is_visual_only(self):
        p=self.pet
        p.count=3
        p._switch('hold')
        start=p._started
        self.assertEqual(p.skin.rig.palette,'original')
        original=p.skin.rig.base.sheet.toImage()
        for a in p.palette_group.actions()[1:]:
            a.trigger()
            self.assertEqual(p.skin.rig.palette,a.data())
            self.assertNotEqual(original,p.skin.rig.base.sheet.toImage())
            self.assertEqual((p.state,p.count,p._started),('hold',3,start))
            self.assertEqual(p.settings.value("body_palette_24"),a.data())
        p.set_palette("original")
        self.assertEqual(original,p.skin.rig.base.sheet.toImage())
        self.assertTrue(p.reload_skin())
        self.assertEqual(p.skin.rig.palette,"original")
        self.play.assert_not_called()

    def test_tail_does_not_recolour_body_or_ears(self):
        from waitingfor.colorway import ORIGINAL, TAILS
        p=self.pet
        rig=p.skin.rig
        self.assertEqual(p.tail_key,"tea")
        for a in p.tail_group.actions():
            a.trigger()
            self.assertIs(p.skin.rig,rig)
            self.assertEqual(rig.fur._replace(plume=None),ORIGINAL)
            self.assertEqual(rig.fur.plume,TAILS[a.data()][1])
        p.set_tail("umber")
        self.assertTrue(p.reload_skin())
        self.assertEqual(p.skin.rig.fur.plume,TAILS["umber"][1])
        self.assertEqual(p.settings.value("tail_24"),"umber")
        self.play.assert_not_called()

    def test_trim_is_reversible(self):
        p=self.pet
        rig=p.skin.rig
        self.assertTrue(rig.embroidered)
        before=rig.courier[5].toImage()
        clock=p._started
        p.trim_action.trigger()
        self.assertFalse(rig.embroidered)
        self.assertIs(rig.courier,rig._plain['courier'])
        self.assertNotEqual(before,rig.courier[5].toImage())
        p.trim_action.trigger()
        self.assertEqual(before,rig.courier[5].toImage())
        self.assertEqual(clock,p._started)
        p.trim_action.trigger()
        next(a for a in p.palette_group.actions() if not a.isChecked()).trigger()
        self.assertFalse(p.skin.rig.embroidered)
        self.assertTrue(p.reload_skin())
        self.assertFalse(p.skin.rig.embroidered)
        self.assertFalse(p.settings.value("embroidery_26",True,type=bool))
        self.play.assert_not_called()

    def test_global_tempo(self):
        import wave
        from waitingfor.pet import DEFAULT
        p=self.pet
        self.assertAlmostEqual(delivery_seconds(DASH),4.88)
        with wave.open(str(DEFAULT/'arrival.wav'),'rb') as wav:
            self.assertAlmostEqual(wav.getnframes()/wav.getframerate(),
                                   delivery_seconds(DASH),delta=1/wav.getframerate())
        self.assertEqual(p._frame(p._started+1.25).pose,idle(.75).pose)
        self.hit()
        self.assertEqual(p.state,'dash')
        self.assertEqual(self.play.call_count,1)
        self.assertEqual(p._fps,100)
        for seconds in (.5,1.0,1.75,2.5,3.0,3.5,4.0,4.75):
            now=p._started+seconds
            self.assertEqual(p._sample(now),delivery(seconds,p.seed,p.reach,
                                                    scene_time(p._started-p._origin)))
        with patch('waitingfor.edge_pet.monotonic',return_value=p._started+delivery_seconds(DASH)-.01):
            p._tick()
            self.assertEqual(p.state,'dash')
        with patch('waitingfor.edge_pet.monotonic',return_value=p._started+delivery_seconds(DASH)+.01):
            p._tick()
            self.assertEqual(p.state,'hold')

    def test_c2_exposures_and_stalls(self):
        self.hit()
        p=self.pet
        start=p._started
        self.assertTrue(p._frame(start).pose.caught)
        self.assertEqual(p._sample(start+.28),p._sample(start+.43))
        self.assertEqual(p._sample(start+4.31),p._sample(start+4.55))
        self.assertEqual(p._frame(start+4.4).pose.letter,1)
        self.assertGreater(p._frame(start+4.4).pose.lift,.9)
        self.assertAlmostEqual(p._frame(start+DURATION).distance,STOP)
        # Skip from the start to the brake without playing the missed cels.
        with patch('waitingfor.edge_pet.monotonic',return_value=start+3.27):
            p.frames.stop()
            p._tick()
            self.assertTrue(p.frames.isActive())
            self.assertAlmostEqual(p.frames.interval(),(next_change(3.27)-3.27)*1000,delta=1)
        self.assertEqual(self.play.call_count,1)
        self.native_read()
        self.assertEqual(p.state,'read')
        self.assertEqual(p.letter.text,'周五排练')

    def test_c2_short_path_and_salute(self):
        from waitingfor.commission import actor_time
        self.assertEqual(actor_time(-1),-1)
        self.assertEqual(actor_time(1.82),actor_time(1.91))
        self.assertGreater(actor_time(2.61),2.5)
        for reach in (.58,1.1,REACH):
            wall=0.
            centres=[]
            while wall<DURATION:
                frame,clock=delivery(wall,self.pet.seed,reach,0)
                offset=registration(frame.runner)[3]/850 if frame.runner else 0.
                centres.append(frame.distance-offset)
                self.assertFalse(frame.pose.snack and frame.pose.letter)
                self.assertGreater(next_change(wall),wall)
                wall=next_change(wall)
            self.assertEqual(len(centres),51)
            self.assertAlmostEqual(max(centres),min(reach,1.5584))
            self.assertAlmostEqual(centres[-1],STOP)

    def test_delivery_exposure(self):
        from waitingfor.shuttle import TURN,STRIDES,RECOVER,CUT_IN,_pose_at
        start=CUT_IN
        for end,sheet,idx in TURN+STRIDES+RECOVER:
            self.assertGreaterEqual(delivery_seconds(end)-delivery_seconds(start),.08)
            self.assertAlmostEqual(delivery_time(delivery_seconds(end)),end,places=8)
            frame=sprint((start+end)*.5,idle(1.46).pose)
            self.assertEqual(_pose_at(frame.runner),(sheet,idx))
            start=end

    def test_cycle_and_trajectory(self):
        for n in range(492):
            p=idle(n/60).pose
            fr=sprint(0,p)
            self.assertEqual(fr.pose,p)
            self.assertFalse(fr.pose.letter)
            self.assertEqual(sprint(.03,p).pose.snack,p.snack)
            self.assertEqual(sprint(RELEASE,p).pose.snack,0)
            self.assertEqual(sprint(.075,p).pose.caught,1)
            self.assertEqual(sprint(.16,p).pose.bites,p.bites)
        self.assertEqual(idle(CYCLE).pose,idle(0).pose)
        frames=[sprint(n/60,idle(2.55).pose) for n in range(round(60*DASH)+1)]
        self.assertAlmostEqual(max(x.distance for x in frames),REACH)
        self.assertLessEqual(REACH,1.9)
        self.assertEqual(frames[-1].distance,STOP)
        self.assertTrue(all(x.pose.letter==0 for x in frames if 0<=x.thrown<=1))
        self.assertGreater(max(x.pose.stride for x in frames),.85)
        self.assertLess(min(x.pose.stride for x in frames),-.85)
        self.assertEqual(frames[-1].pose.letter,1)

    def test_diagonal_peek_and_profile_turn(self):
        start=idle(1.42)
        self.assertEqual(start.peek,1)
        self.assertEqual(sprint(0,start.pose).peek,1)
        frames=[sprint(t,start.pose) for t in (.45,.625,.656,.99)]
        for f in frames:
            self.assertAlmostEqual(f.peek,0)
        self.assertEqual(frames[0].runner.yaw,-90)
        self.assertEqual(frames[-1].runner.yaw,90)
        self.assertAlmostEqual(frames[1].distance,frames[2].distance,delta=.002)
        self.assertGreater(frames[2].runner.lean,30)
        self.assertGreater(frames[2].runner.cut,.9)
        self.assertLess(frames[1].runner.hip_yaw,frames[1].runner.yaw)
        self.assertIsNone(sprint(DASH-.4,start.pose).runner)

    def test_cadence_is_independent_of_monitor_width(self):
        pose=idle(.8).pose
        for i in range(18,round(FRONT*60)):
            a=sprint(i/60,pose,reach=1.36).runner
            b=sprint(i/60,pose,reach=4.25).runner
            self.assertAlmostEqual(a.step,b.step)
            self.assertAlmostEqual(b.stride_length-a.stride_length,.50,delta=.06)
        for t in (RETURN,):
            from math import tau
            ramp=RAMP
            margin=ramp+.01
            self.assertAlmostEqual(sprint(t+LEG-margin,pose).runner.step-
                                   sprint(t+margin,pose).runner.step,
                                   (LEG-2*margin)/(LEG-RAMP)*tau)
            # The return ends on the front-facing pose, after the runner exits.
            from waitingfor.edge_motion import _travel
            self.assertAlmostEqual(_travel(t+LEG,t)-_travel(t,t),1.)
            self.assertAlmostEqual(_travel(t+ramp,t),.5*ramp/(LEG-ramp))
            self.assertAlmostEqual(_travel(t+LEG-ramp,t),1-.5*ramp/(LEG-ramp))
        self.assertAlmostEqual(reach_for(1920,168),REACH)
        self.assertLessEqual(reach_for(1024,168)*168,1024*.24)

    def test_single_tail_fits_delivery_and_reader(self):
        from PySide6.QtGui import QImage,QPainter
        from waitingfor.fox import brush
        from waitingfor.edge_motion import Frame,waiting,handover
        for h in (96,168,240):
            for i in range(32):
                t=i/5
                for reading in (False,True):
                    w=round(h*1.24)+(383 if reading else 0)
                    fr=handover(1.48,t,368/h) if reading else Frame(waiting(t),STOP)
                    im=QImage(w+64,2*h,QImage.Format_ARGB32_Premultiplied)
                    im.fill(Qt.transparent)
                    with QPainter(im) as q:
                        q.translate(w+32-fr.distance*h,h/2)
                        q.scale(h/850,h/850)
                        brush(q,fr,t,self.pet.skin.rig.fur)
                    for left,right in ((0,32),(32+w-366*reading,32)):
                        strip=im.copy(left,0,right,2*h)
                        self.assertFalse(any(bytes(strip.constBits())[3::4]),(h,i,reading,left))

    def test_launch_is_a_single_airborne_pose(self):
        from waitingfor.shuttle import CUT_IN,_pose_at
        seed=idle(.2).pose
        samples=[sprint(i/1000,seed) for i in range(330,round(CUT_IN*1000))]
        self.assertEqual({_pose_at(f.runner) for f in samples},{('courier',2)})
        self.assertTrue(all(f.runner.step==0 and f.trail>0 for f in samples))
        self.assertTrue(all(a.distance<b.distance for a,b in zip(samples,samples[1:])))
        self.assertEqual(sprint(.45,seed).trail,1)
        self.assertEqual(sprint(RETURN,seed).trail,0)
        self.assertLess(PLANT-DEPART,.3)

    def test_profile_head_and_hair_are_independent_of_stride_cel(self):
        from PySide6.QtGui import QImage,QPainter
        rig=self.pet.skin.rig.profile
        self.assertEqual(len(rig.bodies),6)
        for step in (.13,1.42,4.73):
            heads=set()
            feet=set()
            for key in rig.bodies:
                canvas=QImage(314,314,QImage.Format_ARGB32_Premultiplied)
                canvas.fill(Qt.transparent)
                with QPainter(canvas) as q:
                    rig.paint(q,key,step)
                # Compare the same phase with only the leg drawing changed.
                forehead=canvas.copy(0,0,314,169)
                tips=canvas.copy(0,169,79,59)
                heads.add((bytes(forehead.constBits()),bytes(tips.constBits())))
                crop=canvas.copy(0,247,314,67)
                feet.add(bytes(crop.constBits()))
            self.assertEqual(len(heads),1)
            self.assertEqual(len(feet),6)

    def test_caught_beat(self):
        pose=idle(1.46).pose
        stare=sprint(.12,pose).pose
        self.assertEqual(stare,sprint(.14,pose).pose)
        self.assertLess(sprint(.24,pose).pose.look,stare.look)
        self.assertEqual(sprint(.43,pose).pose.cover,0)
        for tick in range(47,round(PROFILE_START*1000)+1):
            fr=sprint(tick/1000,pose)
            self.assertEqual(fr.pose.caught,1)
            self.assertFalse(fr.pose.cover)
            self.assertIsNone(fr.runner)
        self.assertIsNotNone(sprint(PROFILE_START+.001,pose).runner)
        self.assertFalse(sprint(PROFILE_START+.001,pose).pose.caught)
        self.assertLess(sprint(.21,idle(7.76).pose).thrown,0)
        self.assertGreater(sprint(.21,pose).thrown,0)
        self.assertEqual(sprint(2.5,pose).pose.letter,1)
        for tick in range(192):
            t=tick/60
            frame=sprint(t,pose)
            if t>=RELEASE:
                self.assertFalse(frame.pose.snack)
            if frame.pose.letter:
                self.assertFalse(0<=frame.thrown<1)

    def test_dressed_before_launch_and_stays_dressed(self):
        seed=idle(1.46).pose
        self.assertGreater(sprint(.06,seed).pose.hat,0)
        self.assertGreater(sprint(.06,seed).pose.coat,0)
        self.assertLess(DEPART,.35)
        for tick in range(103,round(DASH*1000)+1):
            f=sprint(tick/1000,seed)
            self.assertEqual((f.pose.hat,f.pose.coat),(1,1))
            if tick/1000<FRONT:
                self.assertFalse(f.pose.letter)

    def test_fall_rocks_over_fixed_shoe(self):
        seed=idle(.2).pose
        xs=[]
        for tick in range(1290,1579):
            fr=sprint(tick/1000,seed)
            _,_,m,x,y,a=registration(fr.runner)
            dx,dy=shoe_offset(m,a)
            self.assertAlmostEqual(y+dy,821)
            self.assertAlmostEqual(x+dx-850*fr.distance,-28-850*.72)
            xs.append(x)
        self.assertGreater(max(xs)-xs[0],195)
        self.assertLess(xs[-1],max(xs)-90)

    def test_transition_drawings_and_rate(self):
        from waitingfor.shuttle import _pose_at
        from waitingfor.edge_motion import draw_messenger
        from PySide6.QtGui import QImage,QPainter
        p=self.pet
        self.assertEqual(p._fps,40)
        self.hit()
        self.assertEqual(p._fps,100)
        seed=idle(1.46).pose
        seen=set()
        canvas=QImage(560,336,QImage.Format_ARGB32_Premultiplied)
        for tick in range(round(delivery_seconds(DASH)*p._fps)+1):
            t=delivery_time(tick/p._fps)
            frame=sprint(t,seed)
            if frame.bridge>=0:
                seen.add(('hurry',frame.bridge))
            if frame.runner:
                sheet,idx=_pose_at(frame.runner)
                seen.add((sheet,idx))
                _,_,mark,_,_,_=registration(frame.runner)
                self.assertAlmostEqual(mark.brim*mark.scale,BRIM)
            canvas.fill(Qt.transparent)
            with QPainter(canvas) as q:
                draw_messenger(q,p.skin.rig,frame,560,168,168,t)
        unused={('courier',i) for i in (0,1,3)}|{('hurry',i) for i in (3,4,5)}
        self.assertEqual(seen,{(sheet,i) for sheet in MARKS for i in range(16)}-unused)
        self.step(DASH+.02)
        self.assertEqual(p._fps,40)
        self.native_read()
        self.assertEqual(p._fps,100)
        self.step(1.6)
        self.assertFalse(p.frames.isActive())

    def test_native_delivery_and_private_reader(self):
        p=self.pet
        self.assertEqual(p.state,'eat')
        self.native_read()
        self.assertIsNone(p.letter)
        self.hit(who="路人")
        self.assertFalse(self.play.called)
        self.hit()
        self.assertEqual(p.state,'dash')
        self.assertEqual(self.play.call_count,1)
        self.native_read()
        self.assertEqual(p.letter.text,"周五排练")
        self.assertEqual(p.state,"read")
        self.assertFalse(p._playing)
        self.assertGreaterEqual(p._reading_from,1.38)
        self.step(.01)
        self.assertIsNotNone(p._page_layer)
        self.step(1.6)
        self.assertIsNone(p._page_layer)
        self.assertFalse(p.frames.isActive())
        self.assertFalse(self.ctl.board.isVisible())
        self.native_read()
        self.assertEqual(p.state,"hold")
        self.assertEqual(p.count,1)
        self.ctl.keep_waiting()
        self.assertFalse(self.ctl.letters)
        self.assertEqual(p.state,'eat')
        self.assertEqual(len(self.ctl.store.active()),1)

    def test_click_while_running_opens_without_wait(self):
        self.hit()
        self.step(.70)
        QTest.mouseClick(self.pet, Qt.LeftButton)
        self.assertEqual(self.pet.state,'read')
        self.assertEqual(self.pet.letter.text,'周五排练')
        self.assertGreaterEqual(self.pet._reading_from,1.38)
        self.assertFalse(self.pet._playing)
        self.native_read()
        self.assertEqual(self.pet.state,'hold')
        self.assertEqual(len(self.ctl.store.active()),1)

    def test_mailbox_two_letters_private_and_independent(self):
        c=self.ctl
        other=c.store.add('林老师','答疑')
        c.refresh()
        c.summon()
        c._present({self.id:"青禾"},["青禾"],1,"第一封")
        c._present({other:"林老师"},["林老师"],2,"第二封")
        b=c.board
        b.tabs[1].click()
        row=b._rows[self.id]
        self.assertFalse(row.body.toPlainText())
        QTest.mouseClick(row,Qt.LeftButton)
        self.assertTrue(row.opened)
        self.assertEqual(row.body.toPlainText(),"第一封")
        row.keep.click()
        self.assertEqual(set(c.letters),{other})
        self.assertFalse(row.body.toPlainText())
        row=b._rows[other]
        row.read.click()
        self.assertEqual(row.body.toPlainText(),"第二封")
        self.assertFalse(self.pet._playing)
        b.hide()
        self.assertFalse(row.body.toPlainText())
        c.summon()
        row.read.click()
        row.done.click()
        self.assertEqual([x.id for x in c.store.archived()],[other])
        b.tabs[2].click()
        b.archive_layout.itemAt(0).widget().again.click()
        self.assertEqual(len(c.store.active()),2)
        self.assertFalse(c.letters)
        self.assertEqual(b._tab,0)

    def test_long_unbroken_excerpt(self):
        self.ctl.summon()
        message='<b>🐾</b>'+'abcdef'*56
        self.hit(body=message)
        row=self.ctl.board._rows[self.id]
        row.read.click()
        QTest.qWait(70)
        self.assertEqual(row.body.toPlainText(),message)
        self.assertEqual(row.body.horizontalScrollBar().maximum(),0)
        self.assertGreater(row.body.verticalScrollBar().maximum(),0)
        self.assertGreater(row.body.height(),100)

    def test_clean_note_and_contextual_mailbox_controls(self):
        from PySide6.QtWidgets import QPushButton
        c=self.ctl
        c.summon()
        b=c.board
        self.assertFalse(any('截图识字' in btn.text() for btn in b.findChildren(QPushButton)))
        self.assertFalse(b.input.placeholderText())
        self.assertFalse(b.write_btn.icon().isNull())
        self.assertEqual(b.write_btn.accessibleName(),"写信")
        self.assertEqual(b.write_btn.key,"write")
        b.input.setText("小林")
        self.assertEqual(b.write_btn.text(),"")
        self.assertEqual(b.write_btn.accessibleName(),"开始等待")
        self.assertEqual(b.write_btn.key,"plane")
        self.assertFalse(b.write_btn.icon().isNull())
        b.input.clear()
        self.assertFalse(b.focus.isVisible() or b.sound.isVisible())
        row=b._rows[self.id]
        self.assertTrue(row.read.icon().isNull())
        self.assertFalse(row.detail.isVisible())
        QTest.mouseClick(row,Qt.LeftButton)
        self.assertTrue(row.detail.isVisible())
        self.assertEqual(row.done.text(),"")
        self.assertEqual(row.done.key,"done")
        self.assertEqual(row.done.accessibleName(),"标为已回")
        row.read.click()
        b.key_button.click()
        self.assertTrue(b.focus.isVisible() and b.sound.isVisible())
        b.close_keys()
        b.write_btn.click()
        self.assertTrue(c.note.isVisible())
        for edit,label in ((c.note.who,'等谁'),(c.note.what,'备注')):
            edit.setFocus()
            self.assertEqual(edit.placeholderText(),'')
            self.assertEqual(edit.accessibleName(),label)
        self.assertEqual(c.note.shot.text(),'')
        self.assertEqual(c.note.shot.accessibleName(),'截图识字')
        c.note.hide()

    def test_screenshot_label_hidden_only_with_a_thumbnail(self):
        from PySide6.QtGui import QImage
        photo=QImage(64,48,QImage.Format_RGB32)
        photo.fill(Qt.white)
        c=self.ctl
        ident=c.store.add("小林","屏幕截图",thumbnail=main.thumbnail(photo))
        plain=c.store.add("小兰","屏幕截图")
        c.summon()
        row=c.board._rows[ident]
        self.assertFalse(row.photo.isVisible())
        self.assertFalse(row.elapsed.isVisible())
        self.assertNotEqual(row.read.text(),"今天")
        self.assertFalse(row.source.isVisible())
        self.assertTrue(c.board._rows[plain].source.isVisible())
        row.read.click()
        self.assertTrue(row.photo.isVisible())
        self.assertFalse(row.elapsed.isVisible())
        self.assertFalse(row.source.isVisible())
        c.refresh()
        self.assertTrue(row.photo.isVisible())
        QTest.qWait(40)
        QTest.mouseClick(row.photo,Qt.LeftButton)
        self.assertTrue(row.opened)
        self.assertTrue(row.photo.preview and row.photo.preview.isVisible())
        row.read.click()
        self.assertIsNone(row.photo.preview)
        self.assertFalse(row.photo.isVisible())
        self.assertFalse(row.source.isVisible())
        self.assertEqual(next(x.what for x in c.store.active() if x.id==ident),"屏幕截图")

    def test_no_decorative_text_and_action_names_still_available(self):
        from PySide6.QtWidgets import QPushButton
        c=self.ctl
        c.summon()
        b=c.board
        b.status_provider=lambda:'离线试演'
        b.update_status()
        self.assertEqual(b.status.text(),'')
        self.assertEqual(b.status.accessibleName(),'离线试演')
        self.assertFalse(b.status.pixmap().isNull())
        self.assertFalse(b.search.placeholderText())
        b.status_provider=lambda:'通知监听不可用'
        b.update_status()
        self.assertEqual(b.status.text(),'通知监听不可用')
        b.status_provider=lambda:'通知已连接'
        b.update_status()
        self.assertTrue(b.status.pixmap().isNull())
        self.assertEqual(b.status.text(),'')
        b.key_button.click()
        self.assertTrue(all(k.accessibleName() for k in b.edits))
        self.assertTrue(all(not w.text() for w in b.key_panel.findChildren(QPushButton)))
        b.close_keys()
        self.assertEqual(self.pet.toolTip(),'')

    def test_thumbnail_before_naming_and_arrival_time(self):
        from PySide6.QtGui import QImage
        image=QImage(48,48,QImage.Format_RGB32)
        image.fill(Qt.white)
        c=self.ctl
        ident=c.store.add(what="屏幕截图",thumbnail=main.thumbnail(image))
        c.summon()
        row=c.board._rows[ident]
        self.assertTrue(row.photo.isVisible())
        row.entry.setText("小林")
        QTest.keyClick(row.entry,Qt.Key_Return)
        self.assertFalse(row.photo.isVisible())
        c._present({ident:"小林"},["小林"],1,"合成来信")
        self.assertTrue(row.badge.isVisible())
        self.assertEqual(row.read.accessibleName(),"拆信")
        self.assertEqual(row.read.key,"mail")
        row.read.click()
        self.assertFalse(row.elapsed.isVisible())
        self.assertTrue(row.badge.isVisible())
        self.assertTrue(row.photo.isVisible())
        c.board.hide()
        self.assertTrue(row.photo.isHidden())

    def test_note_scan_animates_and_stops_without_submitting(self):
        c=self.ctl
        c.begin_note(None)
        w=c.note
        w.set_busy(True)
        self.assertFalse(w.save.isEnabled())
        self.assertEqual(w.shot.accessibleName(),'识别中')
        self.assertFalse(w.hint.text())
        self.assertTrue(w.shot.busy)
        w.scanned('小林','')
        self.assertTrue(w.save.isEnabled())
        self.assertEqual(w.who.text(),'小林')
        self.assertEqual(w.shot.key,'check')
        self.assertTrue(w.scan_reset.isActive())
        self.assertFalse(w.hint.text())
        self.assertEqual(len(c.store.active()),1)
        w.set_busy(True)
        self.assertFalse(w.scan_reset.isActive())
        w.hide()
        self.assertEqual(w.shot.motion.state(),w.shot.motion.State.Stopped)
        c.begin_note(None)
        self.assertTrue(w.shot.isEnabled())
        self.assertEqual(w.shot.key,'scan')
        w.hide()

    def test_note_scan_no_sender_keeps_name_without_creating_card(self):
        from PySide6.QtGui import QImage
        c=self.ctl
        c.ocr_available=True
        target=NS(hwnd=11,pid=55,title='模拟聊天窗口')
        photo=QImage(90,70,QImage.Format_RGB32)
        photo.fill(Qt.white)
        with patch.object(main,'foreground',return_value=target), \
             patch.object(main,'grab_window',return_value=photo), \
             patch.object(main,'read_lines',return_value=[]):
            self.note_key()
            c.note.who.setText('小林')
            for perform in (c.note.shot.click,lambda:self.note_key(1)):
                perform()
                c.captures.waitForDone()
                app.processEvents()
                self.assertEqual(c.note.hint.text(),'未识别到姓名')
                self.assertEqual(c.note.who.text(),'小林')
                self.assertEqual(len(c.store.active()),1)
            c.note.hide()

    def test_mailbox_compose_search_and_keys(self):
        c=self.ctl
        c.summon()
        b=c.board
        QTest.keyClick(b.input,Qt.Key_F,Qt.ControlModifier)
        b.search.setText("不存在")
        self.assertFalse(b._rows[self.id].isVisible())
        QTest.keyClick(b.search,Qt.Key_Escape)
        self.assertTrue(b._rows[self.id].isVisible())
        b.key_button.click()
        b.sound.click()
        self.assertFalse(self.pet.sound)
        b.focus.click()
        self.assertTrue(self.pet.focus_mode)
        b.focus.click()
        self.assertFalse(self.pet.focus_mode)
        b.close_keys()
        b.input.setText("老王 排练")
        b.write_btn.click()
        self.assertEqual(c.note.mode,'ack')
        self.assertFalse(b.isVisible())
        self.assertEqual([(x.who,x.what) for x in c.store.active() if x.who=='老王'],[('老王','排练')])
        c.note.hide()
        c.summon()
        b.input.setText("王")
        QTest.keyClick(b.input,Qt.Key_Return)
        self.assertEqual(c.note.mode,'edit')
        self.assertEqual(len(c.store.active()),2)
        c.note.hide()

    def test_close_during_unfold_discards_page(self):
        p=self.pet
        p.demo()
        self.step(DASH+.02)
        p.take_demo()
        self.step(.01)
        self.assertIsNotNone(p._page_layer)
        p.set_scroll(True)
        self.step(1.04)
        self.assertTrue(p._page_layer[0][1])
        p.take_demo()
        self.assertIsNone(p._page_layer)
        self.assertIsNone(p.letter)

    def test_updated_toast_dedup_and_clear(self):
        stamp=datetime.fromtimestamp(self.now,timezone.utc)
        data=[NS(text="青禾"),NS(text="仅保留在内存里的通知摘要")]
        toast=NS(id=33,creation_time=stamp,app_info=NS(app_user_model_id="QQ",
            display_info=NS(display_name="QQ")),
            notification=NS(visual=NS(get_binding=lambda _:NS(get_text_elements=lambda:data))))
        gate=NotificationGate(self.now-1)
        self.ctl.reply_watch._consume_snapshot([toast,toast],gate,0)
        QTest.qWait(20)
        self.assertEqual(self.pet.count,1)
        self.assertEqual(self.play.call_count,1)
        self.step(DASH+.01)
        self.native_read()
        self.assertEqual(self.pet.letter.text,data[1].text)
        self.hit(body="第二条")
        self.assertIsNone(self.pet.letter)
        self.assertEqual(self.pet.state,"hold")
        self.native_read()
        self.assertEqual(self.pet.letter.text,"第二条")
        self.ctl.mark_replied()
        self.assertIsNone(self.pet.letter)
        self.assertFalse(self.ctl.letters)
        for f in self.path.rglob('*'):
            if f.is_file():
                self.assertNotIn(data[1].text.encode(),f.read_bytes())

    def test_focus_sound_and_hidden(self):
        p=self.pet
        p.set_focus_mode(True)
        self.hit()
        self.assertEqual(p.state,"hold")
        self.assertFalse(self.play.called)
        self.native_read()
        self.assertFalse(p.frames.isActive())
        self.assertEqual(p.state,'read')
        self.ctl.keep_waiting()
        p.set_focus_mode(False)
        p.visible_action.setChecked(False)
        self.hit()
        self.assertTrue(self.ctl.reply_notice.isVisible())
        self.assertFalse(self.play.called)
        self.native_read()
        self.assertTrue(p.isVisible())
        self.native_read()
        self.assertFalse(p.isVisible())
        self.ctl.keep_waiting()
        p.visible_action.setChecked(True)
        p.sound_action.setChecked(False)
        self.hit()
        self.assertFalse(self.play.called)

    def test_shortcut_keycaps(self):
        from waitingfor.shortcut_row import _keys
        self.assertEqual(_keys("Ctrl++"), ["Ctrl","+"])
        self.assertEqual(_keys("Meta+Shift+F1"), ["Win","Shift","F1"])
        self.assertEqual(_keys("F2"), ["F2"])
        self.ctl.summon()
        b=self.ctl.board
        b.key_button.click()
        QTest.qWait(80)
        self.assertEqual([e.toolTip() for e in b.edits],
                         ["写信","截图识字","继续等","标为已回","收信或收起"])
        old=self.ctl.keys
        for e, combo in zip(b.edits,old):
            self.assertEqual(e.face.geometry(),e.rect())
            e.face.play()
            self.assertEqual(e.keySequence().toString(),combo)
        e=b.edits[2]
        QTest.mouseClick(e.line,Qt.LeftButton)
        QTest.keyClick(e,Qt.Key_K,Qt.ControlModifier|Qt.AltModifier)
        self.assertEqual(_keys(e.line.text()),["Ctrl","Alt","K"])
        self.assertEqual(e.keySequence().toString(),"Ctrl+Alt+K")
        QTest.keyClick(e,Qt.Key_Tab)
        self.assertTrue(b.edits[3].hasFocus())
        self.assertEqual(self.ctl.keys,old)

    def test_shortcut_and_paper_settings(self):
        p=self.pet
        ctl=self.ctl
        ctl.toggle()
        app.processEvents()
        ctl.board.key_button.click()
        app.processEvents()
        edit=ctl.board.edits[4]
        self.assertTrue(edit.isVisible())
        edit.setKeySequence(QKeySequence("Ctrl+Shift+F16"))
        save=next(b for b in ctl.board.key_panel.findChildren(QPushButton) if b.accessibleName()=="完成")
        save.click()
        self.assertTrue(ctl.board.key_error.isVisible())
        self.assertEqual(ctl.keys[4],"Ctrl+Shift+F20")
        edit.setKeySequence(QKeySequence("Ctrl+Shift+F21"))
        save.click()
        self.assertEqual(ctl.keys[4],"Ctrl+Shift+F21")
        self.assertEqual(main.load_keys(self.path,messenger=True)[0],ctl.keys)
        p.paper_group.actions()[1].trigger()
        self.assertTrue(p.scroll)
        p.demo()
        self.step(DASH+.03)
        self.native_read()
        self.step(1.7)
        self.assertTrue(p.letter.demo)
        self.native_read()
        self.assertFalse(p.preview or p.count or ctl.letters)
        self.assertEqual(p.state,'eat')
        self.assertGreater(len(rows("長文"*100+"🌸")),4)

    def test_interrupt_and_cancel(self):
        p=self.pet
        p.showcase()
        self.assertTrue(p.preview)
        self.hit()
        self.assertFalse(p.preview)
        self.assertEqual(p.state,'dash')
        self.ctl.keep_waiting()
        self.assertFalse(p.timer.isActive())
        self.assertEqual(p.state,'eat')
        self.assertIsNone(self.play.call_args.args[0])
        self.hit(body="")
        self.step(DASH+.01)
        self.native_read()
        self.assertIn("来源",p.letter.text)
        self.ctl.name(self.id,"改名")
        self.assertFalse(self.ctl.letters)
        self.assertIsNone(p.letter)

    def note_key(self,index=0):
        hot=self.ctl.hotkey
        mods,vk,_=hot.live[hot.ID+index]
        self.assertTrue(hot.api.PostThreadMessageW(ctypes.windll.kernel32.GetCurrentThreadId(),
            0x312,hot.ID+index,mods | (vk<<16)))
        QTest.qWait(70)

    def test_write_and_notify_once(self):
        c=self.ctl
        with patch.object(main,'foreground',return_value=None):
            self.note_key()
        w=c.note
        self.assertTrue(w.who.hasFocus() and w.with_fox)
        self.assertFalse(c.board.isVisible() or self.pet.isVisible())
        w.who.setText('老王')
        w.what.setText('周五排练')
        QTest.keyClick(w.who,Qt.Key_Return)
        w.send()
        self.assertEqual(w.mode,'ack')
        cards=[x for x in c.store.active() if x.who=='老王']
        self.assertEqual([x.what for x in cards],['周五排练'])
        self.assertFalse(c.store.picture(cards[0].id))
        for seconds in (.18,.44,.89,1.24,1.82,2.31):
            w.started=time.monotonic()-seconds
            self.assertFalse(w.grab().isNull())
        self.hit(who='小王')
        self.assertFalse(self.pet.count)
        self.hit(who='老王')
        self.assertFalse(w.isVisible())
        self.assertTrue(self.pet.isVisible())
        self.assertEqual(self.pet.state,'dash')

    def test_write_cancel_failure_and_focus(self):
        c=self.ctl
        c.begin_note(None)
        w=c.note
        w.who.setText('王')
        w.send()
        self.assertEqual(w.mode,'edit')
        w.who.setText('老王')
        with patch.object(c.store,'add',side_effect=main.sqlite3.Error('test')):
            w.send()
        self.assertEqual(w.who.text(),'老王')
        self.assertEqual(w.mode,'edit')
        QTest.keyClick(w.who,Qt.Key_Escape)
        self.assertTrue(self.pet.isVisible())
        self.assertEqual(len(c.store.active()),1)
        self.pet.set_focus_mode(True)
        c.begin_note(None)
        self.assertFalse(w.with_fox)
        w.who.setText('老王')
        w.send()
        self.assertEqual(w.mode,'ack')
        self.assertFalse(self.play.called)
        w.hide()

    def test_incoming_keeps_draft(self):
        c=self.ctl
        c.begin_note(None)
        c.note.who.setText('老王')
        self.hit()
        self.assertEqual(self.pet.state,'dash')
        self.assertTrue(self.pet.isVisible())
        self.assertFalse(c.note.with_fox)
        self.assertEqual(c.note.who.text(),'老王')
        c.keep_waiting()
        self.assertTrue(c.note.with_fox)
        self.assertFalse(self.pet.isVisible())
        c.note.hide()
        self.assertEqual(len(c.store.active()),1)

    def test_note_ocr_choice_and_stale_result(self):
        from waitingfor.recognition import Line
        from PySide6.QtGui import QImage
        window=NS(hwnd=11,pid=55,title='测试窗口')
        photo=QImage(90,70,QImage.Format_RGB32)
        c=self.ctl
        w=c.note
        c.ocr_available=True
        with patch.object(main,'foreground',return_value=window), \
             patch.object(main,'grab_window',return_value=photo) as grab, \
             patch.object(main,'read_lines',return_value=[Line('发件人：王 小 明',0,.12)]):
            self.note_key()
            w.who.setText('老王')
            w.what.setText('备注不变')
            self.note_key(1)
            c.captures.waitForDone()
            app.processEvents()
            self.assertTrue(w.choice.isVisible())
            self.assertEqual(w.who.text(),'老王')
            w.choice.click()
            self.assertEqual(w.who.text(),'王小明')
            self.assertEqual(w.what.text(),'备注不变')
            w.hide()
            c.scan_note()
            w.hide()
            c.begin_note(None)
            c.captures.waitForDone()
            app.processEvents()
            self.assertFalse(w.who.text() or w.busy)
            self.assertEqual(len(c.store.active()),1)
            self.assertEqual(grab.call_count,2)
            w.hide()

    def test_note_scan_fallbacks(self):
        from waitingfor.recognition import Line
        c=self.ctl
        self.assertEqual(main.note_sender([Line('老 王',.4,.05)],'微信'),'老王')
        self.assertEqual(main.note_sender([Line('正文 老王',.46,.50)],'老王 - 微信'),'')
        self.assertEqual(main.note_sender([Line('发件人：老王',0,.1),Line('发件人：小李',0,.3)]),'')
        with patch.object(main,'foreground',return_value=NS(title='模拟',hwnd=5,pid=12)):
            c.ocr_available=False
            c.scan_note()
            self.assertFalse(c.note.busy)
            c.note.who.setText('老王')
            c.ocr_available=True
            with patch.object(main,'grab_window',side_effect=OSError):
                c.scan_note()
                c.captures.waitForDone()
                app.processEvents()
            self.assertFalse(c.note.busy)
            self.assertEqual(c.note.who.text(),'老王')
            c.note.send()
            self.assertEqual(len(c.store.active()),2)

    def test_busy_board_command_does_not_block_new_receive(self):
        hot=self.ctl.hotkey
        api=hot.api
        hot.suspend()
        self.assertTrue(api.RegisterHotKey(None,91,0x4006,0x70+19-1))
        try:
            mainkeys=self.ctl.keys
            _,errors=hot.configure(mainkeys)
            self.assertEqual(len(errors),1)
            self.ctl.save_keys(*mainkeys[:4],"Ctrl+Shift+F23")
            self.assertEqual(self.ctl.keys[4],"Ctrl+Shift+F23")
            self.assertNotIn(hot.ID+3,hot.live)
            self.assertIn(hot.ID+4,hot.live)
            self.assertEqual(main.load_keys(self.path,messenger=True)[0],self.ctl.keys)
        finally:
            api.UnregisterHotKey(None,91)

if __name__=="__main__":
    unittest.main(verbosity=2)
