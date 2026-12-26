"""Native events first, target-gated snapshots if subscription is unavailable.

Notification IDs stay in process memory only. WinRT imports and access checks
live on a dedicated thread. Access is never requested: unavailable means off.
"""
import asyncio
from datetime import datetime
from hashlib import blake2b
import math
from pathlib import Path
import re
import threading
import time
import unicodedata

from PySide6.QtCore import QObject, Signal
from .window_source import Source


_CJK = re.compile(r"[\u3400-\u9fff]")
_PREFIX = re.compile(r"^([^:：\n]{2,32})[:：]\s+(.+)$")
_BADGES = re.compile(r"(?:\[\s*\d+\s*(?:条(?:新消息)?|messages?)?\s*\]|\(\s*\d+\s*\))", re.I)
_NOTES = re.compile(r"\([^()]*\)|\[[^\[\]]*\]|【[^【】]*】")
_SYSTEM = re.compile(r"撤回了?一条消息|拍了拍|recalled (?:a |this )?message|message (?:was )?deleted", re.I)
_BRAND = re.compile(r"^(?:微信|企业微信|QQ|TIM|飞书|钉钉|邮件|新消息|通知|审批通知|机器人|"
                    r"WeChat|WeCom|Feishu|Lark|DingTalk|Microsoft Teams|Teams|Slack|Discord|"
                    r"Telegram|Outlook|Thunderbird|Gmail|Google Chrome|Chrome|Microsoft Edge|Edge|"
                    r"(?:[\w-]+\.)*(?:slack|teams\.microsoft|mail\.google|lark)\.com)$", re.I)
_MAIL_SUBJECT = re.compile(r"^(?:re|fw|fwd|回复|答复|转发)\s*[:：]", re.I)
_GROUP = re.compile(r"【群聊】|群聊|群$|频道|^#|\b(?:channel|group)\b", re.I)


def _clean(value):
    value = unicodedata.normalize("NFKC", str(value))
    value = _BADGES.sub("", value)
    return " ".join(value.split()).strip(" -–—|")


def normalize_name(value):
    """Remove unread badges/notes; preserve Unicode word boundaries for matching."""
    value = _clean(value)
    value = re.sub(r"<[^<>]*>", "", value)
    value = _NOTES.sub("", value)
    return " ".join(value.split()).strip(" :：-–—|\"“”").casefold()


def _candidate(value):
    value = _clean(value)
    value = re.sub(r"^(?:(?:\[|【)(?:审批|机器人|通知|bot|approval)(?:\]|】)\s*)+", "", value, flags=re.I)
    value = re.sub(r"^(?:from|发件人)\s*[:：]\s*", "", value, flags=re.I)
    value = re.sub(r"\s*<[^<>]*>\s*", "", value)
    value = _NOTES.sub("", value).strip(" :：-–—|\"“”")
    if not 2 <= len(value) <= 96 or _BRAND.fullmatch(value) or _MAIL_SUBJECT.match(value):
        return ""
    if any(c in value for c in "\n\r@/\\") or not any(c.isalnum() for c in value):
        return ""
    return value


def _colon(value, tight=False):
    match = re.match(r"^([^:：\n]{2,32})[:：]\s*(\S.*)$", value) if tight else _PREFIX.match(value)
    return _mail_sender(match[1]) if match else ""


def _mail_sender(value):
    """Second-line mail sender, not an arbitrary sentence from a body preview."""
    if re.search(r"<[^<>\s]+@[^<>\s]+>", value) or re.match(r"^(?:from|发件人)\s*[:：]", value, re.I):
        return _candidate(value)
    value = _candidate(value)
    words = value.split()
    if len(words) > 4 or re.search(r"[!?。！？;:：]", value):
        return ""
    if re.search(r"\b(?:fyi|please|ask|tell|contact|hello|hi|dear|mentions?|mentioned|said|says|reply|replied|regarding|about)\b", value, re.I):
        return ""
    return value


def _family(app_id, display_name):
    app = (app_id + " " + display_name).casefold()
    if re.search(r"wechat|weixin|wecom|微信|\bqq(?:nt)?\b|tencent\.qq|\btim\b", app):
        return "china"
    if re.search(r"feishu|lark|飞书|dingtalk|钉钉", app):
        return "china"
    if "teams" in app:
        return "teams"
    if re.search(r"slack|discord|telegram", app):
        return "chat"
    if re.search(r"outlook|thunderbird", app):
        return "mail"
    if re.search(r"chrome|edge|msedge|chromium", app):
        return "browser"
    return "fallback"


def parse_senders(app_id, display_name, texts):
    """Parse bounded header fields, never search a message body for a who value.

    A body is used only for an anchored sender prefix, or the documented second
    sender header in mail/browser layouts. Unknown layouts fail conservatively.
    """
    identity = (app_id + " " + display_name).casefold()
    if "waitingfor" in identity or "等回音" in identity:
        return ()
    # Do not flatten multiline bodies into additional candidate header fields.
    lines = [_clean(str(t).splitlines()[0]) for t in list(texts)[:4] if str(t).strip()]
    if not lines or re.match(r"^(?:等回音|waitingfor)(?:\s|$)", lines[0], re.I):
        return ()
    if any(_SYSTEM.search(t) for t in lines):
        return ()
    family = _family(app_id, display_name)
    # Browser app_info identifies the browser, not the originating website.
    # Strip only explicit platform/attribution headers, never an arbitrary body.
    if family == "browser":
        for index in range(min(2, len(lines)-1)):
            if _BRAND.fullmatch(lines[0]):
                platform = lines.pop(0).casefold()
                if platform in ("teams", "microsoft teams"):
                    family = "teams"
                elif platform in ("slack", "discord", "telegram", "lark", "feishu"):
                    family = "chat"
    title, second = lines[0], lines[1] if len(lines) > 1 else ""
    if re.match(r"^(?:等回音|waitingfor)(?:\s|$)", title, re.I):
        return ()
    # Subject text is never a sender, and later long body elements are ignored.
    if family in ("mail", "browser"):
        if _MAIL_SUBJECT.match(title):
            result = _mail_sender(second)
            return (result,) if result else ()
        if second and (re.match(r"^(?:from|发件人)\s*[:：]", second, re.I) or re.search(r"<[^<>\s]+@[^<>\s]+>", second)):
            result = _candidate(second)
            return (result,) if result else ()
    # A body prefix such as "地址: 北京" must never replace a private sender.
    # Unmarked/ambiguous conversation titles retain their title candidate.
    structured = bool(re.match(r"^(?:Direct message from|Chat with)\s+", title, re.I)
                      or (family == "teams" and re.search(r"\||\s+in\s+", title, re.I))
                      or (family == "browser" and "|" in title)
                      or (family in ("chat", "browser") and re.search(r"\s[-–—]\s", title)))
    group_title = not structured and bool(
        title.startswith(("【群聊】", "[群聊]", "#")) or _GROUP.search(_NOTES.sub("", title)))
    brand_title = bool(_BRAND.fullmatch(title) or (
        display_name and _clean(display_name).casefold() == title.casefold()))
    if not structured and (group_title or brand_title or not _candidate(title)):
        result = _colon(second, family in ("china", "chat"))
        if result:
            return (result,)
        return ()
    result = re.match(r"^(?:Direct message from|Chat with)\s+(.+)$", title, re.I)
    if result:
        sender = _candidate(result[1])
    elif family == "teams" or (family == "browser" and "|" in title):
        sender = _candidate(re.split(r"\s*\|\s*|\s+in\s+", title, maxsplit=1, flags=re.I)[0])
    elif family in ("chat", "browser") and re.search(r"\s[-–—]\s", title):
        sender = _candidate(re.split(r"\s[-–—]\s", title)[-1])
    else:
        sender = _colon(title, family == "china") or _candidate(title)
    return (sender,) if sender else ()


def name_matches(who, sender):
    who, sender = normalize_name(who), normalize_name(sender)
    if sum(c.isalnum() for c in who) < 2 or not sender:
        return False
    if _CJK.search(who):
        return who == sender
    # No word search inside an English name/phrase: Tom != Project Tom,
    # Tom's Hardware, Tom Smith or Tommy. A pipe explicitly separates fields.
    return who == sender or ("|" in sender and who == sender.split("|", 1)[0].strip())


class ReplyMatcher:
    """GUI-thread matcher: only current, confirmed active cards; no card writes."""
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.last = {}

    def candidates(self, senders, cards, created_at):
        matches = {}
        for card in cards:
            if card.closed_on is not None or card.created_at > created_at:
                continue
            name = normalize_name(card.who)
            if sum(c.isalnum() for c in name) < 2:
                continue
            if any(name_matches(card.who, sender) for sender in senders):
                matches.setdefault(name, card.who)
        return matches

    def allow(self, target):
        now = self.clock()
        if now - self.last.get(target, float("-inf")) < 60:
            return False
        self.last[target] = now
        return True

    def match(self, senders, cards, created_at):
        matches = self.candidates(senders, cards, created_at)
        ready = []
        for name, who in matches.items():
            if self.allow(name):
                ready.append(who)
        return ready

    def reset(self, who):
        """Explicitly keep waiting for the next new notification, without replaying IDs."""
        self.last.pop(normalize_name(who), None)


class NotificationGate:
    def __init__(self, started_at, clock=time.time):
        self.seen = set()
        self.started_at = started_at
        self._clock = clock
        self._versions = {}  # ID -> (creation time, in-memory digest, observed time)
        self.source = Source()

    @staticmethod
    def _timestamp(notification):
        try:
            value = notification.creation_time
            value = value.timestamp() if isinstance(value, datetime) else float(value)
            return value if math.isfinite(value) else None
        except Exception:
            return None

    @staticmethod
    def _digest(texts):
        value = blake2b(digest_size=16)
        for text in texts:
            data = text.encode("utf-8", errors="surrogatepass")
            value.update(len(data).to_bytes(8, "little"))
            value.update(data)
        return value.digest()

    def _remember(self, ident):
        if not isinstance(ident, int) or isinstance(ident, bool) or not 0 <= ident <= 0xffffffff:
            return False
        if ident in self.seen:
            return False
        self.seen.add(ident)
        return True

    def seed(self, notifications):
        for notification in notifications:
            try:
                ident = notification.id
            except Exception:
                continue
            if not isinstance(ident, int) or isinstance(ident, bool) or not 0 <= ident <= 0xffffffff:
                continue
            self.seen.add(ident)
            # Baseline uses metadata only. Its first observed payload is also
            # a baseline, unless the provider reports a genuinely newer toast.
            self._versions[ident] = (self._timestamp(notification), None, self._clock())

    def consume(self, notification, *, excerpt=False):
        self.source = Source()
        try:
            ident = notification.id
        except Exception:
            return None
        if not isinstance(ident, int) or isinstance(ident, bool) or not 0 <= ident <= 0xffffffff:
            return None
        known = ident in self.seen
        try:
            created = self._timestamp(notification)
            if created is None:
                return None
            previous = self._versions.get(ident)
            if previous is not None and previous[0] is not None and created < previous[0]:
                return None  # Do not regress to an older snapshot version.
            app_id = display_name = ""
            try:
                info = notification.app_info
            except Exception:
                info = None
            if info is not None:
                try:
                    app_id = info.app_user_model_id or ""
                except Exception:
                    pass
                try:
                    display_name = info.display_info.display_name or ""
                except Exception:
                    pass  # Missing metadata => generic parsing, retain any own ID.
            binding = notification.notification.visual.get_binding("ToastGeneric")
            if binding is None:
                return None
            texts = [element.text or "" for element in list(binding.get_text_elements())[:4]]
            digest = self._digest(texts)
            observed = self._clock()
            self._versions[ident] = (created, digest, observed)
            self.seen.add(ident)  # Commit only after the payload is readable.
            if previous is not None:
                before, old_digest, last_observed = previous
                if before == created and old_digest == digest:
                    return None
                if before is not None and created > before and created > self.started_at:
                    effective_time = created
                elif old_digest is not None and digest != old_digest:
                    # Some providers update one toast without changing its ID
                    # or CreationTime. The prior observation bounds the update
                    # window, so a card created later cannot receive old content.
                    effective_time = last_observed
                else:
                    return None
            elif known or created <= self.started_at:
                return None
            else:
                effective_time = created
            senders = parse_senders(app_id, display_name, texts)
            if senders and isinstance(app_id, str):
                # AppUserModelId is the Shell identity; AppInfo.Id is only the
                # manifest's local application ID and is not interchangeable.
                self.source = Source(app_id[:256], "", app_id[:256])
            if not senders:
                return None
            if excerpt:
                # Never infer a body by splitting the sender header.
                body = "\n".join(t.strip() for t in texts[1:] if t.strip())
                return effective_time, senders, body[:500] + ("…" if len(body)>500 else "")
            return effective_time, senders
        except Exception:
            return None  # A malformed notification must not kill the listener.


def _native_backend():
    import winrt.windows.applicationmodel  # Register AppInfo/AppDisplayInfo projections.
    from winrt.windows.ui.notifications import NotificationKinds, UserNotificationChangedKind
    from winrt.windows.ui.notifications.management import UserNotificationListener, UserNotificationListenerAccessStatus
    return (UserNotificationListener.current, UserNotificationListenerAccessStatus.ALLOWED,
            UserNotificationChangedKind.ADDED, NotificationKinds.TOAST)


class ReplyWatch(QObject):
    excerpt_received = Signal(int, float, object, str)
    include_excerpt = False
    disabled = Signal()
    received = Signal(int, float, object)  # epoch, creation time, sender headers only
    source_received = Signal(int, float, object, object)

    def __init__(self, folder, parent=None, *, backend_factory=None):
        super().__init__(parent)
        self.folder = Path(folder)
        self.started_at = time.time()
        self.matcher = ReplyMatcher()
        self.backend_factory = backend_factory
        self.epoch = 0
        self.state = "idle"
        self._stop = threading.Event()
        self._thread = None
        self._loop = self._task = None
        self._stage = "initialize"
        self._disabled_logged = False
        self._fallback_logged = False
        self._snapshot_failures = 0
        self._control = threading.Lock()
        self._has_targets = False
        self._target_revision = 0
        self._wake = None

    POLL_INTERVAL = 1.0

    def set_active_targets(self, has_targets: bool):
        with self._control:
            value = bool(has_targets)
            if value == self._has_targets:
                return
            self._has_targets = value
            self._target_revision += 1
        self._notify_change()

    def _control_state(self):
        with self._control:
            return self._has_targets, self._target_revision, self.epoch

    def _notify_change(self):
        try:
            if self._loop is not None and self._wake is not None:
                self._loop.call_soon_threadsafe(self._wake.set)
        except RuntimeError:
            pass  # A target update may race a closing event loop.

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="WaitingFor-replies", daemon=True)
            try:
                self._thread.start()
            except RuntimeError as exc:
                self._thread = None
                self._disable("thread", exc)

    def invalidate(self, epoch):
        with self._control:
            self.epoch = epoch

    def match(self, senders, cards, created_at):
        return self.matcher.match(senders, cards, created_at)

    def close(self):
        self._stop.set()
        self._notify_change()
        try:
            if self._loop is not None and self._task is not None:
                self._loop.call_soon_threadsafe(self._task.cancel)
        except RuntimeError:
            pass
        if self._thread is not None:
            self._thread.join(timeout=1)

    def _disable(self, stage, error=None, status=None):
        """At most one content-free diagnostic per watcher lifetime."""
        if self._stop.is_set() or self._disabled_logged:
            self.state = "disabled"
            return
        self._disabled_logged = True
        self._write_status("disabled", stage, error, status)
        self.state = "disabled"
        self.disabled.emit()

    def _write_status(self, kind, stage, error=None, status=None):
        fields = [f"ReplyWatch {kind}:", stage]
        if error is not None:
            fields.append(type(error).__name__)
            for attribute in ("winerror", "hresult", "errno"):
                code = getattr(error, attribute, None)
                if isinstance(code, int):
                    fields.append(f"0x{code & 0xffffffff:08X}")
                    break
        elif status is not None:
            fields.append({0: "UNSPECIFIED", 2: "DENIED"}.get(status, "UNAVAILABLE"))
        try:
            with (self.folder / "app.log").open("a", encoding="utf-8") as file:
                file.write(datetime.now().isoformat(timespec="seconds") + "," + " ".join(fields) + "\n")
        except OSError:
            pass  # Logging must not interrupt the manual board either.

    def _fallback(self, error):
        if not self._fallback_logged and not self._stop.is_set():
            self._fallback_logged = True
            self._write_status("fallback", "snapshot_polling after subscribe", error)
        self.state = "polling_fallback"

    def _run(self):
        initialized = False
        try:
            self.state = "starting"
            if self.backend_factory is None:
                from winrt.runtime import ApartmentType, init_apartment, uninit_apartment
                init_apartment(ApartmentType.MULTI_THREADED)
                initialized = True
            asyncio.run(self._listen())
        except asyncio.CancelledError:
            pass  # Deliberate shutdown is not a failed initialization.
        except Exception as exc:
            self._disable(self._stage, exc)
        finally:
            if initialized:
                try:
                    uninit_apartment()
                except Exception:
                    pass
            self.state = "stopped" if self._stop.is_set() else "disabled"

    async def _listen(self):
        self._loop, self._task = asyncio.get_running_loop(), asyncio.current_task()
        self._wake = asyncio.Event()
        self._stage = "backend"
        listener, allowed, added, toast = (self.backend_factory or _native_backend)()
        if self._stop.is_set():
            return
        self._stage = "access"
        status = listener.get_access_status()
        if status != allowed:
            self._disable("access", status=status)
            return
        gate = NotificationGate(self.started_at)
        self._stage = "snapshot"
        gate.seed(await self._snapshot(listener, toast))
        if self._stop.is_set() or not self._check_access(listener, allowed):
            return
        queue = asyncio.Queue()

        def changed(sender, args):
            try:
                if not self._stop.is_set() and args.change_kind == added:
                    epoch = self._control_state()[2]
                    self._loop.call_soon_threadsafe(queue.put_nowait, (args.user_notification_id, epoch))
            except Exception:
                pass

        self._stage = "subscribe"
        try:
            token = listener.add_notification_changed(changed)
        except OSError as exc:
            self._fallback(exc)
            await self._poll_snapshots(listener, allowed, toast, gate)
            return
        try:
            # One startup reconciliation closes the seed->subscribe gap. This
            # is not periodic polling; IDs also deduplicate any queued events.
            epoch = self._control_state()[2]
            self._stage = "snapshot"
            values = await self._runtime_snapshot(listener, toast)
            if self._stop.is_set():
                return
            if not self._check_access(listener, allowed):
                return
            if values is not None:
                self._consume_snapshot(values, gate, epoch)
            self.state = "listening"
            while not self._stop.is_set():
                self._stage = "listen"
                ident, epoch = await queue.get()
                if not self._control_state()[0]:
                    gate._remember(ident)
                    continue
                if not self._check_access(listener, allowed):
                    return
                try:
                    notification = listener.get_notification(ident)
                except Exception:
                    continue  # Dismissed before the event could be read.
                self._deliver(gate, notification, epoch)
        finally:
            try:
                listener.remove_notification_changed(token)
            except Exception:
                pass

    def _check_access(self, listener, allowed):
        self._stage = "access"
        status = listener.get_access_status()
        if status != allowed:
            self._disable("access", status=status)
            return False
        return True

    @staticmethod
    async def _snapshot(listener, toast):
        return await asyncio.wait_for(listener.get_notifications_async(toast), timeout=5)

    async def _runtime_snapshot(self, listener, toast):
        """A transient runtime failure is silent; disable only on the third."""
        try:
            values = await self._snapshot(listener, toast)
        except Exception as exc:
            if not self._stop.is_set():
                self._snapshot_failures += 1
                if self._snapshot_failures >= 3:
                    self._disable("snapshot", exc)
            return None
        if self._stop.is_set():
            return None
        self._snapshot_failures = 0
        return values

    @staticmethod
    def _creation_time(notification):
        try:
            value = notification.creation_time
            value = value.timestamp() if isinstance(value, datetime) else float(value)
            return value if math.isfinite(value) else float("inf")
        except Exception:
            return float("inf")

    def _consume_snapshot(self, values, gate, epoch, revision=None):
        if revision is None and not self._control_state()[0]:
            gate.seed(values)  # No confirmed target: do not read sender/body fields.
            return
        for value in sorted(values, key=self._creation_time):
            active, current_revision, current_epoch = self._control_state()
            if self._stop.is_set() or epoch != current_epoch:
                return
            if revision is not None and (not active or revision != current_revision):
                return
            self._deliver(gate, value, epoch)

    def _deliver(self, gate, value, epoch):
        result = (gate.consume(value, excerpt=True) if self.include_excerpt else gate.consume(value))
        if not result or self._stop.is_set():
            return
        if gate.source.source_app:
            self.source_received.emit(epoch, *result[:2], gate.source)
        if len(result) == 3:
            self.excerpt_received.emit(epoch, *result)
        else:
            self.received.emit(epoch, *result)

    async def _wait_for_change(self, revision, timeout=None):
        # No deadline/timer when idle. Version checks prevent lost wakeups and
        # ignore a delayed callback for a change already handled by the worker.
        deadline = None if timeout is None else self._loop.time()+timeout
        while not self._stop.is_set():
            self._wake.clear()
            if self._control_state()[1] != revision:
                return
            if deadline is None:
                await self._wake.wait()
            else:
                remaining = deadline-self._loop.time()
                if remaining <= 0:
                    return
                try:
                    await asyncio.wait_for(self._wake.wait(), timeout=remaining)
                except TimeoutError:
                    return

    async def _poll_snapshots(self, listener, allowed, toast, gate):
        while not self._stop.is_set():
            active, revision, epoch = self._control_state()
            if not active:
                await self._wait_for_change(revision)
                continue
            started = self._loop.time()
            if not self._check_access(listener, allowed):
                return
            self._stage = "snapshot"
            values = await self._runtime_snapshot(listener, toast)
            if self._stop.is_set() or self._disabled_logged:
                return
            if values is not None:
                self._consume_snapshot(values, gate, epoch, revision)
            await self._wait_for_change(revision, max(0, self.POLL_INTERVAL-(self._loop.time()-started)))
