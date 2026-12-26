"""Isolated sender/gate/listener/controller tests. No real notifications or data."""
import asyncio
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
import json
import importlib.util
import sys
import tempfile
import threading
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import MagicMock, patch

SOURCE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
log = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).with_suffix(".log")
sys.stdout = sys.stderr = log.open("w", encoding="utf-8", buffering=1)
sys.argv = [sys.argv[0]]
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
import main
from isolated_reply_backend import isolate_origins
isolate_origins(main)
from waitingfor.reply_watch import NotificationGate, ReplyMatcher, ReplyWatch, name_matches, parse_senders
from waitingfor.store import Card

spec = importlib.util.spec_from_file_location("native_probe", Path(__file__).resolve().parents[1]/"tools/check_native_access.py")
native_probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native_probe)

app = QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)


def notification(ident, created, texts, app_id="Tencent.WeChat", name="微信"):
    elements = [NS(text=t) for t in texts]
    binding = NS(get_text_elements=lambda: elements)
    return NS(id=ident, creation_time=datetime.fromtimestamp(created, timezone.utc),
              app_info=NS(app_user_model_id=app_id, display_info=NS(display_name=name)),
              notification=NS(visual=NS(get_binding=lambda kind: binding)))


def card(who, *, ident=1, candidate="", closed=None, created=50):
    return Card(ident, who, "跟进", "", created, closed, b"", candidate)


def until(test, timeout=3):
    deadline = time.monotonic()+timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if test():
            return
        time.sleep(.005)
    raise AssertionError("Condition timed out")


class FakeListener:
    def __init__(self, access=1, baseline=()):
        self.access = access
        self.baseline = baseline
        self.notifications = {}
        self.handler = None
        self.removed = False
        self.calls = 0
        self.thread_ids = []

    def get_access_status(self):
        self.thread_ids.append(threading.get_ident())
        return self.access

    def request_access_async(self):
        raise AssertionError("Must never prompt for notification access")

    def add_notification_changed(self, handler):
        self.handler = handler
        return 123

    def remove_notification_changed(self, token):
        assert token == 123
        self.handler = None
        self.removed = True

    async def get_notifications_async(self, kinds):
        self.calls += 1
        await asyncio.sleep(0)
        return self.baseline

    def get_notification(self, ident):
        return self.notifications[ident]

    def emit(self, value, kind=0):
        self.notifications[value.id] = value
        if self.handler:
            self.handler(self, NS(change_kind=kind, user_notification_id=value.id))

    def backend(self):
        return self, 1, 0, 1


class SnapshotListener(FakeListener):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.poll_times = []

    def add_notification_changed(self, handler):
        error = OSError("PRIVATE_BODY must not be logged")
        error.winerror = -2147023728
        raise error

    async def get_notifications_async(self, kinds):
        self.poll_times.append(time.monotonic())
        return await super().get_notifications_async(kinds)


class ParserTests(unittest.TestCase):
    def test_private_title_wins_over_body_colon(self):
        for brand in ("WeChat", "QQ", "Feishu", "DingTalk", "Slack", "Telegram", "Unknown"):
            for body in ("地址: 北京市朝阳区", "李四: 已确认", "Tom: will reply later"):
                with self.subTest(brand=brand, body=body):
                    self.assertEqual(parse_senders(brand, brand, ["老王", body]), ("老王",))
                    self.assertEqual(parse_senders(brand, brand, ["Tom", body]), ("Tom",))
        self.assertEqual(parse_senders("WeChat", "微信", ["项目讨论", "老王: 收到"]), ("项目讨论",))
        self.assertEqual(parse_senders("Zoom", "Zoom", ["Zoom", "老王: 收到"]), ("老王",))
        self.assertEqual(parse_senders("Teams", "Teams", ["Tom | Channel", "地址: 北京"]), ("Tom",))
        self.assertEqual(parse_senders("Telegram", "Telegram", ["Tom (Group)", "地址: 北京"]), ("Tom",))

    def test_english_names_do_not_match_inside_other_names_or_phrases(self):
        for sender in ("Tom's Hardware", "Tom’s Hardware", "Project Tom", "Tom Smith", "Tommy", "Project | Tom"):
            self.assertFalse(name_matches("Tom", sender), sender)
        for sender in ("TOM", "Tom | Sales", "Tom (colleague)", "Tom <tom@example.test>"):
            self.assertTrue(name_matches("Tom", sender), sender)
        self.assertTrue(name_matches("D'Angelo", "D'ANGELO"))

    def test_chinese_unread_and_system_messages(self):
        for brand in ("微信", "企业微信", "QQ", "TIM"):
            for title in ("[3条] 老王", "老王 (2)", "（3） 老王（工作）"):
                self.assertTrue(name_matches("老王", parse_senders(brand, brand, [title, "收到"])[0]))
            for body in ("撤回了一条消息", "老王拍了拍你", "撤回一条消息"):
                self.assertEqual(parse_senders(brand, brand, ["老王", body]), ())

    def test_chinese_and_slack_groups(self):
        for brand, title in (("微信", "项目群"), ("飞书", "【群聊】研发群"),
                             ("DingTalk", "研发群"), ("Lark", "Project Group"), ("Slack", "#project")):
            with self.subTest(brand=brand):
                self.assertEqual(parse_senders(brand, brand, [title, "老王: 已确认"]), ("老王",))
        self.assertEqual(parse_senders("Feishu", "飞书", ["【审批】老王", "已通过"]), ("老王",))
        self.assertEqual(parse_senders("DingTalk", "钉钉", ["【机器人】老王: 已回复", "正文"]), ("老王",))
        self.assertEqual(parse_senders("WeChat", "微信", ["项目群", "老王：收到"]), ("老王",))

    def test_teams_discord_telegram_and_slack(self):
        cases = (("Teams", "John Doe | Product"), ("Teams", "John Doe in Product Team"),
                 ("Teams", "Chat with John Doe"), ("Slack", "Direct message from John Doe"),
                 ("Discord", "John Doe (#general, Server)"), ("Slack", "Workspace - John Doe"),
                 ("Telegram", "John Doe (Group)"))
        for brand, title in cases:
            with self.subTest(brand=brand, title=title):
                self.assertEqual(parse_senders(brand, brand, [title, "Hello"]), ("John Doe",))

    def test_mail_and_browser_header_order(self):
        cases = (("Outlook", ["John Doe <john@example.test>", "Subject", "Body"]),
                 ("Thunderbird", ["Re: Contract", "John Doe <john@example.test>", "Body"]),
                 ("Outlook", ["Re: Contract", "John Doe", "Body"]),
                 ("Chrome", ["Gmail", "Re: Contract", "John Doe <john@example.test>", "Body"]),
                 ("Edge", ["Re: Contract", "John Doe <john@example.test>", "Body"]),
                 ("Chrome", ["Slack", "Workspace - John Doe", "Body"]),
                 ("Edge", ["Microsoft Teams", "Chat with John Doe", "Body"]),
                 ("Edge", ["John Doe | Product", "Body"]),
                 ("Chrome", ["Lark", "Project Group", "John Doe: Hello"]))
        for brand, texts in cases:
            with self.subTest(brand=brand, texts=texts):
                self.assertEqual(parse_senders(brand, brand, texts), ("John Doe",))

    def test_unknown_app_and_missing_metadata(self):
        self.assertEqual(parse_senders("Zoom", "Zoom", ["John Doe (Project)", "Hello"]), ("John Doe",))
        self.assertEqual(parse_senders("", "", ["老王: 收到", "正文"]), ("老王",))
        self.assertEqual(parse_senders("Notion", "Notion", ["项目群", "老王: 收到"]), ("老王",))
        self.assertEqual(parse_senders("Zoom", "Zoom", ["项目群", "John Doe: Received"]), ("John Doe",))
        self.assertEqual(parse_senders("", "", ["项目群", "老王: 收到"]), ("老王",))
        with tempfile.TemporaryDirectory() as tmp:
            value = notification(1, 101, ["老王: 收到"], "", "")
            value.app_info = None
            self.assertEqual(NotificationGate(100).consume(value), (101, ("老王",)))

    def test_own_notifications_and_body_mentions(self):
        for app_id, brand, texts in (("com.WaitingFor.App", "等回音", ["老王", "你好"]),
                                     ("pythonw", "Python", ["等回音", "老王可能有新回复"]),
                                     ("", "", ["WaitingFor", "John Doe possibly replied"])):
            self.assertEqual(parse_senders(app_id, brand, texts), ())
        for brand, texts in (("微信", ["李四", "请老王确认"]),
                             ("Teams", ["Alice | Product", "Please ask John Doe to reply"]),
                             ("Outlook", ["Alice <alice@example.test>", "Re: John Doe", "John Doe"]),
                             ("Outlook", ["Re: Contract", "Alice <alice@example.test>", "John Doe"]),
                             ("Outlook", ["Re: Contract", "Please ask John Doe", "Body"]),
                             ("Chrome", ["Gmail", "Alice <alice@example.test>", "John Doe", "John Doe"])):
            senders = parse_senders(brand, brand, texts)
            self.assertFalse(any(name_matches("老王", s) or name_matches("John Doe", s) for s in senders))
        self.assertFalse(any(name_matches("John Doe", s) for s in parse_senders("Notion", "Notion", ["Alice", "Please ask John Doe: confirm later"])))

    def test_casefold_notes_and_word_boundaries(self):
        for who, sender in (("John Doe", "JOHN DOE"), ("JOHN", "John | Team"),
                            ("Al", "Al | Direct"), (" Élodie ", "ÉLODIE"),
                            (" 老王（朋友） ", "老王 (2)")):
            self.assertTrue(name_matches(who, sender), (who, sender))
        for who, sender in (("Al", "Alex"), ("JOHN", "John Doe"), ("Al", "Al Smith"), ("Ann", "Joanne"), ("王", "王"),
                            ("A.", "A."), ("王强", "王强东")):
            self.assertFalse(name_matches(who, sender), (who, sender))


class GateAndMatcherTests(unittest.TestCase):
    def test_five_distinct_messages_exact_alert_counts_and_intervals(self):
        for schedule, expected in (((0, .5, 1, 1.5, 2), [0]), ((0, 1, 2, 3, 4), [0]), ((0, 30, 60, 90, 120), [0, 60, 120])):
            with self.subTest(schedule=schedule):
                clock = [0.0]
                gate = NotificationGate(100, clock=lambda: 110+clock[0])
                matcher = ReplyMatcher(lambda: clock[0])
                alerts = []
                values = []
                for index, tick in enumerate(schedule):
                    clock[0] = tick
                    value = notification(200+index, 101+tick, ["Alice", f"SIMULATED_MESSAGE_{index}"])
                    values.append(value)
                    stamp, senders = gate.consume(value)
                    if matcher.match(senders, [card("Alice")], stamp): alerts.append(tick)
                self.assertEqual(alerts, expected)
                self.assertTrue(all(right-left >= 60 for left, right in zip(alerts, alerts[1:])))
                clock[0] = 1000
                self.assertTrue(all(gate.consume(value) is None for value in values))

    def test_same_id_body_update_after_cooldown_is_a_new_version(self):
        wall, cooldown = [101.0], [0.0]
        gate = NotificationGate(100, clock=lambda: wall[0])
        matcher = ReplyMatcher(lambda: cooldown[0])
        cards = [card("テスト相手", created=90)]
        first = notification(50, 101, ["テスト相手", "first simulated content"])
        stamp, names = gate.consume(first)
        self.assertEqual(matcher.match(names, cards, stamp), ["テスト相手"])
        wall[0], cooldown[0] = 130, 1
        self.assertIsNone(gate.consume(first))
        second = notification(50, 101, ["テスト相手", "second simulated content"])
        stamp, names = gate.consume(second)
        self.assertEqual(matcher.match(names, cards, stamp), [])
        wall[0], cooldown[0] = 162, 60.001
        third = notification(50, 101, ["テスト相手", "third simulated content"])
        stamp, names = gate.consume(third)
        self.assertEqual(matcher.match(names, cards, stamp), ["テスト相手"])
        self.assertIsNone(gate.consume(third))
        self.assertEqual(gate.seen, {50})
        self.assertIsInstance(gate._versions[50][1], bytes)
        self.assertNotIn("simulated content", repr(gate._versions))

    def test_same_id_new_creation_time_and_unchanged_payload_notifies(self):
        gate = NotificationGate(100, clock=lambda: 200)
        self.assertEqual(gate.consume(notification(3, 101, ["テスト相手", "same"])), (101, ("テスト相手",)))
        self.assertEqual(gate.consume(notification(3, 170, ["テスト相手", "same"])), (170, ("テスト相手",)))
        self.assertIsNone(gate.consume(notification(3, 170, ["テスト相手", "same"])))
        self.assertIsNone(gate.consume(notification(3, 101, ["テスト相手", "old snapshot"])))

    def test_seeded_payload_stays_history_but_later_updates_are_visible(self):
        wall = [101.0]
        gate = NotificationGate(100, clock=lambda: wall[0])
        old = notification(8, 50, ["テスト相手", "historical simulated content"])
        gate.seed([old])
        self.assertIsNone(gate.consume(old))
        wall[0] = 110
        self.assertIsNone(gate.consume(old))
        wall[0] = 180
        changed = notification(8, 50, ["テスト相手", "new simulated content"])
        stamp, names = gate.consume(changed)
        self.assertEqual(stamp, 110)
        matcher = ReplyMatcher()
        self.assertEqual(matcher.match(names, [card("テスト相手", created=90)], stamp), ["テスト相手"])
        self.assertEqual(matcher.match(names, [card("テスト相手", created=150)], stamp), [])

    def test_updated_body_mention_does_not_replace_sender_or_write_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            gate = NotificationGate(100, clock=lambda: 200)
            gate.consume(notification(4, 101, ["Alice", "hello"]))
            result = gate.consume(notification(4, 101, ["Alice", "Please ask テスト相手 to reply"]))
            self.assertEqual(result[1], ("Alice",))
            self.assertEqual(ReplyMatcher().match(result[1], [card("テスト相手")], result[0]), [])
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_legacy_id_file_is_not_read_written_or_deleted(self):
        with tempfile.TemporaryDirectory() as tmp:
            legacy = Path(tmp)/"reply_seen.ids"
            legacy.write_bytes(b"4\n")
            before = legacy.stat()
            gate = NotificationGate(100)
            self.assertEqual(gate.consume(notification(4, 101, ["老王"])), (101, ("老王",)))
            self.assertIsNone(gate.consume(notification(4, 101, ["老王"])))
            self.assertEqual(legacy.read_bytes(), b"4\n")
            self.assertEqual(legacy.stat().st_mtime_ns, before.st_mtime_ns)

    def test_history_and_in_process_id_deduplication(self):
        with tempfile.TemporaryDirectory() as tmp:
            gate = NotificationGate(100)
            gate.seed([notification(1, 90, ["老王"]), notification(2, 101, ["老王"])])
            self.assertEqual(gate.consume(notification(1, 101, ["老王"])), (101, ("老王",)))
            self.assertIsNone(gate.consume(notification(2, 101, ["老王"])))
            self.assertIsNone(gate.consume(notification(3, 99, ["老王"])))
            self.assertEqual(gate.consume(notification(4, 101, ["老王"])), (101, ("老王",)))
            self.assertEqual(gate.consume(notification(4, 102, ["老王"])), (102, ("老王",)))
            self.assertEqual(NotificationGate(104).consume(notification(4, 105, ["老王"])), (105, ("老王",)))
            self.assertEqual(gate.seen, {1, 2, 3, 4})
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_cooldown_duplicates_candidates_and_current_cards(self):
        now = [0]
        matcher = ReplyMatcher(lambda: now[0])
        cards = [card("JOHN DOE"), card("John Doe（同事）", ident=2),
                 card("", candidate="老王", ident=3), card("王", ident=4),
                 card("Alice", ident=5, closed="2026-12-01"), card("Bob", ident=6, created=200)]
        self.assertEqual(matcher.match(("John Doe", "老王", "王", "Alice", "Bob"), cards, 100), ["JOHN DOE"])
        now[0] = 59.999
        self.assertEqual(matcher.match(("john doe",), cards, 101), [])
        now[0] = 60
        self.assertEqual(matcher.match(("john doe",), cards, 102), ["JOHN DOE"])
        self.assertTrue(all(c.closed_on is None for c in cards if c.who != "Alice"))

    def test_bad_notification_does_not_kill_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            gate = NotificationGate(100)
            broken = notification(1, 101, ["老王"])
            broken.notification = None
            self.assertIsNone(gate.consume(broken))
            self.assertIsNone(gate.consume(NS(id=2, creation_time=float("nan"))))
            self.assertEqual(gate.consume(notification(3, 102, ["老王"])), (102, ("老王",)))


class ListenerTests(unittest.TestCase):
    def test_one_isolated_poll_cycle_has_one_access_and_one_snapshot_method_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            backend = FakeListener()
            backend.get_access_status = MagicMock(wraps=backend.get_access_status)
            watcher = ReplyWatch(Path(tmp), backend_factory=backend.backend)
            watcher.set_active_targets(True)
            async def one_cycle():
                watcher._loop = asyncio.get_running_loop()
                watcher._wake = asyncio.Event()
                async def stop_after_cycle(revision, timeout=None): watcher._stop.set()
                watcher._wait_for_change = stop_after_cycle
                await watcher._poll_snapshots(backend, 1, 1, NotificationGate(100))
            asyncio.run(one_cycle())
            self.assertEqual(backend.get_access_status.call_count, 1)
            self.assertEqual(backend.calls, 1)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_disabled_diagnostics_have_stage_type_code_and_no_content(self):
        for stage in ("backend", "subscribe", "snapshot"):
            with tempfile.TemporaryDirectory() as tmp:
                backend = FakeListener()
                error = (RuntimeError if stage == "subscribe" else OSError)("PRIVATE_BODY AppName 联系人 不应出现")
                error.winerror = -2147023728
                factory = backend.backend
                if stage == "backend":
                    factory = MagicMock(side_effect=error)
                elif stage == "subscribe":
                    backend.add_notification_changed = MagicMock(side_effect=error)
                else:
                    async def failed(kinds):
                        raise error
                    backend.get_notifications_async = failed
                watcher = ReplyWatch(tmp, backend_factory=factory)
                watcher.start()
                until(lambda: watcher.state == "disabled")
                watcher.close()
                lines = (Path(tmp)/"app.log").read_text("utf-8").splitlines()
                self.assertEqual(len(lines), 1)
                self.assertRegex(lines[0], rf"^\d{{4}}-\d\d-\d\dT\d\d:\d\d:\d\d,ReplyWatch disabled: {stage} {type(error).__name__} 0x80070490$")
                self.assertNotIn("PRIVATE_BODY", lines[0])
                self.assertNotIn("AppName", lines[0])
                self.assertNotIn("联系人", lines[0])

    def test_access_denied_unspecified_and_missing_dependency_are_silent(self):
        for access in (0, 2):
            with tempfile.TemporaryDirectory() as tmp:
                backend = FakeListener(access)
                watcher = ReplyWatch(tmp, backend_factory=backend.backend)
                watcher.start()
                until(lambda: watcher.state == "disabled")
                watcher.close()
                self.assertEqual(backend.calls, 0)
                self.assertIsNone(backend.handler)
                self.assertFalse((Path(tmp)/"reply_seen.ids").exists())
                lines = (Path(tmp)/"app.log").read_text("utf-8").splitlines()
                self.assertEqual(len(lines), 1)
                self.assertIn("ReplyWatch disabled: access " + ("DENIED" if access == 2 else "UNSPECIFIED"), lines[0])
        with tempfile.TemporaryDirectory() as tmp:
            def missing():
                raise ImportError("dependency unavailable")
            watcher = ReplyWatch(tmp, backend_factory=missing)
            watcher.start()
            until(lambda: watcher.state == "disabled")
            watcher.close()
            self.assertIn("ReplyWatch disabled: backend ImportError", (Path(tmp)/"app.log").read_text("utf-8"))

    def test_event_delivery_no_polling_revoke_and_unsubscribe(self):
        with tempfile.TemporaryDirectory() as tmp:
            backend = FakeListener(baseline=[notification(1, time.time()-10, ["老王"])])
            watcher = ReplyWatch(tmp, backend_factory=backend.backend)
            received = []
            watcher.received.connect(lambda *args: received.append(args))
            watcher.set_active_targets(True)
            watcher.start()
            until(lambda: watcher.state == "listening")
            backend.emit(backend.baseline[0])
            backend.emit(notification(2, time.time()+1, ["老王", "收到"]))
            until(lambda: len(received) == 1)
            self.assertEqual(received[0][2], ("老王",))
            self.assertEqual(backend.calls, 2)  # seed + one event-gap reconciliation
            self.assertTrue(all(t != threading.get_ident() for t in backend.thread_ids))
            backend.access = 2
            backend.emit(notification(3, time.time()+1, ["老王"]))
            until(lambda: watcher.state == "disabled")
            watcher.close()
            self.assertTrue(backend.removed)
            self.assertIn("ReplyWatch disabled: access DENIED", (Path(tmp)/"app.log").read_text("utf-8"))
            self.assertEqual(len(received), 1)

    def test_subscription_failure_and_pending_start_are_silent(self):
        with tempfile.TemporaryDirectory() as tmp:
            backend = FakeListener()
            with patch.object(backend, "add_notification_changed", side_effect=RuntimeError("Cannot initialize subscription")):
                watcher = ReplyWatch(tmp, backend_factory=backend.backend)
                watcher.start()
                until(lambda: watcher.state == "disabled")
                watcher.close()
                self.assertEqual(backend.calls, 1)
        with tempfile.TemporaryDirectory() as tmp:
            backend = FakeListener()
            entered = threading.Event()
            async def pending(kinds):
                entered.set()
                await asyncio.sleep(20)
            backend.get_notifications_async = pending
            watcher = ReplyWatch(tmp, backend_factory=backend.backend)
            watcher.start()
            until(entered.is_set)
            watcher.close()
            self.assertFalse(watcher._thread.is_alive())
            self.assertFalse(backend.removed)  # Seed is canceled before subscribing.
            self.assertFalse((Path(tmp)/"app.log").exists())

    def test_diagnostic_write_failure_still_degrades_without_raising(self):
        with tempfile.TemporaryDirectory() as tmp:
            backend = FakeListener(access=2)
            watcher = ReplyWatch(tmp, backend_factory=backend.backend)
            with patch.object(Path, "open", side_effect=PermissionError("unwritable")):
                watcher.start()
                until(lambda: watcher.state == "disabled")
                watcher.close()
            self.assertFalse(watcher._thread.is_alive())


class FallbackTests(unittest.TestCase):
    def test_fallback_idle_wakeup_order_dedup_and_suspend(self):
        with tempfile.TemporaryDirectory() as tmp:
            backend = SnapshotListener(baseline=[notification(1, time.time()-20, ["历史"] )])
            watcher = ReplyWatch(tmp, backend_factory=backend.backend)
            watcher.POLL_INTERVAL = .04  # Accelerate idle/suspend checks only.
            received = []
            watcher.received.connect(lambda *args: received.append(args))
            watcher.start()
            try:
                until(lambda: watcher.state == "polling_fallback")
                calls, accesses = backend.calls, len(backend.thread_ids)
                time.sleep(.16)
                self.assertEqual(backend.calls, 1)
                self.assertEqual(len(backend.thread_ids), accesses)
                self.assertFalse(received)
                now = time.time()
                backend.baseline = [notification(3, now+2, ["后收"]), notification(2, now+1, ["先收"])]
                started = time.monotonic()
                watcher.set_active_targets(True)
                until(lambda: len(received) == 2, timeout=1)
                self.assertLess(time.monotonic()-started, 1)
                self.assertEqual([r[2] for r in received], [("先收",), ("后收",)])
                watcher.set_active_targets(False)
                barrier = threading.Event()
                watcher._loop.call_soon_threadsafe(barrier.set)
                until(barrier.is_set)
                calls, accesses = backend.calls, len(backend.thread_ids)
                time.sleep(.16)
                app.processEvents()
                self.assertEqual(backend.calls, calls)
                self.assertEqual(len(backend.thread_ids), accesses)
                self.assertEqual(len(received), 2)
            finally:
                watcher.close()
            lines = (Path(tmp)/"app.log").read_text("utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            self.assertRegex(lines[0], r",ReplyWatch fallback: snapshot_polling after subscribe OSError 0x80070490$")
            self.assertNotIn("PRIVATE_BODY", lines[0])
            self.assertFalse(backend.removed)
            self.assertFalse(watcher._thread.is_alive())

    def test_real_one_second_cadence_and_fast_close_during_wait(self):
        with tempfile.TemporaryDirectory() as tmp:
            backend = SnapshotListener()
            watcher = ReplyWatch(tmp, backend_factory=backend.backend)
            self.assertEqual(watcher.POLL_INTERVAL, 1.0)
            watcher.set_active_targets(True)
            watcher.start()
            try:
                until(lambda: backend.calls >= 2)
                for _ in range(10):
                    watcher.set_active_targets(True)  # unchanged values must not wake polling
                time.sleep(.05)
                self.assertEqual(backend.calls, 2)
                until(lambda: backend.calls >= 5, timeout=4.5)
                intervals = [backend.poll_times[i]-backend.poll_times[i-1] for i in range(2,5)]
                for interval in intervals:
                    self.assertGreaterEqual(interval, .95)
                    self.assertLess(interval, 1.75)
            finally:
                started = time.monotonic()
                watcher.close()
            close_elapsed = time.monotonic()-started
            self.assertLess(close_elapsed, .5)
            self.assertFalse(watcher._thread.is_alive())
            print("POLL_METRICS", json.dumps({"intervals_seconds": intervals,
                                             "close_seconds": close_elapsed}))

    def test_close_interrupts_pending_poll_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            backend = SnapshotListener()
            pending = threading.Event()
            async def snapshot(kinds):
                backend.calls += 1
                if backend.calls > 1:
                    pending.set()
                    await asyncio.sleep(20)
                return []
            backend.get_notifications_async = snapshot
            watcher = ReplyWatch(tmp, backend_factory=backend.backend)
            watcher.set_active_targets(True)
            watcher.start()
            until(pending.is_set)
            started = time.monotonic()
            watcher.close()
            self.assertLess(time.monotonic()-started, .5)
            self.assertFalse(watcher._thread.is_alive())
            self.assertNotIn("disabled:", (Path(tmp)/"app.log").read_text("utf-8"))

    def test_revoked_permission_stops_before_next_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            backend = SnapshotListener()
            watcher = ReplyWatch(tmp, backend_factory=backend.backend)
            watcher.POLL_INTERVAL = .08
            watcher.set_active_targets(True)
            watcher.start()
            until(lambda: backend.calls == 2)
            backend.access = 2
            until(lambda: watcher.state == "disabled")
            watcher.close()
            self.assertEqual(backend.calls, 2)
            lines = (Path(tmp)/"app.log").read_text("utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertIn("ReplyWatch disabled: access DENIED", lines[-1])

    def test_stale_snapshot_does_not_emit_after_epoch_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            backend = SnapshotListener()
            entered, finished = threading.Event(), threading.Event()
            release = []
            async def snapshot(kinds):
                backend.calls += 1
                if backend.calls == 1:
                    return []
                event = asyncio.Event()
                release.append(event)
                entered.set()
                await event.wait()
                finished.set()
                return [notification(9, time.time()+1, ["老王"])]
            backend.get_notifications_async = snapshot
            watcher = ReplyWatch(tmp, backend_factory=backend.backend)
            received = []
            watcher.received.connect(lambda *args: received.append(args))
            watcher.set_active_targets(True)
            watcher.start()
            try:
                until(entered.is_set)
                watcher.invalidate(1)
                watcher._loop.call_soon_threadsafe(release[0].set)
                until(finished.is_set)
                time.sleep(.05)
                app.processEvents()
                self.assertFalse(received)
            finally:
                watcher.close()

    def test_successful_event_subscription_closes_startup_gap_without_polling(self):
        with tempfile.TemporaryDirectory() as tmp:
            backend = FakeListener()
            original = backend.add_notification_changed
            def subscribe(handler):
                token = original(handler)
                backend.baseline = [notification(4, time.time()+1, ["老王"])]
                return token  # Simulate arrival in seed->subscribe gap, no event.
            backend.add_notification_changed = subscribe
            watcher = ReplyWatch(tmp, backend_factory=backend.backend)
            watcher.POLL_INTERVAL = .03
            watcher.set_active_targets(True)
            received = []
            watcher.received.connect(lambda *args: received.append(args))
            watcher.start()
            try:
                until(lambda: watcher.state == "listening" and len(received) == 1)
                time.sleep(.12)
                self.assertEqual(backend.calls, 2)
                self.assertFalse((Path(tmp)/"app.log").exists())
            finally:
                watcher.close()
            self.assertTrue(backend.removed)


class ProbeTests(unittest.TestCase):
    def test_snapshot_then_subscription_and_count_without_reading_fields(self):
        order = []
        class CountOnly:
            def __len__(self):
                return 7
            def __iter__(self):
                raise AssertionError("Probe must not enumerate notifications")
        backend = FakeListener(baseline=CountOnly())
        original_snapshot = backend.get_notifications_async
        async def snapshot(kind):
            order.append("snapshot")
            return await original_snapshot(kind)
        def subscribe(handler):
            order.append("subscription")
            return 123
        backend.get_notifications_async = snapshot
        backend.add_notification_changed = subscribe
        result = native_probe.run_probe(lambda: (backend, 1, 1))
        self.assertEqual(order, ["snapshot", "subscription"])
        self.assertEqual(result["snapshot"], {"success": True, "count": 7})
        self.assertTrue(result["subscription"]["success"])
        self.assertEqual(result["state"], "native_initialization_ok")
        self.assertTrue(backend.removed)

    def test_failed_snapshot_does_not_skip_subscription(self):
        backend = FakeListener()
        async def failed(kind):
            raise TimeoutError("NO_PRIVATE_DETAIL")
        backend.get_notifications_async = failed
        result = native_probe.run_probe(lambda: (backend, 1, 1))
        self.assertEqual(result["snapshot"], {"success": False, "exception": "TimeoutError", "hresult": None})
        self.assertTrue(result["subscription"]["success"])
        self.assertTrue(backend.removed)
        self.assertEqual(result["state"], "disabled_initialization")
        self.assertNotIn("NO_PRIVATE_DETAIL", json.dumps(result))

    def test_subscription_failure_preserves_successful_snapshot(self):
        backend = FakeListener(baseline=[object(), object()])
        error = OSError("NO_PRIVATE_DETAIL")
        error.winerror = -2147023728
        backend.add_notification_changed = MagicMock(side_effect=error)
        result = native_probe.run_probe(lambda: (backend, 1, 1))
        self.assertEqual(result["snapshot"], {"success": True, "count": 2})
        self.assertEqual(result["subscription"], {"success": False, "exception": "OSError", "hresult": "0x80070490"})
        self.assertFalse(backend.removed)
        self.assertNotIn("NO_PRIVATE_DETAIL", json.dumps(result))

    def test_denied_access_skips_both_stages(self):
        backend = FakeListener(access=2)
        result = native_probe.run_probe(lambda: (backend, 1, 1))
        self.assertEqual(result["state"], "disabled_access")
        self.assertNotIn("snapshot", result)
        self.assertNotIn("subscription", result)
        self.assertEqual(backend.calls, 0)


class ControllerTests(unittest.TestCase):
    def test_existing_confirmed_targets_are_synchronized_before_start(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            ctl, backend, messages = self.fixture(Path(tmp), stack, backend=SnapshotListener(), initial_who="テスト相手")
            until(lambda: backend.calls >= 2)
            self.assertEqual(ctl.reply_watch.state, "polling_fallback")
            self.assertTrue(ctl.reply_watch._control_state()[0])
            self.assertFalse(messages)

    def test_targets_follow_confirmation_archive_and_clear_with_fallback_reminder(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            backend = SnapshotListener()
            ctl, backend, messages = self.fixture(Path(tmp), stack, backend=backend)
            ctl.reply_watch.POLL_INTERVAL = .04
            until(lambda: ctl.reply_watch.state == "polling_fallback")
            self.assertFalse(ctl.reply_watch._control_state()[0])
            pending = ctl.store.add()
            ctl.store.suggest(pending, "テスト相手")
            ctl.store.add("王", "单字无效")
            ctl.refresh()
            time.sleep(.12)
            self.assertEqual(backend.calls, 1)
            backend.baseline = [notification(30, time.time()+1, ["テスト相手", "PRIVATE_BODY"])]
            ctl.name(pending, "テスト相手 测试")
            until(lambda: len(messages) == 1)
            self.assertEqual(messages[0], "「テスト相手」可能有新回复\n点击查看看板")
            self.assertFalse(ctl.board.isVisible())
            self.assertIsNone(next(c for c in ctl.store.active() if c.id == pending).closed_on)
            QTest.mouseClick(ctl.reply_notice, Qt.LeftButton)
            self.assertTrue(ctl.board.isVisible())
            ctl.finish(pending)
            self.assertFalse(ctl.reply_watch._control_state()[0])
            ctl.add_text("李四 初始化测试")
            self.assertTrue(ctl.reply_watch._control_state()[0])
            stack.enter_context(patch.object(QMessageBox, "question", return_value=QMessageBox.Yes))
            ctl.clear_records()
            self.assertFalse(ctl.reply_watch._control_state()[0])
            self.assertEqual(ctl.reply_watch._control_state()[2], ctl.epoch)
            self.assertFalse((Path(tmp)/"reply_seen.ids").exists())
            self.assertFalse(any(b"PRIVATE_BODY" in p.read_bytes() for p in Path(tmp).iterdir() if p.is_file()))

    def test_seed_failure_disables_without_subscribing_and_manual_board_survives(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            backend = SnapshotListener()
            async def failed(kind):
                raise OSError("PRIVATE_BODY unavailable snapshot")
            backend.get_notifications_async = failed
            backend.add_notification_changed = MagicMock(side_effect=OSError("subscription also unavailable"))
            ctl, backend, messages = self.fixture(Path(tmp), stack, backend=backend)
            until(lambda: ctl.reply_watch.state == "disabled")
            backend.add_notification_changed.assert_not_called()
            ctl.add_text("テスト相手 手动记录")
            self.assertEqual(len(ctl.store.active()), 1)
            ctl.finish(ctl.store.active()[0].id)
            self.assertEqual(len(ctl.store.archived()), 1)
            self.assertFalse(messages)
            self.assertIn("ReplyWatch disabled: snapshot OSError", (Path(tmp)/"app.log").read_text("utf-8"))
            self.assertNotIn("PRIVATE_BODY", (Path(tmp)/"app.log").read_text("utf-8"))

    def fixture(self, folder, stack, *, access=1, warning="", backend=None, initial_who=""):
        keys = ("Ctrl+Alt+F22", "Ctrl+Shift+F21", "F3", "F4")
        (folder/"config.json").write_text(json.dumps({"hotkey_toggle": keys[0], "hotkey_capture": keys[1]}), "utf-8")
        backend = backend or FakeListener(access=access)
        stack.enter_context(patch.object(main, "ReplyWatch", lambda path, parent: ReplyWatch(path, parent, backend_factory=backend.backend)))
        stack.enter_context(patch.object(main, "chinese_available", lambda: True))
        stack.enter_context(patch.object(main, "load_keys", return_value=(keys, warning)))
        messages = []
        def show(message):
            messages.append(message)
            return True
        stack.enter_context(patch.object(main, "tray_warning", side_effect=show))
        store = main.Store(folder/"test.sqlite3")
        if initial_who:
            store.add(initial_who, "已存在记录")
        ctl = main.Controller(app, store, folder)
        stack.callback(ctl.close)
        original_notice = ctl.reply_notice.show_message
        def notice(message):
            messages.append(message)
            original_notice(message)
        stack.enter_context(patch.object(ctl.reply_notice, "show_message", side_effect=notice))
        return ctl, backend, messages

    def test_reply_notice_click_opens_and_warning_tray_click_never_opens(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            ctl, backend, messages = self.fixture(Path(tmp), stack)
            ctl.images.waitForDone()
            app.processEvents()
            with patch.object(ctl, "summon") as opened:
                ctl.tray.messageClicked.emit()
                self.assertEqual(opened.call_count, 0)
                ctl.show_warning("config.json 无法读取")
                ctl.tray.messageClicked.emit()
                self.assertEqual(opened.call_count, 0)
                ctl._show_balloon("「テスト相手」可能有新回复", reply=True)
                self.assertTrue(ctl.reply_notice.isVisible())
                QTest.mouseClick(ctl.reply_notice, Qt.LeftButton)
                self.assertFalse(ctl.reply_notice.isVisible())
                self.assertEqual(opened.call_count, 1)
                ctl.tray.messageClicked.emit()
                self.assertEqual(opened.call_count, 1)
                ctl._show_balloon("「テスト相手」可能有新回复", reply=True)
                ctl.ocr_available = None
                ctl.ocr_status(False)
                self.assertIn("未检测到中文 OCR", messages[-1])
                ctl.tray.messageClicked.emit()
                self.assertEqual(opened.call_count, 1)
                with patch.object(main, "tray_warning", return_value=False):
                    ctl._show_balloon("「テスト相手」可能有新回复", reply=True)
                self.assertTrue(ctl.reply_notice.isVisible())
                ctl.tray.messageClicked.emit()
                self.assertEqual(opened.call_count, 1)
                QTest.mouseClick(ctl.reply_notice, Qt.LeftButton)
                self.assertEqual(opened.call_count, 2)

    def test_deferred_config_warning_stays_on_tray_and_notice_remains_clickable(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            ctl, backend, messages = self.fixture(Path(tmp), stack, warning="config.json 无法读取，已使用默认快捷键。")
            with patch.object(ctl, "summon") as opened:
                ctl._show_balloon("「テスト相手」可能有新回复", reply=True)
                app.processEvents()
                self.assertIn("config.json", messages[-1])
                ctl.tray.messageClicked.emit()
                opened.assert_not_called()
                self.assertTrue(ctl.reply_notice.isVisible())
                QTest.mouseClick(ctl.reply_notice, Qt.LeftButton)
                opened.assert_called_once()

    def test_permission_denied_does_not_stop_manual_board(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            ctl, backend, messages = self.fixture(Path(tmp), stack, access=2)
            until(lambda: ctl.reply_watch.state == "disabled")
            ctl.add_text("テスト相手 手动录入")
            self.assertEqual(ctl.store.active()[0].who, "テスト相手")
            ctl.finish(ctl.store.active()[0].id)
            self.assertEqual(len(ctl.store.archived()), 1)
            self.assertEqual(messages, [])

    def test_native_balloon_still_sets_no_sound_flag(self):
        api, shell = MagicMock(), MagicMock()
        api.EnumWindows.side_effect = lambda callback, unused: callback(1, 0)
        api.GetWindowThreadProcessId.side_effect = lambda hwnd, pointer: setattr(pointer._obj, "value", main.os.getpid())
        api.GetClassNameW.side_effect = lambda hwnd, buffer, length: setattr(buffer, "value", "QtTrayIconMessageWindowClass")
        flags = []
        def notify(operation, pointer):
            flags.append(pointer._obj.dwInfoFlags)
            return True
        shell.Shell_NotifyIconW.side_effect = notify
        with patch.object(main.ctypes, "WinDLL", side_effect=lambda name: api if name == "user32" else shell):
            self.assertTrue(main.tray_warning("test"))
        self.assertEqual(flags, [0x11])

    def test_reminder_keeps_cards_active_and_private_clear_and_click(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            folder = Path(tmp)
            (folder/"config.json").write_text(json.dumps({"hotkey_keep_waiting":"Ctrl+Shift+F13","hotkey_mark_replied":"Ctrl+Shift+F14","hotkey_toggle":"Ctrl+Alt+F22", "hotkey_capture":"Ctrl+Shift+F21"}), "utf-8")
            backend = FakeListener()
            stack.enter_context(patch.object(main, "ReplyWatch", lambda path, parent: ReplyWatch(path, parent, backend_factory=backend.backend)))
            stack.enter_context(patch.object(main, "chinese_available", lambda: True))
            balloons = []
            stack.enter_context(patch.object(main, "tray_warning", balloons.append))
            store = main.Store(folder/"test.sqlite3")
            ctl = main.Controller(app, store, folder)
            stack.callback(ctl.close)
            warnings = []
            stack.enter_context(patch.object(main, "tray_warning", warnings.append))
            original_notice = ctl.reply_notice.show_message
            def notice(message):
                balloons.append(message)
                original_notice(message)
            stack.enter_context(patch.object(ctl.reply_notice, "show_message", side_effect=notice))
            key = store.add("テスト相手", "确认")
            store.add("テスト相手", "另一个事项")
            pending = store.add()
            store.suggest(pending, "李四")
            ctl.refresh()
            until(lambda: ctl.reply_watch.state == "listening")
            before = (folder/"events.log").read_bytes()
            backend.emit(notification(50, time.time()+1, ["テスト相手", "PRIVATE_BODY_DO_NOT_SAVE_88342"]))
            until(lambda: len(balloons) == 1)
            self.assertEqual(balloons, ["「テスト相手」可能有新回复\n点击查看看板"])
            self.assertEqual(warnings, [])
            self.assertFalse(ctl.board.isVisible())
            self.assertEqual(len(store.active()), 3)
            self.assertEqual(len(store.archived()), 0)
            self.assertEqual((folder/"events.log").read_bytes(), before)
            self.assertFalse(any(b"PRIVATE_BODY_DO_NOT_SAVE_88342" in p.read_bytes() for p in folder.iterdir() if p.is_file()))
            QTest.mouseClick(ctl.reply_notice, Qt.LeftButton)
            self.assertTrue(ctl.board.isVisible())
            ctl.tray.messageClicked.emit()
            self.assertTrue(ctl.board.isVisible())
            self.assertEqual(len(store.active()), 3)
            ctl.board.hide()
            stack.enter_context(patch.object(QMessageBox, "question", return_value=QMessageBox.Yes))
            old_epoch = ctl.epoch
            ctl.clear_records()
            self.assertFalse((folder/"reply_seen.ids").exists())
            self.assertEqual((folder/"events.log").read_bytes(), before)
            self.assertEqual(ctl.reply_watch.epoch, ctl.epoch)
            store.add("テスト相手", "新记录")
            ctl.reply_received(old_epoch, time.time()+1, ("テスト相手",))
            self.assertEqual(len(balloons), 1)
            ctl.finish(store.active()[0].id)
            self.assertEqual(len(store.active()), 0)
            self.assertTrue((folder/"events.log").read_text().splitlines()[-1].endswith(",done"))


class SnapshotRecoveryTests(unittest.TestCase):
    def watcher(self, folder, stack, steps, *, events=False):
        backend = FakeListener() if events else SnapshotListener()
        accesses = []
        original_access = backend.get_access_status
        def access():
            accesses.append(backend.access)
            return original_access()
        backend.get_access_status = access
        async def snapshot(kind):
            backend.calls += 1
            if backend.calls == 1:
                return []  # Startup history baseline succeeds.
            index = backend.calls-2
            if index >= len(steps):
                await asyncio.Event().wait()  # Stable observation point; close cancels.
            step = steps[index]
            if step == "timeout":
                await asyncio.sleep(20)  # Exercise the production five-second timeout.
            if isinstance(step, Exception):
                raise step
            if callable(step):
                return await step()
            return step
        backend.get_notifications_async = snapshot
        watcher = ReplyWatch(folder, backend_factory=backend.backend)
        watcher.POLL_INTERVAL = .04  # Only retry gaps are accelerated in these fake tests.
        watcher.set_active_targets(True)
        received = []
        watcher.received.connect(lambda *args: received.append(args))
        stack.callback(watcher.close)
        watcher.start()
        return watcher, backend, received, accesses

    def test_one_real_five_second_timeout_recovers_and_still_delivers(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            started = time.monotonic()
            value = notification(71, time.time()+1, ["Alice", "SIMULATED_PRIVATE_BODY"])
            watcher, backend, received, accesses = self.watcher(tmp, stack, ["timeout", [value]])
            until(lambda: len(received) == 1, timeout=7)
            self.assertGreaterEqual(time.monotonic()-started, 4.8)
            self.assertEqual(watcher.state, "polling_fallback")
            self.assertEqual(received[0][2], ("Alice",))
            self.assertEqual(watcher._snapshot_failures, 0)
            lines = (Path(tmp)/"app.log").read_text("utf-8").splitlines()
            self.assertEqual(len(lines), 1)  # Existing fallback status only.
            self.assertNotIn("disabled:", lines[0])
            self.assertNotIn("snapshot TimeoutError", lines[0])

    def test_three_consecutive_failures_stop_and_log_once_without_content(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            private = "SIMULATED_PRIVATE_BODY AppName ContactName"
            error = OSError(private)
            error.winerror = -2147023728
            watcher, backend, received, accesses = self.watcher(
                tmp, stack, [TimeoutError(private), OSError(private), error])
            until(lambda: watcher.state == "disabled")
            self.assertEqual(backend.calls, 4)  # One baseline, three failed runtime reads.
            self.assertEqual(watcher._snapshot_failures, 3)
            self.assertFalse(received)
            time.sleep(.1)
            self.assertEqual(backend.calls, 4)
            lines = (Path(tmp)/"app.log").read_text("utf-8").splitlines()
            disabled = [line for line in lines if "ReplyWatch disabled:" in line]
            self.assertEqual(len(disabled), 1)
            self.assertEqual(len(lines), 2)  # Fallback plus the single final failure.
            self.assertRegex(disabled[0], r",ReplyWatch disabled: snapshot OSError 0x80070490$")
            for token in private.split():
                self.assertNotIn(token, "\n".join(lines))

    def test_success_between_two_failure_pairs_resets_the_budget(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            value = notification(72, time.time()+1, ["Alice"])
            watcher, backend, received, accesses = self.watcher(tmp, stack, [
                OSError("SIMULATED_PRIVATE"), TimeoutError(), [],
                OSError("SIMULATED_PRIVATE"), TimeoutError(), [value]])
            until(lambda: len(received) == 1)
            self.assertGreaterEqual(backend.calls, 7)
            self.assertEqual(watcher.state, "polling_fallback")
            self.assertEqual(watcher._snapshot_failures, 0)
            self.assertNotIn("disabled:", (Path(tmp)/"app.log").read_text("utf-8"))

    def test_revocation_stops_at_first_denied_check_not_third_failure(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            holder = {}
            async def revoke():
                while "backend" not in holder:
                    await asyncio.sleep(.001)
                holder["backend"].access = 2
                raise TimeoutError("SIMULATED_PRIVATE")
            watcher, backend, received, accesses = self.watcher(tmp, stack, [revoke])
            holder["backend"] = backend
            until(lambda: watcher.state == "disabled")
            self.assertEqual(backend.calls, 2)
            self.assertEqual(accesses.count(2), 1)
            self.assertEqual(watcher._snapshot_failures, 1)
            text = (Path(tmp)/"app.log").read_text("utf-8")
            self.assertIn("ReplyWatch disabled: access DENIED", text)
            self.assertNotIn("ReplyWatch disabled: snapshot", text)

    def test_event_startup_gap_timeout_does_not_kill_event_delivery_or_add_polling(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            watcher, backend, received, accesses = self.watcher(tmp, stack, [TimeoutError()], events=True)
            until(lambda: watcher.state == "listening")
            backend.emit(notification(73, time.time()+1, ["Alice"]))
            until(lambda: len(received) == 1)
            self.assertEqual(received[0][2], ("Alice",))
            time.sleep(.15)
            self.assertEqual(backend.calls, 2)
            self.assertFalse((Path(tmp)/"app.log").exists())
            watcher.close()
            self.assertTrue(backend.removed)
            self.assertFalse(watcher._thread.is_alive())

    def test_timeout_during_close_is_not_counted_or_logged(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            entered = threading.Event()
            async def closing_timeout():
                entered.set()
                try:
                    await asyncio.sleep(20)
                except asyncio.CancelledError:
                    raise TimeoutError("SIMULATED_PRIVATE close timeout")
            watcher, backend, received, accesses = self.watcher(tmp, stack, [closing_timeout])
            until(entered.is_set)
            watcher.close()
            self.assertEqual(watcher.state, "stopped")
            self.assertFalse(watcher._thread.is_alive())
            self.assertEqual(watcher._snapshot_failures, 0)
            self.assertNotIn("disabled:", (Path(tmp)/"app.log").read_text("utf-8"))


class GateReadRecoveryTests(unittest.TestCase):
    def test_new_id_retry_after_binding_exception_none_or_text_error_is_new(self):
        for failure in ("binding_exception", "missing_binding", "text_exception"):
            with self.subTest(failure=failure):
                gate = NotificationGate(100, clock=lambda: 110)
                broken = notification(81, 101, ["Alice"])
                if failure == "binding_exception":
                    broken.notification.visual.get_binding = MagicMock(side_effect=OSError("SIMULATED_PRIVATE"))
                elif failure == "missing_binding":
                    broken.notification.visual.get_binding = lambda kind: None
                else:
                    class TextError:
                        @property
                        def text(self):
                            raise OSError("SIMULATED_PRIVATE")
                    broken.notification.visual.get_binding = lambda kind: NS(get_text_elements=lambda: [TextError()])
                self.assertIsNone(gate.consume(broken))
                self.assertNotIn(81, gate.seen)
                self.assertNotIn(81, gate._versions)
                result = gate.consume(notification(81, 101, ["Alice", "readable"] ))
                self.assertEqual(result, (101, ("Alice",)))
                self.assertEqual(ReplyMatcher().match(result[1], [card("Alice", created=100)], result[0]), ["Alice"])
                self.assertIsNone(gate.consume(notification(81, 101, ["Alice", "readable"])))

    def test_card_between_last_observation_and_update_is_not_reminded(self):
        wall = [110.0]
        gate = NotificationGate(100, clock=lambda: wall[0])
        gate.consume(notification(82, 101, ["Alice", "first simulated content"]))
        wall[0] = 200.0
        stamp, names = gate.consume(notification(82, 101, ["Alice", "updated simulated content"]))
        self.assertEqual(stamp, 110)
        matcher = ReplyMatcher()
        self.assertEqual(matcher.match(names, [card("Alice", created=150)], stamp), [])
        self.assertEqual(matcher.match(names, [card("Alice", created=100)], stamp), ["Alice"])


version_spec = importlib.util.spec_from_file_location("version_probe", Path(__file__).resolve().parents[1]/"tools/probe_notification_versions.py")
version_probe = importlib.util.module_from_spec(version_spec)
version_spec.loader.exec_module(version_probe)


class VersionProbeTests(unittest.TestCase):
    def test_csv_has_only_metadata_while_both_change_counts_are_correct(self):
        import csv
        import io
        tracker = version_probe.Versions()
        first = notification(91, 101, ["SIMULATED_CONTACT", "SIMULATED_PRIVATE_A"])
        first.app_info = None  # The probe must not need app information.
        second = notification(91, 101, ["SIMULATED_CONTACT", "SIMULATED_PRIVATE_B"])
        third = notification(91, 102, ["SIMULATED_CONTACT", "SIMULATED_PRIVATE_C"])
        rows = tracker.rows([first], "t1") + tracker.rows([first], "t2")
        rows += tracker.rows([second], "t3") + tracker.rows([third], "t4")
        self.assertEqual([row[-1] for row in rows], ["新增", "不变", "内容变化", "创建时间变化"])
        self.assertEqual(tracker.ids, {91})
        self.assertEqual(tracker.content_changes, 2)
        self.assertEqual(tracker.time_advances, 1)
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(version_probe.HEADER)
        writer.writerows(rows)
        text = stream.getvalue()
        self.assertNotIn("SIMULATED", text)
        self.assertNotIn(tracker.previous[91][1].hex(), text)
        self.assertTrue(all(len(row) == 5 for row in rows))

    def test_unreadable_payload_is_omitted_not_reported_unchanged(self):
        tracker = version_probe.Versions()
        good = notification(92, 101, ["SIMULATED_PRIVATE"])
        self.assertEqual(len(tracker.rows([good], "t1")), 1)
        broken = notification(92, 101, [])
        broken.notification.visual.get_binding = MagicMock(side_effect=OSError("SIMULATED_PRIVATE"))
        self.assertEqual(tracker.rows([broken], "t2"), [])
        self.assertEqual(tracker.rows([good], "t3")[-1][-1], "不变")

    def test_denied_access_does_not_query_or_create_csv(self):
        from contextlib import redirect_stdout
        import io
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            backend = FakeListener(access=2)
            path = Path(tmp)/"notification_probe.csv"
            result = asyncio.run(version_probe.collect(backend, 1, 1, path, version_probe.Versions(), duration=.01))
            self.assertEqual(result, 1)
            self.assertEqual(backend.calls, 0)
            self.assertFalse(path.exists())

    def test_collect_caps_at_ten_minutes_and_keeps_five_second_schedule(self):
        import csv
        import io
        tick = [0.0]
        backend = FakeListener(baseline=[notification(93, 101, ["SIMULATED_CONTACT", "SIMULATED_BODY"])])
        original_sleep = asyncio.sleep
        async def sleep(seconds):
            tick[0] += seconds
            await original_sleep(0)
        with tempfile.TemporaryDirectory() as tmp, patch.object(version_probe.asyncio, "sleep", sleep):
            path = Path(tmp)/"notification_probe.csv"
            tracker = version_probe.Versions()
            result = asyncio.run(version_probe.collect(backend, 1, 1, path, tracker,
                                                       duration=3600, clock=lambda: tick[0]))
            self.assertEqual(result, 0)
            self.assertEqual(tick[0], 600)
            self.assertEqual(backend.calls, 120)
            rows = list(csv.reader(io.StringIO(path.read_text("utf-8-sig"))))
            self.assertEqual(len(rows), 121)
            self.assertEqual(tuple(rows[0]), version_probe.HEADER)
            self.assertTrue(all(len(row) == 5 for row in rows))
            self.assertNotIn("SIMULATED", path.read_text("utf-8-sig"))
            self.assertFalse(backend.handler)

    def test_cancel_pending_probe_closes_file_and_leaves_no_task(self):
        entered = asyncio.Event()
        backend = FakeListener(baseline=[notification(94, 101, ["SIMULATED_PRIVATE"])])
        original = backend.get_notifications_async
        async def snapshots(kind):
            if backend.calls:
                entered.set()
                await asyncio.Event().wait()
            return await original(kind)
        backend.get_notifications_async = snapshots
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"notification_probe.csv"
            async def run():
                task = asyncio.create_task(version_probe.collect(backend, 1, 1, path, version_probe.Versions(), interval=.001))
                await entered.wait()
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                await asyncio.sleep(0)
                self.assertEqual([t for t in asyncio.all_tasks() if t is not asyncio.current_task()], [])
            asyncio.run(run())
            # On Windows this rename fails if the CSV handle is still held.
            path.rename(path.with_suffix(".closed.csv"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
