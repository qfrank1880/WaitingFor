"""Qt reply-strip tests on a private desktop; no native notification reads."""
import ctypes as C
from ctypes import wintypes as W
from contextlib import ExitStack
from pathlib import Path
import json
import sys
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

source=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
sys.path.insert(0,str(source))
log=Path(sys.argv[2]) if len(sys.argv)>2 else Path(__file__).with_suffix(".log")
sys.stdout=sys.stderr=log.open("w",encoding="utf-8",buffering=1)
sys.argv=[sys.argv[0]]
from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QMessageBox, QVBoxLayout, QWidget
import main
from isolated_reply_backend import isolate_origins
from waitingfor.board import ReplyNotice
from waitingfor.reply_watch import ReplyWatch

app=QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)


def wait_for(predicate, timeout=3):
    end=time.perf_counter()+timeout
    while time.perf_counter()<end:
        app.processEvents()
        if predicate(): return
        time.sleep(.005)
    raise AssertionError("Condition timed out")


class ReplyNoticeTests(unittest.TestCase):
    def fixture(self,folder,stack):
        class Denied:
            def get_access_status(self): return 2
        isolate_origins(main)
        stack.enter_context(patch.object(main,"ReplyWatch",lambda path,parent:
            ReplyWatch(path,parent,backend_factory=lambda:(Denied(),1,0,1))))
        stack.enter_context(patch.object(main,"chinese_available",lambda:True))
        shell=stack.enter_context(patch.object(main,"tray_warning",return_value=True))
        (folder/"config.json").write_text(json.dumps({"hotkey_toggle":"Ctrl+Alt+F20","hotkey_capture":"Ctrl+Shift+F19"}),"utf-8")
        ctl=main.Controller(app,main.Store(folder/"test.db"),folder)
        stack.callback(ctl.close)
        ctl.images.waitForDone();app.processEvents()
        shell.reset_mock()
        ctl.store.add("Alice","item")
        ctl.refresh()
        return ctl,shell

    def test_received_signal_shows_immediately_without_shell_or_archive_or_log_content(self):
        with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
            ctl,shell=self.fixture(Path(tmp),stack)
            events=ctl.store.events.read_bytes()
            started=time.perf_counter()
            ctl.reply_watch.received.emit(ctl.epoch,time.time()+1,("Alice",))
            app.processEvents()  # One queued delivery; no timeout/capsule dispatch delay.
            self.assertTrue(ctl.reply_notice.isVisible())
            self.assertEqual(ctl.reply_notice.caption.text(),"「Alice」可能有新回复\n点击查看看板")
            self.assertTrue(ctl.reply_notice.expiry.isActive())
            self.assertFalse(ctl.board.isVisible())
            shell.assert_not_called()
            self.assertEqual(len(ctl.store.active()),1)
            self.assertEqual(ctl.store.archived(),[])
            self.assertEqual(ctl.store.events.read_bytes(),events)
            print("NOTICE_DISPATCH_SECONDS",time.perf_counter()-started)

    def test_show_and_update_preserve_qt_keyboard_focus_and_native_foreground(self):
        target=QWidget();layout=QVBoxLayout(target);field=QLineEdit();layout.addWidget(field)
        notice=ReplyNotice()
        try:
            target.show();target.activateWindow();app.processEvents()
            QApplication.setActiveWindow(target);field.setFocus();app.processEvents()
            self.assertIs(QApplication.focusWidget(),field)
            user=C.WinDLL("user32")
            user.GetForegroundWindow.restype=W.HWND
            before=user.GetForegroundWindow()
            cursor=QCursor.pos()
            notice.show_message("「Alice」可能有新回复\n点击查看看板");app.processEvents()
            self.assertTrue(notice.testAttribute(Qt.WA_ShowWithoutActivating))
            flags=notice.windowFlags()
            for flag in (Qt.Tool,Qt.FramelessWindowHint,Qt.WindowStaysOnTopHint,Qt.WindowDoesNotAcceptFocus):
                self.assertTrue(flags & flag)
            self.assertEqual(notice.focusPolicy(),Qt.NoFocus)
            self.assertIs(QApplication.focusWidget(),field)
            self.assertIs(QApplication.activeWindow(),target)
            self.assertEqual(user.GetForegroundWindow(),before)
            self.assertEqual(QCursor.pos(),cursor)
            notice.show_message("「Bob」可能有新回复\n点击查看看板");app.processEvents()
            self.assertIs(QApplication.focusWidget(),field)
            self.assertEqual(user.GetForegroundWindow(),before)
        finally:
            notice.close();target.close()

    def test_position_uses_primary_available_geometry_and_plain_text(self):
        notice=ReplyNotice()
        try:
            text="「<b>Alice</b>」可能有新回复\n点击查看看板"
            notice.show_message(text);app.processEvents()
            area=QApplication.primaryScreen().availableGeometry()
            self.assertEqual(notice.geometry().right(),area.right()-16)
            self.assertEqual(notice.geometry().bottom(),area.bottom()-16)
            self.assertTrue(area.contains(notice.geometry()))
            self.assertEqual(notice.caption.textFormat(),Qt.PlainText)
            self.assertEqual(notice.caption.text(),text)
            notice.show_message("「示例对象」可能有新回复\n点击查看看板")
            app.processEvents()
            self.assertTrue(notice.grab().save(str(Path(__file__).with_name("即时轻浮条-预览.png"))))
        finally: notice.close()

    def test_click_hides_and_stops_timer_before_summon(self):
        with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
            ctl,shell=self.fixture(Path(tmp),stack)
            ctl.reply_received(ctl.epoch,time.time()+1,("Alice",))
            original=ctl.summon
            def summon():
                self.assertFalse(ctl.reply_notice.isVisible())
                self.assertFalse(ctl.reply_notice.expiry.isActive())
                original()
            with patch.object(ctl,"summon",side_effect=summon) as called:
                QTest.mouseClick(ctl.reply_notice,Qt.LeftButton,pos=ctl.reply_notice.rect().center())
                called.assert_called_once()
            self.assertTrue(ctl.board.isVisible())
            shell.assert_not_called()

    def test_real_five_second_auto_hide_stops_timer(self):
        notice=ReplyNotice()
        try:
            started=time.perf_counter()
            notice.show_message("「Alice」可能有新回复\n点击查看看板")
            self.assertEqual(notice.expiry.interval(),5000)
            self.assertTrue(notice.expiry.isSingleShot())
            QTest.qWait(4700)
            self.assertTrue(notice.isVisible())
            wait_for(lambda:not notice.isVisible(),timeout=2)
            elapsed=time.perf_counter()-started
            self.assertGreaterEqual(elapsed,4.95)
            self.assertLess(elapsed,6.5)
            self.assertFalse(notice.expiry.isActive())
            print("NOTICE_AUTO_HIDE_SECONDS",elapsed)
        finally: notice.close()

    def test_new_reply_replaces_content_and_restarts_full_five_seconds(self):
        notice=ReplyNotice()
        try:
            notice.show_message("Alice")
            QTest.qWait(350)
            self.assertLess(notice.expiry.remainingTime(),4800)
            notice.show_message("Bob")
            self.assertTrue(notice.isVisible())
            self.assertEqual(notice.caption.text(),"Bob")
            self.assertGreaterEqual(notice.expiry.remainingTime(),4800)
            notice.hide()
            self.assertFalse(notice.expiry.isActive())
        finally: notice.close()

    def test_confirmed_clear_hides_and_invalidates_queued_reply_cancel_preserves_notice(self):
        with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
            ctl,shell=self.fixture(Path(tmp),stack)
            ctl.reply_received(ctl.epoch,time.time()+1,("Alice",))
            with patch.object(QMessageBox,"question",return_value=QMessageBox.No):ctl.clear_records()
            self.assertTrue(ctl.reply_notice.isVisible())
            self.assertTrue(ctl.reply_notice.expiry.isActive())
            old=ctl.epoch
            with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):ctl.clear_records()
            self.assertFalse(ctl.reply_notice.isVisible())
            self.assertFalse(ctl.reply_notice.expiry.isActive())
            ctl.store.add("Alice","new record")
            ctl.reply_watch.received.emit(old,time.time()+1,("Alice",));app.processEvents()
            self.assertFalse(ctl.reply_notice.isVisible())
            shell.assert_not_called()

    def test_close_hides_stops_timer_and_ignores_already_queued_reply(self):
        with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
            ctl,shell=self.fixture(Path(tmp),stack)
            ctl.reply_received(ctl.epoch,time.time()+1,("Alice",))
            ctl.reply_watch.received.emit(ctl.epoch,time.time()+1,("Alice",))
            ctl.close();app.processEvents()
            self.assertFalse(ctl.reply_notice.isVisible())
            self.assertFalse(ctl.reply_notice.expiry.isActive())
            shell.assert_not_called()

    def test_warnings_still_use_shell_and_do_not_open_board_or_disable_notice_click(self):
        with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
            ctl,shell=self.fixture(Path(tmp),stack)
            ctl.reply_received(ctl.epoch,time.time()+1,("Alice",))
            ctl.show_warning("未找到对应窗口")
            shell.assert_called_once_with("未找到对应窗口")
            self.assertTrue(ctl.reply_notice.isVisible())
            with patch.object(ctl,"summon") as opened:
                ctl.tray.messageClicked.emit();opened.assert_not_called()
                QTest.mouseClick(ctl.reply_notice,Qt.LeftButton);opened.assert_called_once()


if __name__=="__main__":
    unittest.main(verbosity=2)
