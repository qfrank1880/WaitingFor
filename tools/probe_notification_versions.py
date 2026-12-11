"""One-shot notification metadata probe. Not imported by the application.

Run manually with Python 3.12; Ctrl+C stops it, otherwise at most ten minutes.
All notifications are sampled, not filtered by application. Only metadata is
appended beside this script. Text and BLAKE2b digests never leave memory.
"""
import asyncio
import csv
from datetime import datetime
from hashlib import blake2b
import math
from pathlib import Path
import time


INTERVAL = 5.0
MAX_SECONDS = 600.0
HEADER = ("读取时刻", "快照总数", "通知ID", "创建时间戳", "本ID相对上一轮")


def diagnostic(stage, status, error=None):
    fields = [datetime.now().isoformat(timespec="seconds"), stage, status]
    if error is not None:
        fields.append(type(error).__name__)
        for name in ("winerror", "hresult", "errno"):
            code = getattr(error, name, None)
            if isinstance(code, int):
                fields.append(f"0x{code & 0xffffffff:08X}")
                break
    print(",".join(fields), flush=True)  # Never print str(error).


class Versions:
    def __init__(self):
        self.previous = {}
        self.ids = set()
        self.content_changes = 0
        self.time_advances = 0

    @staticmethod
    def digest(notification):
        binding = notification.notification.visual.get_binding("ToastGeneric")
        if binding is None:
            raise ValueError  # Unreadable payload: omit row, never guess unchanged.
        digest = blake2b(digest_size=16)
        for element in binding.get_text_elements():
            data = (element.text or "").encode("utf-8", errors="surrogatepass")
            digest.update(len(data).to_bytes(8, "little"))
            digest.update(data)
        return digest.digest()

    def rows(self, notifications, read_at):
        count = len(notifications)
        current, rows = {}, []
        for notification in notifications:
            ident = None
            try:
                ident = notification.id
                if not isinstance(ident, int) or isinstance(ident, bool) or not 0 <= ident <= 0xffffffff:
                    continue
                self.ids.add(ident)
                created = notification.creation_time
                created = created.timestamp() if isinstance(created, datetime) else float(created)
                if not math.isfinite(created):
                    continue
                digest = self.digest(notification)
            except Exception:
                if ident in self.previous:
                    current[ident] = self.previous[ident]
                continue  # Do not print fields or label an unreadable body unchanged.
            previous = self.previous.get(ident)
            change = "新增"
            if previous is not None:
                before, old_digest = previous
                content_changed = old_digest != digest
                self.content_changes += int(content_changed)
                self.time_advances += int(created > before)
                # Both may change: CSV gives timestamp changes precedence;
                # summary counts both dimensions independently.
                change = ("创建时间变化" if created != before else
                          "内容变化" if content_changed else "不变")
            current[ident] = (created, digest)
            rows.append((read_at, count, ident, created, change))
        self.previous = current
        return rows


async def collect(listener, allowed, toast, path, versions, *, duration=MAX_SECONDS,
                  interval=INTERVAL, clock=time.monotonic):
    deadline = clock() + min(MAX_SECONDS, max(0.0, duration))
    file = None
    try:
        while clock() < deadline:
            started = clock()
            if listener.get_access_status() != allowed:
                diagnostic("access", "unavailable")
                return 1
            try:
                values = await asyncio.wait_for(listener.get_notifications_async(toast),
                                                timeout=min(5.0, deadline-clock()))
            except Exception as exc:
                diagnostic("snapshot", "failed", exc)
            else:
                rows = versions.rows(values, datetime.now().isoformat(timespec="milliseconds"))
                if file is None:
                    empty = not path.exists() or path.stat().st_size == 0
                    file = path.open("a", encoding="utf-8-sig", newline="")
                    writer = csv.writer(file)
                    if empty:
                        writer.writerow(HEADER)
                writer.writerows(rows)
                file.flush()
            remaining = deadline-clock()
            if remaining > 0:
                await asyncio.sleep(min(remaining, max(0.0, interval-(clock()-started))))
    finally:
        if file is not None:
            file.close()
    return 0


def main():
    versions = Versions()
    initialized = False
    try:
        from winrt.runtime import ApartmentType, init_apartment, uninit_apartment
        init_apartment(ApartmentType.MULTI_THREADED)
        initialized = True
        from winrt.windows.ui.notifications import NotificationKinds
        from winrt.windows.ui.notifications.management import UserNotificationListener, UserNotificationListenerAccessStatus
        return asyncio.run(collect(UserNotificationListener.current,
                                   UserNotificationListenerAccessStatus.ALLOWED,
                                   NotificationKinds.TOAST,
                                   Path(__file__).with_name("notification_probe.csv"), versions))
    except KeyboardInterrupt:
        diagnostic("probe", "cancelled")
        return 0
    except Exception as exc:
        diagnostic("probe", "failed", exc)
        return 1
    finally:
        if initialized:
            try:
                uninit_apartment()
            except Exception as exc:
                diagnostic("cleanup", "failed", exc)
        print(f"不同ID: {len(versions.ids)}; 同ID内容变化: {versions.content_changes}; "
              f"同ID创建时间前进: {versions.time_advances}", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
