"""Keep legacy UI/OCR/date regressions away from real notification contents."""
from waitingfor.reply_watch import ReplyWatch
from waitingfor.window_source import OriginContext


class NoWindows:
    def foreground(self):
        return None
    def process_id(self, hwnd):
        return 0
    def describe(self, hwnd):
        return None
    def windows(self):
        return []
    def launch(self, aumid):
        return False


def isolate_origins(main):
    main.OriginContext = lambda: OriginContext(NoWindows())


def isolate_notifications(main):
    isolate_origins(main)
    class Denied:
        def get_access_status(self):
            return 2
    def watcher(folder, parent):
        return ReplyWatch(folder, parent, backend_factory=lambda: (Denied(), 1, 0, 1))
    main.ReplyWatch = watcher
