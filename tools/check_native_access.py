"""Independent snapshot-then-subscription probe; never inspect message fields."""
import asyncio
import json
from pathlib import Path

def failure(exc):
    result = {"success": False, "exception": type(exc).__name__, "hresult": None}
    code = getattr(exc, "winerror", None)
    if not isinstance(code, int):
        code = getattr(exc, "hresult", None)
    if isinstance(code, int):
        result["hresult"] = f"0x{code & 0xffffffff:08X}"
    return result


def run_probe(backend_factory=None):
    result = {"requests_access": False, "reads_message_text": False}
    initialized = False
    listener = token = None
    try:
        if backend_factory is None:
            from winrt.runtime import ApartmentType, init_apartment, uninit_apartment
            init_apartment(ApartmentType.MULTI_THREADED)
            initialized = True
            from winrt.windows.ui.notifications.management import UserNotificationListener, UserNotificationListenerAccessStatus
            from winrt.windows.ui.notifications import NotificationKinds
            listener, allowed, toast = UserNotificationListener.current, UserNotificationListenerAccessStatus.ALLOWED, NotificationKinds.TOAST
        else:
            listener, allowed, toast = backend_factory()
        status = listener.get_access_status()
        result["access"] = getattr(status, "name", {0: "UNSPECIFIED", 1: "ALLOWED", 2: "DENIED"}.get(status, "UNKNOWN"))
        if status != allowed:
            result["state"] = "disabled_access"
            return result

        # Independent stages: a failed snapshot must not skip subscription.
        try:
            async def snapshot():
                values = await asyncio.wait_for(listener.get_notifications_async(toast), timeout=5)
                return len(values)  # No iteration, IDs, app_info or text access.
            result["snapshot"] = {"success": True, "count": asyncio.run(snapshot())}
        except Exception as exc:
            result["snapshot"] = failure(exc)
        try:
            token = listener.add_notification_changed(lambda sender, args: None)
            result["subscription"] = {"success": True}
        except Exception as exc:
            result["subscription"] = failure(exc)
        result["state"] = ("native_initialization_ok" if result["snapshot"]["success"]
                           and result["subscription"]["success"] else "disabled_initialization")
    except Exception as exc:
        result["initialization"] = failure(exc)
        result["state"] = "disabled_initialization"
    finally:
        if token is not None:
            try:
                listener.remove_notification_changed(token)
            except Exception:
                pass
        if initialized:
            try:
                uninit_apartment()
            except Exception:
                pass
    return result


if __name__ == "__main__":
    result = run_probe()
    text = json.dumps(result, ensure_ascii=False, indent=2)
    Path(__file__).with_suffix(".json").write_text(text, "utf-8")
    print(text, flush=True)
    raise SystemExit(0 if result["state"] == "native_initialization_ok" else 1)
