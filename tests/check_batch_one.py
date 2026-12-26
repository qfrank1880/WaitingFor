"""Run by run_qt_desktop.py on an isolated Windows desktop."""
from pathlib import Path
import ctypes as C
from ctypes import wintypes as W
from datetime import datetime, timedelta
import json
import os
import sys
import tempfile
import threading
import time
import traceback

source = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
sys.path.insert(0,str(source))
log_path=Path(sys.argv[2]) if len(sys.argv)>2 else Path(__file__).with_suffix(".log")
log=log_path.open("w",encoding="utf-8",buffering=1)
sys.stdout=sys.stderr=log
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QColor,QImage,QPainter
from PySide6.QtWidgets import QApplication,QWidget
from PySide6.QtTest import QTest
import main
from isolated_reply_backend import isolate_notifications
isolate_notifications(main)
from waitingfor import screen_capture as sc

app=QApplication([])
app.setQuitOnLastWindowClosed(False)
main.chinese_available=lambda: True
def wait(predicate, seconds=8):
    deadline=time.monotonic()+seconds
    while not predicate():
        assert time.monotonic()<deadline,"timed out"
        app.processEvents()
        time.sleep(.005)

class Fixture(QWidget):
    def paintEvent(self,event):
        p=QPainter(self)
        for x,y,color in ((0,0,"red"),(self.width()//2,0,"green"),
                          (0,self.height()//2,"blue"),(self.width()//2,self.height()//2,"yellow")):
            p.fillRect(x,y,self.width()//2,self.height()//2,QColor(color))
        p.end()

def run():
    with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
        folder=Path(tmp)
        config=folder/"config.json"
        config.write_text(json.dumps({"hotkey_keep_waiting":"Ctrl+Shift+F13","hotkey_mark_replied":"Ctrl+Shift+F14","hotkey_capture":"Ctrl+Shift+F22","hotkey_toggle":"Ctrl+Alt+F21"}),"utf-8")
        store=main.Store(folder/"test.db")
        warnings=[]
        main.tray_warning=warnings.append
        ctl=main.Controller(app,store,folder)
        board=ctl.board
        fixture=Fixture(None,Qt.Window|Qt.FramelessWindowHint)
        fixture.resize(640,400)
        fixture.move(50,50)
        fixture.show()
        app.processEvents()
        wait(lambda: fixture.windowHandle().isExposed())
        fixture.repaint()
        # On a private desktop PrintWindow may see a not-yet-published backing
        # store immediately after show(). Let Qt/DWM publish the fixture frame.
        QTest.qWait(80)
        hwnd=int(fixture.winId())
        native_pid=sc._get_pid
        def fixture_pid(h,p):
            result=native_pid(h,p)
            if h==hwnd:
                C.cast(p,C.POINTER(W.DWORD)).contents.value += 1000
            return result
        sc._get_pid=fixture_pid
        sc._get_foreground=lambda:hwnd
        clock=[0.]
        main.monotonic=lambda:clock[0]
        gate=threading.Event()
        entered=threading.Event()
        def delayed_ocr(image):
            entered.set()
            assert gate.wait(8),"OCR gate timed out"
            return []
        main.read_lines=delayed_ocr
        ident=ctl.hotkey.ID
        def trigger(action="capture"):
            key=ident+1 if action=="capture" else ident
            mods,vk,_=ctl.hotkey.live[key]
            assert C.windll.user32.PostThreadMessageW(C.windll.kernel32.GetCurrentThreadId(),0x312,key,mods|(vk<<16))
            app.processEvents()
        try:
            assert not warnings and len(ctl.hotkey.live)==4
            assert not board.key_button.isHidden()
            for _ in range(10):trigger()
            wait(lambda:len(store.active())==1 and not ctl.capturing)
            wait(entered.is_set)
            assert ctl.tray.icon().cacheKey()==ctl.icons["success"].cacheKey()
            assert not board.isVisible()
            saved=QImage.fromData(store.picture(store.active()[0].id))
            rect=W.RECT()
            assert sc._attribute(hwnd,9,C.byref(rect),C.sizeof(rect))==0
            assert (saved.width(),saved.height())==(rect.right-rect.left,rect.bottom-rect.top)
            for x,y,color in ((5,5,"red"),(saved.width()-6,5,"green"),
                              (5,saved.height()-6,"blue"),(saved.width()-6,saved.height()-6,"yellow")):
                assert saved.pixelColor(x,y)==QColor(color),(x,y,saved.pixelColor(x,y).name(),color)
            print("PASS native PrintWindow / DWM boundary at Qt DPR",fixture.devicePixelRatioF(),
                  "saved",saved.width(),saved.height(),"all four window corners; ten native hotkey messages => one card.")
            clock[0]=.999;trigger()
            assert len(store.active())==1 and not ctl.capturing
            pulses=[]
            timer=QTimer();timer.setInterval(10);timer.timeout.connect(lambda:pulses.append(1));timer.start()
            trigger("open");wait(board.isVisible);trigger("open");wait(lambda:not board.isVisible())
            wait(lambda:ctl.tray.icon().cacheKey()==ctl.icons["normal"].cacheKey())
            assert pulses and not gate.is_set()
            timer.stop()
            print("PASS save and check icon before OCR finishes; UI timer and native toggle remain responsive; icon restores after 1500 ms.")
            gate.set();ctl.images.waitForDone();app.processEvents()

            # Translate both native rectangles without introducing any Qt logical coordinates.
            old_rect,old_attr=sc._get_rect,sc._attribute
            def shifted_rect(h,p):
                result=old_rect(h,p)
                r=C.cast(p,C.POINTER(W.RECT)).contents
                r.left-=3000;r.right-=3000;r.top-=700;r.bottom-=700
                return result
            def shifted_frame(h,a,p,n):
                result=old_attr(h,a,p,n)
                r=C.cast(p,C.POINTER(W.RECT)).contents
                r.left-=3000;r.right-=3000;r.top-=700;r.bottom-=700
                return result
            sc._get_rect,sc._attribute=shifted_rect,shifted_frame
            clock[0]=1.001;trigger()
            wait(lambda:len(store.active())==2 and not ctl.capturing)
            second=QImage.fromData(store.picture(store.active()[-1].id))
            assert second==saved
            sc._get_rect,sc._attribute=old_rect,old_attr
            print("PASS accept at 1.001 seconds and identical pixels with negative monitor coordinates.")

            # Invalid foreground classes, the application itself, and minimized targets.
            native_class,native_iconic=sc._get_class,sc._iconic
            count=len(store.active())
            for name in ("Progman","WorkerW","Shell_TrayWnd","Shell_SecondaryTrayWnd"):
                sc._get_class=lambda h,b,n,name=name:setattr(b,"value",name) or len(name)
                clock[0]+=2;trigger()
                assert not ctl.capturing and len(store.active())==count
            sc._get_class=native_class
            sc._iconic=lambda h:True
            clock[0]+=2;trigger()
            assert not ctl.capturing and len(store.active())==count
            sc._iconic=native_iconic
            sc._get_foreground=lambda:int(board.winId())
            clock[0]+=2;trigger()
            assert not ctl.capturing and len(store.active())==count
            sc._get_foreground=lambda:hwnd
            print("PASS ignore desktop, taskbars, self and minimized foreground without inserting records.")

            print_window=sc._print_window
            sc._print_window=lambda h,d,f:False
            clock[0]+=2;trigger()
            wait(lambda:not ctl.capturing)
            assert len(store.active())==count and ctl.tray.icon().cacheKey()==ctl.icons["failure"].cacheKey()
            wait(lambda:ctl.tray.icon().cacheKey()==ctl.icons["normal"].cacheKey())
            sc._print_window=print_window
            assert not warnings
            print("PASS capture failure => cross, 1500 ms reset, no result balloon and no added record.")
        finally:
            gate.set()
            ctl.close()
            fixture.close()

        # New configuration is read on restart, independent of the old SQLite shortcut row.
        config.write_text(json.dumps({"hotkey_keep_waiting":"Ctrl+Shift+F13","hotkey_mark_replied":"Ctrl+Shift+F14","hotkey_capture":"Ctrl+Shift+F23","hotkey_toggle":"Ctrl+Alt+F20"}),"utf-8")
        store=main.Store(folder/"test.db")
        second_ctl=main.Controller(app,store,folder)
        assert second_ctl.keys==("Ctrl+Alt+F20","Ctrl+Shift+F23","Ctrl+Shift+F13","Ctrl+Shift+F14") and len(second_ctl.hotkey.live)==4
        second_ctl.close()
        config.write_text(json.dumps({"hotkey_keep_waiting":"Ctrl+Shift+F13","hotkey_mark_replied":"Ctrl+Shift+F14","hotkey_capture":"Ctrl+Shift+F23","hotkey_toggle":"Ctrl+Alt+F20"}),"utf-8")
        assert sc._bind(sc.user,"RegisterHotKey",W.BOOL,W.HWND,C.c_int,W.UINT,W.UINT)(None,77,0x4006,0x86)
        try:
            store=main.Store(folder/"test.db")
            conflicted=main.Controller(app,store,folder)
            app.processEvents();app.processEvents()
            assert len(conflicted.hotkey.live)==3 and len(warnings)==1,warnings
            conflicted.toggle();app.processEvents();assert conflicted.board.isVisible()
            conflicted.close()
        finally:
            sc._bind(sc.user,"UnregisterHotKey",W.BOOL,W.HWND,C.c_int)(None,77)
        print("PASS config reload overrides retired SQLite keys; occupied capture key warns once, toggle and tray board still operate.")
        fresh=folder/"fresh"
        fresh.mkdir()
        keys,error=main.load_keys(fresh)
        assert not error and keys==("Ctrl+Alt+Space","Ctrl+Alt+S","Ctrl+Alt+W","Ctrl+Alt+D")
        assert json.loads((fresh/"config.json").read_text("utf-8"))=={
            "hotkey_capture":"Ctrl+Alt+S","hotkey_toggle":"Ctrl+Alt+Space",
            "hotkey_keep_waiting":"Ctrl+Alt+W","hotkey_mark_replied":"Ctrl+Alt+D"}
        (fresh/"config.json").write_text("{broken","utf-8")
        assert main.load_keys(fresh)[0]==keys and main.load_keys(fresh)[1]
        native=main.GlobalHotkey(app)
        _,failed=native.configure(("F12","Ctrl+Shift+F24"))
        assert len(failed)==1 and native.live[native.ID+1][2]=="capture"
        native.close()
        print("PASS default config creation, invalid JSON fallback and independent registration with an invalid toggle key.")

        store=main.Store(folder/"dates.db")
        for days in (0,2,3,6,7,14,15):
            store.add(str(days),created_at=(datetime.now()-timedelta(days=days)).timestamp())
        store.archive_old()
        assert [c.who for c in store.active()]==["14","7","6","3","2","0"]
        assert [c.color() for c in store.active()]==["red","red","yellow","yellow","normal","normal"]
        assert [c.who for c in store.archived()]==["15"]
        store.close()
        print("PASS date regression: oldest first, yellow at day 3, red at day 7, day 14 active, day 15 archived.")
    print("FINAL CAPTURE REGRESSION PASSED")

try:
    run()
except BaseException:
    traceback.print_exc()
    sys.exit(1)
