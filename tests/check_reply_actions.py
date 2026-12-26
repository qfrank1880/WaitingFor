"""Pending reply disposition on a private desktop, synthetic senders and temp SQLite."""
import ctypes as C
from ctypes import wintypes as W
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sys
import tempfile
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import MagicMock, call, patch

source = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
sys.path.insert(0, str(source))
log = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).with_suffix(".log")
sys.stdout = sys.stderr = log.open("w", encoding="utf-8", buffering=1)
sys.argv = [sys.argv[0]]
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QKeySequence
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton
from PySide6.QtTest import QTest
import main
from isolated_reply_backend import isolate_notifications
from waitingfor.reply_watch import NotificationGate, ReplyMatcher
from waitingfor.window_source import Source

app = QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)
isolate_notifications(main)


def toast(ident, stamp, body):
    elements = [NS(text="Alice"), NS(text=body)]
    return NS(id=ident, creation_time=datetime.fromtimestamp(stamp, timezone.utc),
              app_info=NS(app_user_model_id="QQ", display_info=NS(display_name="QQ")),
              notification=NS(visual=NS(get_binding=lambda kind: NS(get_text_elements=lambda: elements))))


class ReplyActionTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.folder = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(patch.object(main, "chinese_available", return_value=True))
        self.shell = self.stack.enter_context(patch.object(main, "tray_warning", return_value=True))
        # A separate desktop still shares global keys with the installed messenger.
        config = {"hotkey_toggle": "Ctrl+Alt+F20", "hotkey_capture": "Ctrl+Shift+F19",
                  "hotkey_keep_waiting": "Ctrl+Shift+F13", "hotkey_mark_replied": "Ctrl+Shift+F14"}
        (self.folder/"config.json").write_text(json.dumps(config), "utf-8")
        self.ctl = main.Controller(app, main.Store(self.folder/"test.sqlite3"), self.folder)
        self.stack.callback(self.ctl.close)
        self.ctl.images.waitForDone()
        app.processEvents()
        self.tick = [0.0]
        self.ctl.reply_watch.matcher.clock = lambda: self.tick[0]
        self.stamp = time.time()+10

    def add(self, who="Alice", **kwargs):
        ident = self.ctl.store.add(who, "synthetic task", **kwargs)
        self.ctl.refresh()
        return ident

    def reply(self, who="Alice"):
        self.ctl.reply_watch.received.emit(self.ctl.epoch, self.stamp, (who,))
        app.processEvents()

    def active_ids(self):
        return [card.id for card in self.ctl.store.active()]

    def events(self):
        return self.ctl.store.events.read_bytes()

    def native_action(self, offset):
        ctl = self.ctl
        mods, vk, _ = ctl.hotkey.live[ctl.hotkey.ID+offset]
        api = C.WinDLL("user32", use_last_error=True)
        api.PostThreadMessageW.argtypes = [W.DWORD, W.UINT, W.WPARAM, W.LPARAM]
        self.assertTrue(api.PostThreadMessageW(C.windll.kernel32.GetCurrentThreadId(),
                                             0x312, ctl.hotkey.ID+offset, mods|(vk << 16)))
        app.processEvents()

    def test_sixty_second_boundary_and_reset_is_scoped_to_one_object(self):
        self.add(); self.add("Bob")
        matcher = ReplyMatcher(lambda: self.tick[0])
        cards = self.ctl.store.active()
        self.assertEqual(matcher.match(("Alice", "Bob"), cards, self.stamp), ["Alice", "Bob"])
        self.tick[0] = 59.999
        self.assertEqual(matcher.match(("Alice", "Bob"), cards, self.stamp), [])
        matcher.reset(" ALICE（同事） ")
        self.assertEqual(matcher.match(("Alice", "Bob"), cards, self.stamp), ["Alice"])
        self.tick[0] = 60
        self.assertEqual(matcher.match(("Alice", "Bob"), cards, self.stamp), ["Bob"])

    def test_old_f1_f2_config_and_explicit_f3_f4_are_not_overwritten(self):
        self.ctl.close()
        config = self.folder/"config.json"
        native_hotkey = main.GlobalHotkey
        def isolated_registration(app):
            native = native_hotkey(app)
            # F1/F2 can belong to the installed app even across private desktops.
            # Check requested native parameters without touching those real keys.
            native.api.RegisterHotKey = MagicMock(return_value=True)
            native.api.UnregisterHotKey = MagicMock(return_value=True)
            return native
        for legacy, expected in (
            ({"hotkey_toggle": "F2", "hotkey_capture": "F1"},
             ("F2", "F1", "Ctrl+Alt+W", "Ctrl+Alt+D")),
            ({"hotkey_toggle": "F2", "hotkey_capture": "F1", "hotkey_keep_waiting": "F3", "hotkey_mark_replied": "F4"},
             ("F2", "F1", "F3", "F4")),
        ):
            with self.subTest(keys=expected):
                config.write_text(json.dumps(legacy), "utf-8")
                before = config.read_bytes()
                modified = config.stat().st_mtime_ns
                self.assertEqual(main.load_keys(self.folder), (expected, ""))
                with patch.object(main, "GlobalHotkey", side_effect=isolated_registration):
                    ctl = main.Controller(app, main.Store(self.folder/"legacy.sqlite3"), self.folder)
                try:
                    ctl.images.waitForDone(); app.processEvents()
                    self.assertEqual(ctl.keys, expected)
                    self.assertEqual(len(ctl.hotkey.live), 4)
                    calls = ctl.hotkey.api.RegisterHotKey.call_args_list
                    self.assertIn(call(None, ctl.hotkey.ID, 0x4000, 0x71), calls)
                    self.assertIn(call(None, ctl.hotkey.ID+1, 0x4000, 0x70), calls)
                    ctl.summon(); ctl.edit_keys(); app.processEvents()
                    self.assertEqual([field.keySequence().toString() for field in ctl.board.edits], list(expected))
                    self.assertEqual(config.read_bytes(), before)
                    self.assertEqual(config.stat().st_mtime_ns, modified)
                finally: ctl.close()

    def test_legacy_f4_archive_visible_in_drawer_with_image_and_exactly_one_done(self):
        self.ctl.save_keys(*self.ctl.keys[:3], "F4")  # Explicit legacy customization still works.
        image = QImage(30, 20, QImage.Format_RGB32); image.fill(Qt.blue)
        picture = main.png(image)
        ident = self.add(created_at=(datetime.now()-timedelta(days=14)).timestamp(), picture=picture)
        self.reply()
        before = self.events()
        self.native_action(3)
        self.assertEqual(self.active_ids(), [])
        self.assertEqual([card.id for card in self.ctl.store.archived()], [ident])
        extra = self.events()[len(before):].decode().splitlines()
        self.assertEqual(len(extra), 1)
        stamp, event = extra[0].split(",")
        datetime.fromisoformat(stamp)
        self.assertEqual(event, "done")
        self.assertEqual(self.ctl.store.picture(ident), picture)
        self.ctl.summon(); self.ctl.board.drawer.setChecked(True); app.processEvents()
        self.assertTrue(self.ctl.board.archive_scroll.isVisible())
        row = self.ctl.board.archive_layout.itemAt(0).widget()
        self.assertEqual(row.card.id, ident)
        self.ctl.store.archive_old(datetime.now().date()+timedelta(days=20))
        self.assertEqual([card.id for card in self.ctl.store.archived()], [ident])
        self.assertEqual(self.events()[len(before):].decode().splitlines(), extra)

    def test_clear_removes_source_fields_backups_pending_and_rejects_all_old_callbacks(self):
        source = Source("SYNTHETIC_APP_817.exe", "SYNTHETIC_TITLE_817", "SYNTHETIC_AUMID_817")
        ident = self.add(**source.fields())
        closed = self.add("Bob", **source.fields()); self.ctl.finish(closed)
        self.reply()
        self.ctl.origin.last = source
        self.ctl._screen_source = (self.ctl.epoch, self.stamp, source)
        old_epoch = self.ctl.epoch
        (self.folder/"historical.sqlite3").write_bytes(self.ctl.store.path.read_bytes())
        before = self.events()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes): self.ctl.clear_records()
        self.assertEqual(self.ctl.store.db.execute("SELECT source_app, source_title, source_aumid FROM cards").fetchall(), [])
        self.assertEqual(self.ctl._pending_replies, {})
        self.assertEqual(self.ctl.origin.last, Source())
        self.assertIsNone(self.ctl._screen_source)
        self.assertFalse((self.folder/"historical.sqlite3").exists())
        self.assertEqual(self.events(), before)
        self.assertNotIn(b"SYNTHETIC_TITLE_817", self.ctl.store.path.read_bytes())
        new_id = self.add()
        self.assertEqual(new_id, ident)  # Force the SQLite ID-reuse hazard.
        self.ctl.reply_watch.source_received.emit(old_epoch, self.stamp, ("Alice",), source)
        self.ctl.reply_watch.received.emit(old_epoch, self.stamp, ("Alice",))
        self.ctl.recognized.emit(old_epoch, ident, "SYNTHETIC_CANDIDATE")
        self.ctl.picture_ready.emit(old_epoch, ident, b"SYNTHETIC_OLD_IMAGE", b"OLD_THUMB")
        app.processEvents()
        fields = self.ctl.store.db.execute("SELECT source_app, source_title, source_aumid, candidate, length(picture) FROM cards").fetchall()
        self.assertEqual(fields, [("", "", "", "", 0)])
        self.assertEqual(self.ctl._pending_replies, {})
        self.native_action(3)
        self.assertEqual(self.active_ids(), [new_id])
        self.assertNotIn(b"SYNTHETIC_", self.events())

    def test_keep_waiting_no_archive_or_event_and_next_new_notification_immediately_alerts(self):
        ident = self.add()
        before = self.events()
        gate = NotificationGate(self.stamp-20, clock=lambda: self.stamp)
        first = toast(1, self.stamp, "synthetic first content")
        stamp, senders = gate.consume(first)
        self.ctl.reply_received(self.ctl.epoch, stamp, senders)
        self.assertTrue(self.ctl.reply_notice.isVisible())
        self.native_action(2)
        self.assertFalse(self.ctl.reply_notice.isVisible())
        self.assertFalse(self.ctl.reply_notice.expiry.isActive())
        self.assertEqual(self.active_ids(), [ident])
        self.assertEqual(self.ctl.store.archived(), [])
        self.assertEqual(self.events(), before)
        self.assertEqual(self.ctl._pending_replies, {})
        self.assertTrue(self.ctl.reply_watch._control_state()[0])
        # F3 removes only the matcher debounce; unchanged versions still cannot replay.
        self.assertIsNone(gate.consume(first))
        changed = gate.consume(toast(1, self.stamp, "synthetic second content"))
        self.assertIsNotNone(changed)
        self.ctl.reply_received(self.ctl.epoch, *changed)
        self.assertTrue(self.ctl.reply_notice.isVisible())
        self.assertEqual(list(self.ctl._pending_replies), [ident])
        self.shell.assert_not_called()

    def test_unhandled_new_reply_after_sixty_seconds_refreshes_instead_of_duplicate_queue_entry(self):
        ident = self.add()
        self.reply()
        self.ctl.reply_notice.hide()
        self.tick[0] = 59.999
        self.reply()
        self.assertFalse(self.ctl.reply_notice.isVisible())
        self.tick[0] = 60
        self.reply()
        self.assertTrue(self.ctl.reply_notice.isVisible())
        self.assertEqual(list(self.ctl._pending_replies), [ident])

    def test_mark_replied_archives_only_pending_card_and_records_one_done(self):
        ordinary = self.add("Bob")
        pending = self.add()
        self.reply()
        self.native_action(3)
        self.assertFalse(self.ctl.reply_notice.isVisible())
        self.assertEqual(self.active_ids(), [ordinary])
        self.assertEqual([c.id for c in self.ctl.store.archived()], [pending])
        self.assertEqual(self.ctl._pending_replies, {})
        self.assertEqual([line.split(",")[-1] for line in self.events().decode().splitlines()], ["add", "add", "done"])
        before = self.events()
        self.native_action(3)
        self.assertEqual(self.events(), before)
        self.assertEqual(self.active_ids(), [ordinary])

    def test_empty_pending_native_f3_f4_are_noops_even_with_regular_cards(self):
        ident = self.add()
        before = self.events()
        with patch.object(self.ctl.store, "finish", wraps=self.ctl.store.finish) as finished:
            self.native_action(2); self.native_action(3)
            finished.assert_not_called()
        self.assertEqual(self.active_ids(), [ident])
        self.assertEqual(self.events(), before)
        self.assertFalse(self.ctl.board.isVisible())
        self.assertFalse(self.ctl.reply_notice.isVisible())

    def test_only_latest_card_is_disposed_and_same_card_refreshes_to_queue_tail(self):
        alice = self.add(); bob = self.add("Bob")
        self.reply("Alice"); self.reply("Bob")
        self.tick[0] = 60
        self.reply("Alice")
        self.assertEqual(list(self.ctl._pending_replies), [bob, alice])
        self.native_action(3)
        self.assertEqual(self.active_ids(), [bob])
        self.assertEqual(list(self.ctl._pending_replies), [bob])
        self.native_action(2)
        self.assertEqual(self.ctl._pending_replies, {})
        self.assertEqual(self.active_ids(), [bob])

    def test_same_sender_multiple_cards_f4_never_bulk_archives(self):
        first = self.add(); second = self.add()
        self.reply()
        self.assertEqual(list(self.ctl._pending_replies), [first, second])
        self.native_action(3)
        self.assertEqual(self.active_ids(), [first])
        self.assertEqual(list(self.ctl._pending_replies), [first])
        self.assertTrue(self.ctl.reply_watch._control_state()[0])

    def test_hidden_strip_keeps_latest_disposition_available(self):
        ident = self.add()
        self.reply()
        self.ctl.reply_notice.expiry.timeout.emit()
        self.assertFalse(self.ctl.reply_notice.isVisible())
        self.native_action(3)
        self.assertEqual([c.id for c in self.ctl.store.archived()], [ident])
        self.assertFalse(self.ctl.reply_watch._control_state()[0])

    def test_manual_done_removes_pending_and_subsequent_f4_cannot_touch_ordinary(self):
        ordinary = self.add("Bob"); ident = self.add()
        self.reply()
        self.ctl.board.replied.emit(ident)
        self.assertEqual(self.ctl._pending_replies, {})
        before = self.events()
        self.native_action(3)
        self.assertEqual(self.active_ids(), [ordinary])
        self.assertEqual(self.events(), before)

    def test_clear_cancel_preserves_pending_confirm_invalidates_old_signal_and_id_reuse(self):
        self.add(); self.reply()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.No): self.ctl.clear_records()
        self.assertTrue(self.ctl._pending_replies)
        old_epoch = self.ctl.epoch
        before = self.events()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes): self.ctl.clear_records()
        self.assertEqual(self.ctl._pending_replies, {})
        self.assertEqual(self.events(), before)
        new = self.add()
        self.ctl.reply_watch.received.emit(old_epoch, self.stamp, ("Alice",)); app.processEvents()
        self.native_action(3)
        self.assertEqual(self.active_ids(), [new])
        self.assertEqual(self.ctl.store.archived(), [])

    def test_rename_and_day_fifteen_settlement_prune_pending_without_affecting_ordinary(self):
        ident = self.add(); self.reply()
        self.ctl.name(ident, "Bob changed")
        self.assertEqual(self.ctl._pending_replies, {})
        self.native_action(3)
        self.assertEqual(self.active_ids(), [ident])
        self.reply("Bob")
        self.ctl.store.db.execute("UPDATE cards SET created_at=? WHERE id=?",
            ((datetime.now()-timedelta(days=15)).timestamp(), ident))
        self.ctl.store.db.commit()
        self.ctl.store.archive_old(); self.ctl.refresh()
        self.assertEqual(self.ctl._pending_replies, {})
        self.assertFalse(self.ctl.reply_notice.isVisible())
        self.native_action(3)
        self.assertEqual([line for line in self.events().decode().splitlines() if line.endswith(",done")], [])

    def test_unconfirmed_candidate_archived_and_future_cards_never_become_pending(self):
        candidate = self.add("")
        self.ctl.store.suggest(candidate, "Alice")
        archived = self.add(); self.ctl.finish(archived)
        future = self.add(created_at=self.stamp+10)
        self.reply()
        self.assertEqual(self.ctl._pending_replies, {})
        before = self.events()
        self.native_action(3)
        self.assertEqual(self.active_ids(), [candidate, future])
        self.assertEqual(self.events(), before)

    def test_old_config_new_defaults_and_four_keys_atomic_save_preserve_unrelated_fields(self):
        self.ctl.close()
        old_config = {"hotkey_toggle": "Ctrl+Alt+F20", "hotkey_capture": "Ctrl+Shift+F19", "retained": 7}
        (self.folder/"config.json").write_text(json.dumps(old_config), "utf-8")
        self.ctl = main.Controller(app, main.Store(self.folder/"test.sqlite3"), self.folder)
        self.stack.callback(self.ctl.close)
        self.assertEqual(self.ctl.keys, ("Ctrl+Alt+F20", "Ctrl+Shift+F19", "Ctrl+Alt+W", "Ctrl+Alt+D"))
        self.assertEqual(json.loads((self.folder/"config.json").read_text()), old_config)
        self.ctl.save_keys("Ctrl+Alt+F20", "Ctrl+Shift+F19", "Ctrl+Alt+F18", "Ctrl+Shift+F17")
        keys = self.ctl.keys
        self.assertEqual(main.load_keys(self.folder), (keys, ""))
        value = json.loads((self.folder/"config.json").read_text())
        self.assertEqual(value["retained"], 7)
        self.assertEqual(value["hotkey_keep_waiting"], "Ctrl+Alt+F18")
        self.assertEqual(value["hotkey_mark_replied"], "Ctrl+Shift+F17")
        self.assertEqual(self.ctl.reply_notice.hint.text(), "Ctrl+Alt+F18 继续等 · Ctrl+Shift+F17 已回")
        self.ctl.close()
        ctl = main.Controller(app, main.Store(self.folder/"test.sqlite3"), self.folder)
        self.stack.callback(ctl.close)
        self.assertEqual(ctl.keys, keys)
        self.assertEqual(len(ctl.hotkey.live), 4)

    def test_four_actual_native_bindings_release_on_exit(self):
        native = self.ctl.hotkey
        self.assertEqual({entry[2] for entry in native.live.values()},
                         {"open", "capture", "keep_waiting", "mark_replied"})
        register = native.api.RegisterHotKey
        unregister = native.api.UnregisterHotKey
        combos = [(entry[0], entry[1]) for entry in native.live.values()]
        for mods, vk in combos:
            self.assertFalse(register(None, 321, mods|0x4000, vk))
            self.assertEqual(C.get_last_error(), 1409)
        self.ctl.close()
        self.assertEqual(native.live, {})
        for mods, vk in combos:
            self.assertTrue(register(None, 321, mods|0x4000, vk))
            self.assertTrue(unregister(None, 321))

    def test_recording_f3_f4_in_key_editor_never_disposes_pending_reply(self):
        ident = self.add(); self.reply()
        self.ctl.summon(); self.ctl.edit_keys(); app.processEvents()
        for index in (2, 3):
            self.ctl.board.edits[index].setFocus(); app.processEvents()
            self.native_action(index)
            self.assertEqual(self.ctl.board.edits[index].keySequence(), QKeySequence(self.ctl.keys[index]))
            self.assertEqual(self.active_ids(), [ident])
            self.assertEqual(list(self.ctl._pending_replies), [ident])
        self.assertEqual(self.ctl.store.archived(), [])

    def test_four_custom_keys_visible_saved_by_existing_panel_and_hint_updated(self):
        self.ctl.summon(); self.ctl.edit_keys(); app.processEvents()
        board = self.ctl.board
        self.assertEqual(len(board.edits), 4)
        board.edits[2].setKeySequence(QKeySequence("Ctrl+Alt+F18"))
        board.edits[3].setKeySequence(QKeySequence("Ctrl+Shift+F17"))
        next(button for button in board.key_panel.findChildren(QPushButton) if button.text() == "完成").click()
        app.processEvents()
        self.assertFalse(board.key_panel.isVisible())
        self.assertEqual(self.ctl.keys[2:], ("Ctrl+Alt+F18", "Ctrl+Shift+F17"))
        self.assertIn("Ctrl+Alt+F18 继续等", self.ctl.reply_notice.hint.text())
        self.add(); self.reply()
        self.native_action(2)
        self.assertEqual(self.ctl._pending_replies, {})
        self.assertEqual(len(self.active_ids()), 1)
        self.ctl.board.grab().save(str(Path(__file__).with_name("回音处置-看板预览.png")))

    def test_duplicate_disposition_keys_reject_and_restore_all_previous_bindings(self):
        before = (self.folder/"config.json").read_bytes()
        original = dict(self.ctl.hotkey.live)
        for keep, mark in ((self.ctl.keys[1], "F4"), ("F3", "F3")):
            self.ctl.save_keys(*self.ctl.keys[:2], keep, mark)
            self.assertEqual(self.ctl.hotkey.live, original)
            self.assertEqual((self.folder/"config.json").read_bytes(), before)
            self.assertTrue(self.ctl.board.key_error.text())

    def test_occupied_disposition_key_startup_warns_once_and_other_keys_continue(self):
        self.ctl.close()
        api = C.WinDLL("user32", use_last_error=True)
        api.RegisterHotKey.argtypes = [W.HWND, C.c_int, W.UINT, W.UINT]
        api.UnregisterHotKey.argtypes = [W.HWND, C.c_int]
        self.assertTrue(api.RegisterHotKey(None, 321, 0x4006, 0x7C))
        try:
            self.shell.reset_mock()
            ctl = main.Controller(app, main.Store(self.folder/"test.sqlite3"), self.folder)
            try:
                app.processEvents()
                self.assertNotIn(ctl.hotkey.ID+2, ctl.hotkey.live)
                self.assertEqual(len(ctl.hotkey.live), 3)
                self.assertEqual(self.shell.call_count, 1)
                ctl.summon(); self.assertTrue(ctl.board.isVisible())
            finally: ctl.close()
        finally: api.UnregisterHotKey(None, 321)

    def test_close_clears_ram_pending_no_replay_on_restart_or_post_close_action(self):
        self.add(); self.reply()
        before = self.events()
        self.ctl.close()
        self.assertEqual(self.ctl._pending_replies, {})
        self.assertFalse(self.ctl.reply_notice.isVisible())
        self.assertFalse(self.ctl.reply_notice.expiry.isActive())
        self.ctl.hotkey_pressed("mark_replied")
        self.assertEqual(self.events(), before)
        ctl = main.Controller(app, main.Store(self.folder/"test.sqlite3"), self.folder)
        self.stack.callback(ctl.close)
        ctl.hotkey_pressed("mark_replied")
        self.assertEqual(len(ctl.store.active()), 1)
        self.assertEqual(ctl.store.archived(), [])
        self.assertEqual(ctl._pending_replies, {})

    def test_reply_text_and_disposition_do_not_leak_into_events_or_other_files(self):
        self.add(); self.reply()
        self.assertEqual(self.ctl.reply_notice.hint.text(), "Ctrl+Shift+F13 继续等 · Ctrl+Shift+F14 已回")
        self.assertEqual(self.ctl.reply_notice.caption.text(), "「Alice」可能有新回复\n点击查看看板")
        self.native_action(2); self.reply(); self.native_action(3)
        for line in self.events().decode().splitlines():
            stamp, event = line.split(",")
            datetime.fromisoformat(stamp)
            self.assertIn(event, ("add", "done"))
        self.assertNotIn(b"Alice", self.events())
        self.assertNotIn(b"F3", self.events())
        self.assertFalse((self.folder/"reply_seen.ids").exists())
        self.assertFalse((self.folder/"pending_replies.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
