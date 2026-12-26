"""PySide6 integration. Temporary DB, no notifications, no actual shortcuts."""
import json
from dataclasses import replace
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch
import unittest

if len(sys.argv)==3 and (Path(sys.argv[1])/"main.py").is_file():
    sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
    sys.stdout=sys.stderr=Path(sys.argv[2]).open("w",encoding="utf-8",buffering=1)
    sys.argv=sys.argv[:1]
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import main
from isolated_reply_backend import isolate_origins
from waitingfor.evidence import GroupEvent, GroupRule
from waitingfor.pet import DEFAULT, Pet
from waitingfor.plum_gestures import sample as pose, PlumGestures
from waitingfor.motion import Plum
from waitingfor.reply_watch import NotificationGate
from datetime import datetime, timezone
from types import SimpleNamespace as NS

app = QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)
isolate_origins(main)


class PetTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.pet = p = Pet(self.path / "pet-skin")
        with patch.object(main.GlobalHotkey, "configure", lambda self, keys:(keys, [])), \
             patch.object(main,"chinese_available",return_value=True):
            self.ctl = main.Controller(app, main.Store(self.path / "test.db"), self.path,
                                       pet=p, offline=True)
            self.ctl.images.waitForDone()
        self.addCleanup(self.ctl.close)
        self.id = self.ctl.store.add("青禾","排练")
        self.ctl.refresh()
        self.now = time.time()+10
        self.ctl.reply_watch.matcher.clock = lambda:self.now
        app.processEvents()

    def notify(self, name="青禾"):
        self.ctl.reply_watch.received.emit(self.ctl.epoch, self.now, (name,))
        app.processEvents()

    def test_actual_toast_gate_sender_and_interrupt(self):
        p = self.pet
        stamp = datetime.fromtimestamp(self.now, timezone.utc)
        items = [NS(text="青禾"), NS(text="fixture")]
        toast = NS(id=10, creation_time=stamp, app_info=NS(app_user_model_id="QQ",
                   display_info=NS(display_name="QQ")),
                   notification=NS(visual=NS(get_binding=lambda _: NS(get_text_elements=lambda:items))))
        gate = NotificationGate(self.now-5)
        p.demo()
        self.notify("路过")
        self.assertTrue(p.preview)
        self.ctl.reply_watch._consume_snapshot([toast,toast], gate, self.ctl.epoch)
        app.processEvents()
        self.assertEqual((p.state,p.count,p.preview),("E1",1,False))
        self.assertFalse(self.ctl.reply_notice.isVisible())
        QTest.qWait(640)
        self.assertEqual(p.state,"F3")
        QTest.qWait(p.skin.ms["F3"])
        self.assertEqual(p.state,"F4")
        self.assertFalse(p.timer.isActive())
        self.assertFalse(self.ctl.board.isVisible())
        QTest.mouseClick(p,Qt.LeftButton)
        self.assertTrue(self.ctl.board.isVisible())
        self.assertEqual(len(self.ctl.store.active()),1)
        self.assertEqual(p.count,1)
        p.keep_action.trigger()
        self.assertEqual((p.state,p.count),("F0",0))
        self.notify()
        self.assertEqual(p.state,"F1")
        p.done_action.trigger()
        self.assertEqual(len(self.ctl.store.archived()),1)
        self.assertEqual(p.state,"F0")

    def test_idle_and_demo_are_visual_only(self):
        p=self.pet
        p.try_action.trigger()
        sequence=[]
        for _ in range(6):
            sequence.append(p.state)
            p._next()
        self.assertEqual(sequence,["E0","E1","F2","F3","F4","awake"])
        self.assertFalse(self.ctl._pending_replies)
        self.assertFalse(p.done_action.isEnabled())
        self.assertEqual(len(self.ctl.store.active()),1)

    def test_motion_interrupt_from_bite_and_pause(self):
        p = self.pet
        self.assertIsInstance(p.skin.rig, PlumGestures)
        self.assertIs(PlumGestures.paint, Plum.paint)
        self.assertTrue(p.frames.isActive())
        p.demo()
        p._started -= p.skin.ms['E0']*.00031
        bite = p._pose(time.monotonic())
        self.assertTrue(bite.snack > .99 and bite.ly < 430)
        self.notify()
        self.assertEqual(p.state, "E1")
        self.assertLess(abs(p._previous.ly-bite.ly), 10)
        self.assertEqual(p._pose(p._started+.18).snack, 0)
        self.assertEqual(p._pose(p._started+.18).cover, 1)
        p.set_focus_mode(True)
        self.assertFalse(p.frames.isActive())
        self.assertEqual(p._pose(p._started).letter, 1)
        self.assertEqual(p._pose(p._started), p._pose(p._started+1))
        p.set_focus_mode(False)
        self.assertTrue(p.frames.isActive())
        p.visible_action.setChecked(False)
        self.assertFalse(p.frames.isActive() or p.timer.isActive())

    def test_full_showcase_and_no_fake_delivery(self):
        p=self.pet
        p.showcase()
        states=[]
        for _ in range(8):
            states.append(p.state)
            p._next()
        self.assertEqual(states,["awake","F0","E0","E1","F2","F3","F4","awake"])
        self.assertFalse(p.preview or p.count)
        p.showcase()
        p._next()
        p._started-=3.6
        self.notify()
        self.assertEqual((p.state,p.count,p.preview),("F1",1,False))
        self.assertGreater(p._previous.nod,15)
        self.assertFalse(p.full_action.isEnabled())

    def test_interrupt_any_bite_frame(self):
        for tick in range(480):
            sample=pose("E0",tick/60,8,tick/60)
            first=pose("E1",0,.18,tick/60,sample)
            self.assertEqual(first,sample)
            middle=pose("E1",.09,.18,tick/60+.09,sample)
            self.assertEqual(middle.bites,sample.bites)
            self.assertFalse(middle.letter)
            end=pose("E1",.18,.18,tick/60+.18,sample)
            self.assertEqual((end.snack,end.cover,end.letter),(0,1,0))
            dressed=pose("F2",.38,.38,tick/60+.56,end)
            self.assertEqual((dressed.snack,dressed.hat,dressed.letter),(0,1,0))

    def test_bites_require_contact_and_persist(self):
        for phase in (0, 1.9, 3.1):
            bites = 0
            for tick in range(481):
                p = pose("E0",tick/60,8,phase+tick/60)
                if p.bites != bites:
                    self.assertEqual(p.bites,bites+1)
                    self.assertEqual((p.eyes,p.snack,p.mouth),(0,1,0))
                    self.assertLessEqual(p.ry-(66 if bites==0 else 56),366+p.nod+p.bob)
                    bites = p.bites
            self.assertEqual(bites,2)
            for state,duration in (("F0",9),("E1",.18)):
                for tick in range(31):
                    next_pose=pose(state,tick/60,duration,phase+8+tick/60,p)
                    if next_pose.snack:
                        self.assertEqual(next_pose.bites,2)

    def test_eyes_stay_closed_while_smile_relaxes(self):
        for state, duration, start, end in (("E0",8,.31,.53),("F3",3.25,.29,.73)):
            for tick in range(round(start*100),round(end*100)+1):
                t=duration*tick/100
                self.assertAlmostEqual(pose(state,t,duration,t).eyes,0,places=6)

    def test_dozing_face_is_not_eating_or_smiling(self):
        p = pose("F0",3.55,9,3.55)
        self.assertEqual((p.mouth,p.eyes,p.happy_lids,p.doze,p.resting),(0,0,0,1,1))
        self.assertFalse(p.snack or p.letter)
        self.assertEqual(pose("F3",1.5,3.25,1.5).happy_lids,1)
        self.assertEqual(pose("E0",2.65,8,2.65).happy_lids,1)

    def test_timeline_and_sprite_compatibility(self):
        import shutil
        p = self.pet
        now, previous = 0, None
        for state in ("awake","F0","E0","E1","F2","F3","F4","F0"):
            duration = p.skin.ms[state]/1000
            def at(t):
                return pose(state, t, duration, now+t, previous)
            if previous:
                self.assertEqual(at(0), previous)
            moving = {at(i/30) for i in range(int(duration*30))}
            self.assertGreater(len(moving), duration*20)
            self.assertFalse(any(frame.snack and frame.letter for frame in moving))
            if state == "F3":
                self.assertTrue(any(a.toe > .9 and a.letter == 1 for a in moving))
            previous = at(duration)
            now += duration
        shutil.copytree(DEFAULT,p.external)
        config = p.external/"skin.json"
        doc = json.loads(config.read_text(encoding="utf-8"))
        del doc["motion"]
        config.write_text(json.dumps(doc),encoding="utf-8")
        self.assertTrue(p.reload_skin())
        self.assertIsNone(p.skin.rig)
        self.assertFalse(p.frames.isActive())
        self.assertTrue(p.timer.isActive())

    def test_merge_rename_cooldown_and_release(self):
        p=self.pet
        self.notify()
        self.now+=1
        self.notify()
        self.assertEqual((p.count,p.state),(2,"F1"))
        second=self.ctl.store.add("另一人")
        self.notify("另一人")
        self.assertEqual(p.count,3)
        self.ctl.name(second,"新名字")
        self.assertEqual(p.count,2)
        self.ctl.mark_replied()
        self.assertEqual(p.count,0)
        self.ctl.store.add("青禾")
        self.notify()
        self.assertEqual(p.state,"F4")
        self.ctl.keep_waiting()
        self.notify()
        self.assertEqual(p.state,"F1")

    def test_focus_and_single_fallback(self):
        p=self.pet
        p.set_focus_mode(True)
        self.notify()
        self.assertEqual(p.state,"F3")
        self.ctl.keep_waiting()
        p.visible_action.setChecked(False)
        self.notify()
        self.assertFalse(self.ctl.reply_notice.isVisible())
        self.ctl.keep_waiting()
        p.set_focus_mode(False)
        self.notify()
        self.assertTrue(self.ctl.reply_notice.isVisible())
        self.assertNotIn("青禾",self.ctl.reply_notice.caption.text())
        p.visible_action.setChecked(True)
        self.assertTrue(p.isVisible())
        self.assertEqual(p.state,"F4")
        self.assertFalse(self.ctl.reply_notice.isVisible())

    def test_verified_port_ignores_untrusted_and_duplicates(self):
        rule=GroupRule(("synthetic","club"),"lead","rehearsal","original")
        token=self.ctl.bind_group(self.id,rule)
        self.notify()
        self.assertEqual(self.pet.count,0)
        event=GroupEvent(rule.source,rule.person,rule.topic,"rescheduled","m2",self.now)
        def check(ev):
            return self.ctl.accept_verified(*token,ev)[self.id]
        self.assertEqual(check(event)["evidence_type"],"uncertain")
        event=replace(event,incoming=True)
        self.assertEqual(check(replace(event,topic=None))["evidence_type"],"uncertain")
        self.assertFalse(check(replace(event,person="peer"))["hit"])
        self.assertEqual(check(event)["evidence_type"],"event_update")
        self.assertTrue(check(event)["is_duplicate"])
        self.assertEqual(self.pet.count,1)
        self.ctl.keep_waiting()
        self.assertTrue(check(event)["is_duplicate"])
        next_ev=replace(event,uid="m3",reply_to="original")
        self.assertEqual(check(next_ev)["evidence_type"],"confirmed_reply")
        self.ctl.name(self.id,"改名")
        self.assertFalse(self.ctl.accept_verified(*token,next_ev))
        self.assertEqual(self.pet.count,0)

    def test_external_reload_and_bad_manifest(self):
        import shutil
        p=self.pet
        shutil.copytree(DEFAULT,p.external)
        self.notify()
        cfg=p.external/"skin.json"
        doc=json.loads(cfg.read_text(encoding="utf-8"))
        doc["height"]=132
        doc["clips"]["F3"] *= 2
        cfg.write_text(json.dumps(doc),encoding="utf-8")
        self.assertTrue(p.reload_skin())
        self.assertEqual((p.height(),p.state,p.count),(140,"F4",1))
        self.assertEqual(len(p.skin.clips["F3"]),2)
        doc["clips"]["F3"][0]["file"]="../outside.png"
        cfg.write_text(json.dumps(doc),encoding="utf-8")
        skin=p.skin
        with patch.object(main,"tray_warning",return_value=True):
            self.assertFalse(p.reload_skin())
        self.assertIs(p.skin,skin)

    def test_clear_and_stale_signal(self):
        self.notify()
        stamp=self.ctl.epoch
        with patch.object(main.QMessageBox,"question",return_value=main.QMessageBox.Yes):
            self.ctl.clear_records()
        self.ctl.store.add("青禾")
        self.ctl.reply_received(stamp,self.now,("青禾",))
        self.assertFalse(self.ctl._pending_replies)
        self.assertEqual(self.pet.count,0)


if __name__=="__main__":
    unittest.main(verbosity=2)
