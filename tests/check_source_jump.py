"""Source migration/routing/Qt interaction checks, all data and backends isolated."""
import ctypes
from ctypes import wintypes
from contextlib import ExitStack
from datetime import date, datetime
from pathlib import Path
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

source = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
sys.path.insert(0, str(source))
log = Path(sys.argv[2]) if len(sys.argv)>2 else Path(__file__).with_suffix(".log")
sys.stdout = sys.stderr = log.open("w", encoding="utf-8", buffering=1)
sys.argv = [sys.argv[0]]
from PySide6.QtCore import QEvent, QMimeData, QPointF, Qt
from PySide6.QtGui import QDropEvent, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton
import main
from waitingfor.store import Card, Store
from waitingfor.window_source import Source, Window, OriginContext, NativeWindows, rank_windows, valid_aumid
from waitingfor.reply_watch import ReplyWatch, NotificationGate
from waitingfor.capture import Capture, png, thumbnail

app = QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)


def wait_for(test, timeout=3):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        app.processEvents()
        if test(): return
        time.sleep(.005)
    raise AssertionError("Condition timed out")


class FakeWindows:
    def __init__(self, windows=()):
        self.values=list(windows)
        self.fg=0
        self.activations=[]
        self.launches=[]
        self.success=True
    def foreground(self): return self.fg
    def process_id(self, hwnd):
        if hwnd == -1: return os.getpid()
        if hwnd and not any(w.hwnd==hwnd for w in self.values):
            return os.getpid()  # Unlisted handles in this isolated Qt fixture are its own widgets.
        return next((w.pid for w in self.values if w.hwnd==hwnd),0)
    def describe(self, hwnd): return next((w for w in self.values if w.hwnd==hwnd),None)
    def windows(self): return self.values
    def activate(self, window):
        self.activations.append(window.hwnd)
        return self.success
    def launch(self, aumid):
        self.launches.append(aumid)
        return self.success


def card(appname="qq.exe", who="Alice", title="original title", aumid=""):
    return Card(1,who,"message","",time.time(),None,b"","",appname,title,aumid)


class MigrationTests(unittest.TestCase):
    def test_v2_to_v3_keeps_all_rows_images_candidates_and_local_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);path=folder/"test.db"
            db=sqlite3.connect(path)
            db.executescript("""CREATE TABLE cards(id INTEGER PRIMARY KEY,who TEXT NOT NULL DEFAULT '',
                what TEXT NOT NULL DEFAULT '',source_text TEXT NOT NULL DEFAULT '',created_at REAL NOT NULL,
                closed_on TEXT,thumbnail BLOB NOT NULL DEFAULT X'',picture BLOB NOT NULL DEFAULT X'',
                candidate TEXT NOT NULL DEFAULT '');
                CREATE TABLE local_state(key TEXT PRIMARY KEY);PRAGMA user_version=2;""")
            now=datetime.now().timestamp()
            rows=[(7,"Alice","item","original",now,None,b"thumb",b"original picture",""),
                  (19,"","archive","result",now,date.today().isoformat(),b"old thumb",b"old image","candidate")]
            db.executemany("INSERT INTO cards VALUES(?,?,?,?,?,?,?,?,?)",rows)
            db.execute("INSERT INTO local_state VALUES('notice')");db.commit();db.close()
            event=b"2026-12-11T10:00:00,add\n"; (folder/"events.log").write_bytes(event)
            config=b'{"hotkey_capture":"F1"}';(folder/"config.json").write_bytes(config)
            for _ in range(2):
                store=Store(path)
                self.assertEqual(store.db.execute("PRAGMA user_version").fetchone()[0],3)
                self.assertEqual(store.db.execute("SELECT id,who,what,source_text,created_at,closed_on,thumbnail,picture,candidate FROM cards ORDER BY id").fetchall(),rows)
                self.assertEqual(store.db.execute("SELECT source_app,source_title,source_aumid FROM cards").fetchall(),[("","","")]*2)
                self.assertEqual(store.db.execute("SELECT * FROM local_state").fetchall(),[("notice",)])
                self.assertEqual(store.db.execute("PRAGMA integrity_check").fetchone(),("ok",))
                self.assertEqual((folder/"events.log").read_bytes(),event)
                self.assertEqual((folder/"config.json").read_bytes(),config)
                self.assertEqual(store.picture(7),b"original picture")
                store.close()

    def test_sources_persist_but_events_only_add_done_and_backfill_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/"test.db")
            try:
                key=store.add("SIMULATED_CONTACT",source_app="SIMULATED_APP.exe",source_title="SIMULATED_PRIVATE_TITLE")
                self.assertFalse(store.backfill_source(key,source_app="other.exe",source_aumid="Other.App"))
                other=store.add("Alice")
                self.assertTrue(store.backfill_source(other,source_app="Example.App",source_aumid="Example.App"))
                store.finish(key)
                self.assertFalse(store.backfill_source(key,source_app="other.exe"))
                self.assertEqual(store.archived()[0].source_title,"SIMULATED_PRIVATE_TITLE")
                text=store.events.read_text("utf-8")
                self.assertEqual([line.split(",")[1] for line in text.splitlines()],["add","add","done"])
                self.assertNotIn("SIMULATED",text)
                self.assertNotIn("Example.App",text)
            finally: store.close()


class RoutingTests(unittest.TestCase):
    def test_real_native_metadata_from_synthetic_child_on_isolated_desktop(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/"state.json"
            child=subprocess.Popen([sys.executable,"-B",str(Path(__file__).with_name("native_source_fixture.py")),str(state)],
                                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                wait_for(lambda:state.is_file() and state.stat().st_size>0,timeout=5)
                info=json.loads(state.read_text("utf-8"))
                native=NativeWindows()
                value=native.describe(info["hwnd"])
                self.assertIsNotNone(value)
                # A venv pythonw redirector may launch a second interpreter;
                # compare with the fixture's real window-owner PID.
                self.assertEqual(value.pid,info["pid"])
                self.assertNotEqual(value.pid,os.getpid())
                self.assertEqual(value.app.casefold(),Path(sys.executable).name.casefold())
                self.assertEqual(value.title,"SIMULATED_NATIVE_SOURCE")
                self.assertTrue(value.main)
                self.assertTrue(any(w.hwnd==value.hwnd for w in native.windows()))
                context=OriginContext(native)
                self.assertEqual(context.captured(NS(hwnd=value.hwnd,pid=value.pid,title=value.title)),
                                 Source(value.app,value.title))
                user=ctypes.WinDLL("user32")
                user.PostMessageW.argtypes=[wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM]
                self.assertTrue(user.PostMessageW(value.hwnd,0x10,0,0))
                self.assertEqual(child.wait(timeout=3),0)
            finally:
                if child.poll() is None:
                    child.terminate();child.wait(timeout=3)

    def test_same_process_who_then_saved_title_then_main_window(self):
        windows=[Window(1,41,"qq.exe","QQ",True),Window(2,42,"chrome.exe","Alice",True),
                 Window(3,41,"QQ.EXE","original title - QQ",False),Window(4,41,"qq.exe","Alice - QQ",False)]
        self.assertEqual([w.hwnd for w in rank_windows(card(),windows)],[4,3,1])
        self.assertEqual([w.hwnd for w in rank_windows(card(who="Unknown"),windows)],[3,1,4])
        self.assertEqual([w.hwnd for w in rank_windows(card(who=""),windows)],[1,3,4])

    def test_process_activation_is_preferred_to_launch_and_failure_is_safe(self):
        backend=FakeWindows([Window(1,41,"qq.exe","Alice")]);context=OriginContext(backend)
        self.assertTrue(context.open(card(aumid="Example.App")))
        self.assertEqual(backend.activations,[1]);self.assertEqual(backend.launches,[])
        backend.success=False
        self.assertFalse(context.open(card(aumid="Example.App")))
        self.assertEqual(backend.launches,[])
        self.assertFalse(context.open(card(appname="missing.exe")))

    def test_aumid_launch_only_when_no_window_and_path_is_not_executable(self):
        backend=FakeWindows();context=OriginContext(backend)
        self.assertTrue(context.open(card(appname="Example.App",aumid="Example.App!Main")))
        self.assertEqual(backend.launches,["Example.App!Main"])
        for value in ('C:\\bad.exe','../bad','shell:Other','..','bad\nname'):
            self.assertFalse(context.open(card(aumid=value)))
        self.assertEqual(len(backend.launches),1)
        native=NativeWindows.__new__(NativeWindows);calls=[]
        native.shell=lambda *args:(calls.append(args) or 33)
        self.assertTrue(native.launch("Example.App!Main"))
        self.assertEqual(calls[0],(None,"open","shell:AppsFolder\\Example.App!Main",None,None,1))
        self.assertFalse(native.launch('C:\\bad.exe'))
        self.assertEqual(len(calls),1)

    def test_minimized_restore_before_activation_and_stale_handle_rejected(self):
        native=NativeWindows.__new__(NativeWindows);value=Window(5,41,"qq.exe","Alice");calls=[]
        native.describe=lambda hwnd:value;native.hung=lambda hwnd:False;native.iconic=lambda hwnd:True
        native.show=lambda hwnd,mode:calls.append(("restore",hwnd,mode))
        native.set_foreground=lambda hwnd:(calls.append(("activate",hwnd)) or 1)
        self.assertTrue(native.activate(value))
        self.assertEqual(calls,[("restore",5,9),("activate",5)])
        native.describe=lambda hwnd:Window(5,42,"other.exe","Alice")
        self.assertFalse(native.activate(value));self.assertEqual(len(calls),2)

    def test_last_external_source_survives_own_focus_but_not_unknown_external(self):
        backend=FakeWindows([Window(9,41,"qq.exe","SIMULATED_TITLE")]);context=OriginContext(backend)
        backend.fg=9;self.assertEqual(context.remember(),Source("qq.exe","SIMULATED_TITLE"))
        backend.fg=-1;self.assertEqual(context.remember().source_app,"qq.exe")
        backend.fg=0;self.assertEqual(context.remember(),Source())


class ControllerTests(unittest.TestCase):
    def fixture(self,folder,stack):
        backend=FakeWindows([Window(9,41,"qq.exe","SIMULATED_SOURCE_TITLE")]);backend.fg=-1
        context=OriginContext(backend);context.last=Source("qq.exe","SIMULATED_SOURCE_TITLE")
        class Denied:
            def get_access_status(self): return 2
        stack.enter_context(patch.object(main,"OriginContext",lambda:context))
        stack.enter_context(patch.object(main,"ReplyWatch",lambda path,parent:ReplyWatch(path,parent,backend_factory=lambda:(Denied(),1,0,1))))
        stack.enter_context(patch.object(main,"chinese_available",lambda:True))
        messages=[];stack.enter_context(patch.object(main,"tray_warning",lambda text:(messages.append(text) or True)))
        (folder/"config.json").write_text(json.dumps({"hotkey_keep_waiting":"Ctrl+Shift+F13","hotkey_mark_replied":"Ctrl+Shift+F14","hotkey_toggle":"Ctrl+Alt+F20","hotkey_capture":"Ctrl+Shift+F19"}),"utf-8")
        store=Store(folder/"test.db");ctl=main.Controller(app,store,folder);stack.callback(ctl.close)
        ctl.images.waitForDone();app.processEvents()
        return ctl,context,backend,messages

    def test_summon_captures_before_focus_and_native_activation_captures_other_hwnd(self):
        with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
            ctl,context,backend,messages=self.fixture(Path(tmp),stack);backend.fg=9
            with patch.object(ctl.board,"summon",side_effect=lambda:setattr(backend,"fg",-1)):
                ctl.summon()
            self.assertEqual(context.last.source_app,"qq.exe")
            context.last=Source();msg=wintypes.MSG();msg.message=0x06;msg.wParam=1;msg.lParam=9
            ctl.board.nativeEvent(b"windows_generic_MSG",ctypes.addressof(msg))
            self.assertEqual(context.last.source_title,"SIMULATED_SOURCE_TITLE")

    def test_text_paste_drag_and_screen_capture_keep_the_source_before_prompt(self):
        with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
            ctl,context,backend,messages=self.fixture(Path(tmp),stack)
            ctl.add_text("Alice item")
            self.assertEqual(ctl.store.active()[-1].source_app,"qq.exe")
            ctl.board.summon();app.processEvents()
            image=QImage(30,20,QImage.Format_RGB32);image.fill(Qt.blue)
            QApplication.clipboard().setImage(image)
            ctl.board.input.setFocus();QTest.keyClick(ctl.board.input,Qt.Key_V,Qt.ControlModifier)
            wait_for(lambda:len(ctl.store.active())==2)
            self.assertEqual(ctl.store.active()[-1].source_title,"SIMULATED_SOURCE_TITLE")
            mime=QMimeData();mime.setText("Alice dragged")
            event=QDropEvent(QPointF(5,5),Qt.MoveAction,mime,Qt.LeftButton,Qt.NoModifier)
            ctl.board.dropEvent(event)
            self.assertTrue(event.isAccepted())
            self.assertEqual(ctl.store.active()[-1].source_app,"qq.exe")
            target=NS(hwnd=9,pid=41,title="SIMULATED_GRAB_TITLE")
            stack.enter_context(patch.object(main,"foreground",lambda:target))
            stack.enter_context(patch.object(main,"grab_window",lambda target:image))
            stack.enter_context(patch.object(main,"read_lines",lambda image:[]))
            ctl.capture_screen();wait_for(lambda:not ctl.capturing)
            self.assertEqual(ctl.store.active()[-1].source_title,"SIMULATED_GRAB_TITLE")
            self.assertNotIn("SIMULATED",ctl.store.events.read_text("utf-8"))

    def test_notification_backfill_is_confirmed_only_epoch_safe_and_preserves_origin(self):
        with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
            ctl,context,backend,messages=self.fixture(Path(tmp),stack)
            first=ctl.store.add("Alice");known=ctl.store.add("Alice",source_app="qq.exe",source_title="captured")
            pending=ctl.store.add();ctl.store.suggest(pending,"Alice")
            before=ctl.store.events.read_bytes();value=Source("Example.App!Main","","Example.App!Main")
            ctl.reply_watch.source_received.emit(ctl.epoch,time.time()+1,("Alice",),value);app.processEvents()
            cards={c.id:c for c in ctl.store.active()}
            self.assertEqual(cards[first].source_aumid,"Example.App!Main")
            self.assertEqual(cards[first].source_title,"")
            self.assertEqual(cards[known].source_app,"qq.exe")
            self.assertEqual(cards[pending].source_app,"")
            self.assertEqual(ctl.store.events.read_bytes(),before)
            key=ctl.store.add("Bob")
            ctl.reply_source_received(ctl.epoch-1,time.time()+1,("Bob",),value)
            self.assertEqual(next(c for c in ctl.store.active() if c.id==key).source_app,"")
            self.assertTrue(all(c.closed_on is None for c in ctl.store.active()))

    def test_open_hides_only_on_success_unknown_stays_and_warns_without_archiving(self):
        with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
            ctl,context,backend,messages=self.fixture(Path(tmp),stack)
            key=ctl.store.add("Alice",source_app="qq.exe");ctl.refresh();ctl.board.summon();app.processEvents()
            ctl.open_source(key);self.assertFalse(ctl.board.isVisible());self.assertEqual(backend.activations,[9])
            ctl.board.summon();backend.success=False
            ctl.open_source(key);self.assertTrue(ctl.board.isVisible());self.assertEqual(messages[-1],"未找到对应窗口")
            self.assertEqual(len(ctl.store.active()),1)
            self.assertEqual(ctl.store.archived(),[])

    def test_click_waits_for_double_click_interval_and_double_click_cancels_jump(self):
        with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
            ctl,context,backend,messages=self.fixture(Path(tmp),stack)
            key=ctl.store.add("Alice","item",source_app="qq.exe");ctl.refresh();ctl.board.summon();app.processEvents()
            row=ctl.board._rows[key];requests=[]
            ctl.board.openRequested.disconnect(ctl.open_source);ctl.board.openRequested.connect(requests.append)
            QTest.mouseClick(row.source,Qt.LeftButton)
            self.assertEqual(requests,[])
            wait_for(lambda:requests==[key],timeout=QApplication.doubleClickInterval()/1000+1)
            requests.clear()
            QTest.mouseClick(row.title,Qt.LeftButton);QTest.mouseDClick(row.title,Qt.LeftButton)
            self.assertTrue(row.entry.isVisible())
            QTest.qWait(QApplication.doubleClickInterval()+40)
            self.assertEqual(requests,[])
            row.entry.setText("Alice edited");QTest.keyClick(row.entry,Qt.Key_Return)
            self.assertEqual(ctl.store.active()[0].what,"edited")

    def test_shell_acceptance_waits_for_foreground_and_clear_invalidates_pending_check(self):
        with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
            ctl,context,backend,messages=self.fixture(Path(tmp),stack)
            backend.values=[]
            key=ctl.store.add("Alice",source_app="Example.App!Main",source_aumid="Example.App!Main")
            ctl.refresh();ctl.board.summon();app.processEvents()
            ctl.open_source(key)
            self.assertTrue(ctl.board.isVisible())  # Shell acceptance alone must not hide.
            backend.values=[Window(17,51,"example.exe","opened")];backend.fg=17
            wait_for(lambda:not ctl.board.isVisible())
            self.assertEqual(len(ctl.store.active()),1)
            ctl.board.summon();backend.values=[];backend.fg=-1
            ctl.open_source(key)
            from PySide6.QtWidgets import QMessageBox
            with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes): ctl.clear_records()
            QTest.qWait(250)
            self.assertEqual(messages,[])
            self.assertEqual(ctl.store.active(),[])

    def test_unnamed_card_message_can_open_source_without_committing_a_candidate(self):
        with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
            ctl,context,backend,messages=self.fixture(Path(tmp),stack)
            key=ctl.store.add(what="image",source_app="qq.exe")
            ctl.store.suggest(key,"Alice")
            ctl.refresh();ctl.board.summon();app.processEvents()
            row=ctl.board._rows[key]
            self.assertTrue(row.entry.isVisible())
            QTest.mouseClick(row.source,Qt.LeftButton)
            wait_for(lambda:not ctl.board.isVisible())
            self.assertEqual(backend.activations,[9])
            self.assertEqual(ctl.store.active()[0].who,"")
            self.assertEqual(ctl.store.active()[0].candidate,"Alice")

    def test_photo_reply_and_hide_cancel_pending_jump_and_keep_existing_actions(self):
        with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
            ctl,context,backend,messages=self.fixture(Path(tmp),stack)
            image=QImage(40,30,QImage.Format_RGB32);image.fill(Qt.blue)
            key=ctl.store.add("Alice","item",thumbnail=thumbnail(image),picture=png(image),source_app="qq.exe")
            ctl.refresh();ctl.board.summon();app.processEvents();row=ctl.board._rows[key];requests=[]
            ctl.board.openRequested.disconnect(ctl.open_source);ctl.board.openRequested.connect(requests.append)
            QTest.mouseClick(row.title,Qt.LeftButton);QTest.mouseClick(row.photo,Qt.LeftButton)
            self.assertIsNotNone(row.photo.preview)
            QTest.qWait(QApplication.doubleClickInterval()+40);self.assertEqual(requests,[])
            QTest.mouseClick(row.photo,Qt.LeftButton);self.assertIsNone(row.photo.preview)
            QTest.mouseClick(row.source,Qt.LeftButton);ctl.board.hide()
            QTest.qWait(QApplication.doubleClickInterval()+40);self.assertEqual(requests,[])
            ctl.board.summon();app.processEvents();QTest.mouseClick(row.title,Qt.LeftButton)
            row.findChild(QPushButton,"reply").click()
            QTest.qWait(QApplication.doubleClickInterval()+40)
            self.assertEqual(requests,[]);self.assertEqual(ctl.store.active(),[])
            self.assertEqual(len(ctl.store.archived()),1)


class NotificationMetadataTests(unittest.TestCase):
    def test_notification_source_is_aumid_not_display_name_or_body(self):
        elements=[NS(text="Alice"),NS(text="SIMULATED_PRIVATE_BODY")]
        value=NS(id=91,creation_time=time.time()+1,
                 app_info=NS(app_user_model_id="Example.App!Main",display_info=NS(display_name="SIMULATED_APP_NAME")),
                 notification=NS(visual=NS(get_binding=lambda kind:NS(get_text_elements=lambda:elements))))
        gate=NotificationGate(time.time())
        self.assertEqual(gate.consume(value)[1],("Alice",))
        self.assertEqual(gate.source,Source("Example.App!Main","","Example.App!Main"))
        self.assertNotIn("SIMULATED",repr(gate.source))


if __name__ == "__main__":
    unittest.main(verbosity=2)
