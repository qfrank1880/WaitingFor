"""Exercise the existing key panel, live registrations, config commit and rollback."""
from pathlib import Path
import ctypes as C
from ctypes import wintypes as W
import json
import sys
import tempfile
log_path=Path(sys.argv[2]) if len(sys.argv)>2 else Path(__file__).with_suffix(".log")
sys.stdout=sys.stderr=log_path.open("w",encoding="utf-8",buffering=1)
source=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parent.parent
sys.path.insert(0,str(source))
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication,QPushButton
from PySide6.QtTest import QTest
import main
from isolated_reply_backend import isolate_notifications
isolate_notifications(main)

app=QApplication([])
app.setQuitOnLastWindowClosed(False)
with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
    folder=Path(tmp)
    path=folder/"config.json"
    path.write_text(json.dumps({"hotkey_keep_waiting":"Ctrl+Shift+F13","hotkey_mark_replied":"Ctrl+Shift+F14","hotkey_toggle":"Ctrl+Alt+F21","hotkey_capture":"Ctrl+Shift+F22"}),"utf-8")
    store=main.Store(folder/"test.db")
    ctl=main.Controller(app,store,folder)
    board=ctl.board
    try:
        ctl.toggle();app.processEvents()
        assert board.key_button.isVisible()
        board.key_button.click();app.processEvents()
        assert board.key_panel.isVisible()
        field=board.edits[1]
        field.setFocus();app.processEvents()
        calls=[]
        capture=ctl.capture_screen
        ctl.capture_screen=lambda:calls.append(1)
        mods,vk,_=ctl.hotkey.live[ctl.hotkey.ID+1]
        api=C.WinDLL("user32",use_last_error=True)
        api.PostThreadMessageW.argtypes=[W.DWORD,W.UINT,W.WPARAM,W.LPARAM]
        assert api.PostThreadMessageW(C.windll.kernel32.GetCurrentThreadId(),0x312,ctl.hotkey.ID+1,mods|(vk<<16))
        app.processEvents()
        assert not calls and field.keySequence()==QKeySequence("Ctrl+Shift+F22")
        ctl.capture_screen=capture
        board.edits[0].setFocus()
        QTest.keyClick(board.edits[0],Qt.Key_F20,Qt.ControlModifier|Qt.AltModifier)
        board.edits[1].setFocus()
        QTest.keyClick(board.edits[1],Qt.Key_F19,Qt.ControlModifier|Qt.ShiftModifier)
        save=next(b for b in board.key_panel.findChildren(QPushButton) if b.text() in ("保存","完成"))
        save.click();app.processEvents()
        keys=("Ctrl+Alt+F20","Ctrl+Shift+F19","Ctrl+Shift+F13","Ctrl+Shift+F14")
        assert ctl.keys==keys and not board.key_panel.isVisible()
        assert main.load_keys(folder)==(keys,"")
        assert len(ctl.hotkey.live)==4
        original=path.read_bytes()
        original_live=dict(ctl.hotkey.live)
        print("PASS key panel visible, native hotkey records without triggering capture, new combos recorded and atomically saved, live bindings replaced.")

        board.key_button.click()
        register=api.RegisterHotKey
        register.argtypes=[W.HWND,C.c_int,W.UINT,W.UINT]
        unregister=api.UnregisterHotKey
        unregister.argtypes=[W.HWND,C.c_int]
        assert register(None,78,0x4006,0x86)
        try:
            board.edits[0].setKeySequence(QKeySequence("Ctrl+Alt+F18"))
            board.edits[1].setKeySequence(QKeySequence("Ctrl+Shift+F23"))
            save.click();app.processEvents()
            assert board.key_error.isVisible() and ctl.keys==keys
            assert ctl.hotkey.live==original_live and path.read_bytes()==original
        finally:
            unregister(None,78)
        print("PASS occupied new combo leaves previous native keys and config intact, with an inline error.")

        board.edits[0].setKeySequence(QKeySequence("F12"))
        save.click();app.processEvents()
        assert ctl.hotkey.live==original_live and path.read_bytes()==original
        board.edits[0].setKeySequence(QKeySequence("Ctrl+Alt+F18"))
        board.edits[1].setKeySequence(QKeySequence("Ctrl+Shift+F17"))
        path.unlink()
        path.mkdir()
        save.click();app.processEvents()
        assert board.key_error.isVisible() and ctl.keys==keys and ctl.hotkey.live==original_live
        path.rmdir()
        path.write_bytes(original)
        QTest.keyClick(board.edits[0],Qt.Key_Escape)
        assert not board.isVisible() and ctl.hotkey.live==original_live
        print("PASS invalid combo and file-write failure restore old bindings; Esc closes the panel without losing hotkeys.")
    finally:
        ctl.close()
    reopened=main.Controller(app,main.Store(folder/"test.db"),folder)
    assert reopened.keys==keys and len(reopened.hotkey.live)==4
    reopened.close()
    print("PASS restart reloads four shortcuts from config.json.")
