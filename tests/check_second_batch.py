"""Isolated Qt checks for candidates, offline input, clear races and local logs."""
from pathlib import Path
import base64
import json
import re
import sqlite3
import sys
import tempfile
import threading
import time
import traceback
from types import SimpleNamespace
from contextlib import ExitStack
from unittest.mock import patch

source=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parent.parent
sys.path.insert(0,str(source))
log_path=Path(sys.argv[2]) if len(sys.argv)>2 else Path(__file__).with_suffix(".log")
sys.stdout=sys.stderr=log_path.open("w",encoding="utf-8",buffering=1)
from PySide6.QtCore import QMimeData,QUrl
from PySide6.QtGui import QColor,QFont,QImage,QPainter
from PySide6.QtWidgets import QApplication,QMessageBox
import main
from isolated_reply_backend import isolate_notifications
isolate_notifications(main)
from waitingfor import capture,recognition
app=QApplication([])
app.setQuitOnLastWindowClosed(False)
messages=[]
cleanup=None
main.tray_warning=messages.append
main.QMessageBox.question=lambda *args:QMessageBox.Yes

def wait(predicate):
    deadline=time.monotonic()+15
    while not predicate():
        assert time.monotonic()<deadline,"timed out"
        app.processEvents()
        time.sleep(.005)

def controller(folder, available=True):
    folder.mkdir(exist_ok=True)
    (folder/"config.json").write_text(json.dumps({"hotkey_keep_waiting":"Ctrl+Shift+F13","hotkey_mark_replied":"Ctrl+Shift+F14","hotkey_toggle":"Ctrl+Alt+F16","hotkey_capture":"Ctrl+Shift+F15"}),"utf-8")
    if available is None:
        main.chinese_available=recognition.chinese_available
    else:
        main.chinese_available=lambda:available
    ctl=main.Controller(app,main.Store(folder/"waitingfor.sqlite3"),folder)
    if cleanup is not None:
        cleanup.callback(close,ctl)
    wait(lambda:ctl.ocr_available is not None)
    return ctl

def close(ctl):
    if ctl.closing:
        return
    ctl.board.hide()
    ctl.close()
    app.processEvents()

def image(color="white"):
    result=QImage(1000,400,QImage.Format_RGB32)
    result.fill(QColor(color))
    return result

def run():
    global cleanup
    with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp, ExitStack() as cleanup:
        root=Path(tmp)
        ctl=controller(root/"candidate",None)
        assert ctl.ocr_available, "Chinese OCR is unavailable on this test machine"
        assert [action.text() for action in ctl.menu.actions()]==["打开数据文件夹","清空所有截图与记录","退出"]
        with patch.object(main.QDesktopServices,"openUrl",return_value=True) as opened:
            ctl.menu.actions()[0].trigger()
            assert Path(opened.call_args.args[0].toLocalFile())==root/"candidate"
        board=ctl.board
        im=image()
        p=QPainter(im)
        f=QFont("Microsoft YaHei UI");f.setPixelSize(36)
        p.setFont(f);p.setPen(QColor("black"))
        p.drawText(40,100,"联系人：张老师")
        p.drawText(40,220,"等待事项：确认文件内容")
        p.end()
        board.summon();app.processEvents()
        ctl.save_screen(ctl.epoch,time.time(),"示例聊天",im,capture.thumbnail(im),capture.png(im))
        wait(lambda:bool(ctl.store.active()[0].candidate))
        card=ctl.store.active()[0]
        row=board._rows[card.id]
        assert card.who=="" and card.candidate=="张老师" and card.source_text=="" and card.what=="屏幕截图"
        assert row.entry.isVisible() and row.entry.text()=="张老师"
        row.commit()
        assert ctl.store.active()[0].who=="张老师" and ctl.store.active()[0].candidate==""
        other=ctl.store.add(what="屏幕截图",picture=capture.png(im))
        ctl.refresh()
        row=board._rows[other]
        row.entry.insert("手动输入")
        assert row.entry.isModified()
        ctl.finish_ocr(ctl.epoch,other,"迟到的候选")
        assert row.entry.text()=="手动输入"
        row.commit()
        assert ctl.store.active()[-1].who=="手动输入"
        ctl.finish_ocr(ctl.epoch,other,"再迟到")
        assert ctl.store.active()[-1].who=="手动输入"
        print("PASS real zh-Hans-CN OCR pre-fills only a candidate; Enter confirms; late candidates preserve typed and confirmed names.")
        close(ctl)

        before=len(messages)
        for index in range(2):
            ctl=controller(root/"missing",False)
            calls=[]
            main.read_lines=lambda im:calls.append(1) or []
            ctl.save_screen(ctl.epoch,time.time(),"",im,capture.thumbnail(im),capture.png(im))
            ctl.images.waitForDone();app.processEvents()
            assert ctl.store.active()[-1].who=="" and ctl.store.picture(ctl.store.active()[-1].id)
            ctl.toggle();app.processEvents()
            assert ctl.board._rows[ctl.store.active()[-1].id].entry.isVisible() and not calls
            ctl.ocr_status(False)
            close(ctl)
        assert len(messages)==before+1,messages
        diagnostics=(root/"missing"/"app.log").read_text("utf-8").splitlines()
        assert sum(line.endswith(",Chinese OCR unavailable") for line in diagnostics)==2
        with patch.dict(sys.modules, {"winrt.windows.media.ocr":None}):
            assert not recognition.chinese_available()
        print("PASS missing WinRT OCR import is handled without an exception.")
        print("PASS missing Chinese OCR: two starts, one lifetime balloon, one diagnostic line per start, saved images and manual entry continue.")
        main.read_lines=recognition.read_lines

        # Clear records, archived images, backups and loose screenshots; keep event history.
        ctl=controller(root/"clear")
        store=ctl.store
        one=store.add("姓名","SECRET_SCREENSHOT_CONTENT",picture=capture.png(im))
        store.finish(one);store.finish(one)
        store.add("另一个",picture=capture.png(im))
        assert store.notice_once("test_notice")
        backup=root/"clear"/"waitingfor-old.sqlite3"
        dest=sqlite3.connect(backup);store.db.backup(dest);dest.close()
        loose=root/"clear"/"old.png";loose.write_bytes(capture.png(im))
        events=store.events.read_bytes()
        assert [line.split(",")[-1] for line in events.decode().splitlines()]==["add","done","add"]
        config=(root/"clear"/"config.json").read_bytes()
        old_epoch=ctl.epoch
        main.QMessageBox.question=lambda *args:QMessageBox.No
        ctl.menu.actions()[1].trigger()
        assert ctl.epoch==old_epoch and store.active() and backup.exists()
        main.QMessageBox.question=lambda *args:QMessageBox.Yes
        ctl.menu.actions()[1].trigger()
        assert not store.active() and not store.archived() and not backup.exists() and not loose.exists()
        assert store.events.read_bytes()==events and (root/"clear"/"config.json").read_bytes()==config
        assert not store.notice_once("test_notice")
        assert b"SECRET_SCREENSHOT_CONTENT" not in store.path.read_bytes()
        for line in events.decode().splitlines():
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2},(?:add|done)",line),line
        print("PASS clear confirmation/cancel, active+archived+backup+loose images removed, database compacted, events/config/notice state preserved.")
        close(ctl)

        # An OCR task completes after clearing; SQLite reuses the old row ID.
        ctl=controller(root/"ocr_race")
        gate=threading.Event();entered=threading.Event()
        def slow_lines(im):
            entered.set();assert gate.wait(10)
            return [recognition.Line("联系人：旧对象",.3,.1)]
        main.read_lines=slow_lines
        ctl.save_screen(ctl.epoch,time.time(),"",im,capture.thumbnail(im),capture.png(im))
        wait(entered.is_set)
        old_id=ctl.store.active()[0].id
        ctl.clear_records()
        new_id=ctl.store.add(what="新的",picture=b"new image")
        assert old_id==new_id
        gate.set();ctl.images.waitForDone();app.processEvents()
        assert ctl.store.active()[0].candidate=="" and ctl.store.picture(new_id)==b"new image"
        close(ctl)

        ctl=controller(root/"picture_race")
        gate=threading.Event();entered=threading.Event()
        def slow_image(item):
            entered.set();assert gate.wait(10);return im
        original_read=main.read_image
        main.read_image=slow_image
        ctl.capture(capture.Capture(image=b"test"))
        wait(entered.is_set)
        ctl.clear_records()
        ctl.store.add("新卡",picture=b"keep me",thumbnail=b"keep thumb")
        gate.set();ctl.images.waitForDone();app.processEvents()
        assert ctl.store.picture(1)==b"keep me" and ctl.store.active()[0].thumbnail==b"keep thumb"
        main.read_image=original_read
        close(ctl)

        ctl=controller(root/"capture_race")
        gate=threading.Event();entered=threading.Event()
        original_capture,original_foreground=main.grab_window,main.foreground
        def slow_capture(target):
            entered.set();assert gate.wait(10);return im
        main.grab_window=slow_capture
        main.foreground=lambda:SimpleNamespace(title="")
        ctl.capture_screen();wait(entered.is_set)
        ctl.clear_records()
        gate.set();ctl.captures.waitForDone();app.processEvents()
        assert not ctl.store.active()
        main.grab_window,main.foreground=original_capture,original_foreground
        main.read_lines=recognition.read_lines
        close(ctl)
        print("PASS stale OCR, picture and pending capture results discarded after clear, including reused SQLite IDs.")

        with patch("socket.create_connection",side_effect=AssertionError("network forbidden")), patch(
                "urllib.request.urlopen",side_effect=AssertionError("network forbidden")):
            mime=QMimeData();mime.setUrls([QUrl("https://example.invalid/private.png")])
            remote=capture.read_mime(mime)
            assert len(remote)==1 and not remote[0].is_image and remote[0].text.endswith("private.png")
            mime=QMimeData();mime.setHtml('<img src="https://example.invalid/only-url.png">')
            assert not capture.read_mime(mime)[0].is_image
            raw=capture.png(im)
            item=capture.Capture(image_url="data:image/png;base64,"+base64.b64encode(raw).decode())
            assert capture.read_image(item)==im
            try:
                capture.read_image(capture.Capture(image_url="https://example.invalid/private.png"))
                raise AssertionError("remote image must be rejected")
            except ValueError:
                pass
        print("PASS remote URLs stay text; embedded images decode locally with network calls forbidden.")

        path=root/"migration"/"waitingfor.sqlite3"
        path.parent.mkdir()
        previous=sqlite3.connect(path)
        previous.executescript("""
            CREATE TABLE cards(id INTEGER PRIMARY KEY, who TEXT, what TEXT, source_text TEXT,
                               created_at REAL, closed_on TEXT, thumbnail BLOB, picture BLOB);
            CREATE TABLE shortcuts(id INTEGER PRIMARY KEY, open_key TEXT, shot_key TEXT);
            PRAGMA user_version=1;
        """)
        from datetime import datetime,date
        previous.execute("INSERT INTO cards VALUES(1,?,?,?,?,?,?,?)",
                         ("旧名","旧事项","旧原文",datetime.now().timestamp(),date.today().isoformat(),b"thumb",b"full"))
        previous.execute("INSERT INTO shortcuts VALUES(1,'F2','F1')")
        previous.commit();previous.close()
        migrated=main.Store(path)
        card=migrated.archived()[0]
        assert (card.who,card.what,card.source_text,card.thumbnail,migrated.picture(card.id))==("旧名","旧事项","旧原文",b"thumb",b"full")
        assert card.candidate=="" and migrated.db.execute("pragma integrity_check").fetchone()==("ok",)
        assert not migrated.db.execute("select name from sqlite_master where name='shortcuts'").fetchall()
        migrated.close()
        print("PASS existing database upgrade preserves records, original images and archives while retiring SQLite shortcut settings.")
    print("SECOND BATCH PASSED")

try:
    run()
except BaseException:
    traceback.print_exc()
    sys.exit(1)
