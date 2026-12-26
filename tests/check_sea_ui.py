"""Sea visual controls through the existing controller and Qt input entry points."""
from pathlib import Path
from datetime import datetime,timedelta
from contextlib import ExitStack
from unittest.mock import patch
import json,re,sys,tempfile,time
source=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parent.parent
sys.path.insert(0,str(source))
log=Path(sys.argv[2]) if len(sys.argv)>2 else Path(__file__).with_suffix(".log")
sys.stdout=sys.stderr=log.open("w",encoding="utf-8",buffering=1)
from PySide6.QtCore import QEvent,QMimeData,QPoint,QTimer,Qt
from PySide6.QtGui import QColor,QImage,QPainter
from PySide6.QtWidgets import QApplication,QPushButton
from PySide6.QtTest import QTest
import main
from isolated_reply_backend import isolate_notifications
isolate_notifications(main)
from waitingfor import board as ui
from waitingfor.capture import png,thumbnail

app=QApplication([])
app.setQuitOnLastWindowClosed(False)
main.chinese_available=lambda:False
main.tray_warning=lambda message:None
with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp,ExitStack() as cleanup:
    folder=Path(tmp)
    (folder/"config.json").write_text(json.dumps({"hotkey_keep_waiting":"Ctrl+Shift+F13","hotkey_mark_replied":"Ctrl+Shift+F14","hotkey_toggle":"Ctrl+Alt+F16","hotkey_capture":"Ctrl+Shift+F15"}),"utf-8")
    store=main.Store(folder/"test.db")
    ctl=main.Controller(app,store,folder)
    cleanup.callback(ctl.close)
    board=ctl.board
    image=QImage(900,600,QImage.Format_RGB32)
    image.fill(QColor("#d7e9f4"))
    key=store.add("张老师","确认选题",thumbnail=thumbnail(image),picture=png(image))
    ctl.refresh();ctl.toggle();app.processEvents()
    assert board.windowFlags()&Qt.FramelessWindowHint
    assert board.testAttribute(Qt.WA_TranslucentBackground)
    assert board.panel.objectName()=="mainPanel"
    assert board._rows[key].anchor.width()==46
    assert board._rows[key].photo.size().width()==34
    assert board._rows[key].title.width()>80 and board._rows[key].source.width()>80
    assert board._rows[key].title.text()=="张老师"
    assert set(re.findall(r"font-weight:\s*(\d+)",ui._STYLE))=={"400","500","600"}
    handle=board.windowHandle()
    grip=board.findChild(ui._Grip)
    with patch.object(handle,"startSystemMove",return_value=True) as moved:
        QTest.mouseClick(grip,Qt.LeftButton)
        QTest.mouseClick(board._rows[key].anchor,Qt.LeftButton)
        assert moved.call_count==2,moved.call_count
        QTest.mouseClick(board.input,Qt.LeftButton)
        assert moved.call_count==2
    print("PASS frameless/translucent Sea panel, fixed day/photo anchors, visible who/what, font weights, grip and blank-area drag dispatch.")

    board.key_button.click();app.processEvents()
    assert board.key_panel.isVisible()
    assert [f.keySequence().toString() for f in board.edits]==["Ctrl+Alt+F16","Ctrl+Shift+F15","Ctrl+Shift+F13","Ctrl+Shift+F14"]
    done=next(b for b in board.key_panel.findChildren(QPushButton) if b.text()=="完成")
    done.click();app.processEvents()
    assert not board.key_panel.isVisible()
    board.key_button.click();board.key_button.click()
    assert not board.key_panel.isVisible()
    print("PASS inline key drawer opens, completes and cancels through the original controller signals.")

    board.input.setText("店家 补发单号")
    QTest.keyClick(board.input,Qt.Key_Return)
    assert (store.active()[-1].who,store.active()[-1].what)==("店家","补发单号")
    unnamed=store.add(what="屏幕截图")
    ctl.refresh()
    app.processEvents()
    row=board._rows[unnamed]
    assert row.entry.isVisible() and row.ocr_badge.isVisible()
    row.entry.insert("同学")
    QTest.keyClick(row.entry,Qt.Key_Return)
    assert store.active()[-1].who=="同学" and row.entry.isHidden() and row.ocr_badge.isHidden()
    QTest.mouseDClick(row.title,Qt.LeftButton)
    assert row.entry.isVisible()
    row.entry.setText("同学 文件确认")
    QTest.keyClick(row.entry,Qt.Key_Return)
    assert store.active()[-1].what=="文件确认"
    print("PASS input Return creates records, OCR-empty inline name confirms, and double-click editing retains existing name/subject round-trip.")

    clipboard=QApplication.clipboard()
    clipboard.setImage(image)
    board.input.setFocus()
    before=len(store.active())
    QTest.keyClick(board.input,Qt.Key_V,Qt.ControlModifier)
    deadline=time.monotonic()+5
    while len(store.active())==before and time.monotonic()<deadline:
        app.processEvents();time.sleep(.01)
    assert len(store.active())==before+1
    ctl.images.waitForDone();app.processEvents()
    pasted=store.active()[-1]
    assert store.picture(pasted.id)
    photo=board._rows[pasted.id].photo
    board.active_scroll.ensureWidgetVisible(photo);app.processEvents()
    QTest.mouseClick(photo,Qt.LeftButton);app.processEvents()
    assert photo.preview is not None and photo.preview.isVisible()
    assert photo.preview.widget().pixmap().size()==image.size()
    QTest.mouseClick(photo,Qt.LeftButton);app.processEvents()
    assert photo.preview is None
    photo.open_preview();app.processEvents()
    board.hide();app.processEvents()
    assert photo.preview is None and not photo.delay.isActive() and not photo.dismiss.isActive()
    ctl.toggle();app.processEvents()
    print("PASS Ctrl+V picture capture, click-to-preview original, second-click close and hide-time preview/timer cleanup.")

    row=board._rows[key]
    before=len(store.active())
    row.findChild(QPushButton,"reply").click()
    assert len(store.active())==before-1 and store.archived()[0].id==key
    assert board.waiting_count.text()==f"· {len(store.active())} 待回"
    board.drawer.click();app.processEvents()
    assert board.archive_scroll.isVisible() and "· 1" in board.drawer.text()
    board.drawer.click()
    assert not board.archive_scroll.isVisible()
    print("PASS one-click archive, active/closed counts and folded archive drawer.")

    wave=ui._WaveScale()
    wave.setAttribute(Qt.WA_TranslucentBackground)
    original=QPainter.drawRoundedRect
    for days,state in ((0,"normal"),(2,"normal"),(3,"yellow"),(6,"yellow"),(7,"red"),(14,"red"),(15,"red")):
        wave.set_days(days,state)
        calls=[]
        def draw(painter,rectangle,*args):
            calls.append((rectangle.x(),rectangle.height(),painter.brush().color().alpha(),painter.brush().color().name()))
            return original(painter,rectangle,*args)
        with patch.object(QPainter,"drawRoundedRect",draw):
            wave.grab()
        assert len(calls)==14,calls
        head=max(1,min(14,days if days>0 else 1))
        assert [int(call[0]) for call in calls]==list(range(0,98,7))
        assert calls[head-1][1:]==(11,255,ui._COLORS[state].lower())
        for index in range(head,14):
            assert calls[index][1]==(6 if index+1 in (3,7) else 4)
        assert not wave.findChildren(QTimer)
    assert not grip.findChildren(QTimer)
    wave.close()
    print("PASS exactly 14 static wave ticks, 4-pixel gaps, 0/3/7/14/15-day heads, threshold markers and zero animation timers.")
    board.hide()
print("SEA UI PASSED")
