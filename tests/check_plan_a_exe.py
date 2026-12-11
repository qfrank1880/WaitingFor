"""Smoke-test a frozen build with isolated storage and desktop."""
from pathlib import Path
import json
base = Path(__file__).with_name("check_executable.py").read_text(encoding="utf-8")
exec(compile(base.split("with tempfile.TemporaryDirectory")[0], "desktop_fixture", "exec"))
sys.path.insert(0, str(root.parent))
from waitingfor.store import Store

enum_cb = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
enum = bind(user, "EnumDesktopWindows", w.BOOL, w.HANDLE, enum_cb, w.LPARAM)
classname = bind(user, "GetClassNameW", c.c_int, w.HWND, w.LPWSTR, c.c_int)
def tray():
    found = []
    @enum_cb
    def visit(hwnd, unused):
        buf = c.create_unicode_buffer(160)
        classname(hwnd, buf, len(buf))
        if buf.value.endswith("TrayIconMessageWindowClass"):
            found.append(hwnd)
        return True
    enum(desktop, visit, 0)
    return found[0] if found else None

register = bind(user,"RegisterHotKey",w.BOOL,w.HWND,c.c_int,w.UINT,w.UINT)
unregister = bind(user,"UnregisterHotKey",w.BOOL,w.HWND,c.c_int)
def free(mods, vk):
    if register(None, 123, mods|0x4000, vk):
        assert unregister(None, 123)
        return True
    assert c.get_last_error() == 1409, c.get_last_error()
    return False

with tempfile.TemporaryDirectory(dir=root) as tmp:
    os.environ["LOCALAPPDATA"] = tmp
    db = Path(tmp) / "WaitingFor" / "waitingfor.sqlite3"
    store = Store(db)
    store.close()
    (Path(tmp)/'WaitingFor'/'config.json').write_text(json.dumps({
        'hotkey_toggle':'Ctrl+Alt+F24','hotkey_capture':'Ctrl+Shift+F23'
    }),'utf-8')
    assert free(3, 0x87) and free(6, 0x86) and free(3, 0x57) and free(3, 0x44)
    first = start()
    second = None
    try:
        icon = until(tray, 40)
        time.sleep(.8)
        assert not visible(find(None, "等回音"))
        tid = bind(user,"GetWindowThreadProcessId",w.DWORD,w.HWND,c.POINTER(w.DWORD))(icon,None)
        post = bind(user,"PostThreadMessageW",w.BOOL,w.DWORD,w.UINT,w.WPARAM,w.LPARAM)
        assert not free(3, 0x87) and not free(6, 0x86) and not free(3, 0x57) and not free(3, 0x44)
        # Old two-key config acquires Ctrl+Alt+W/D defaults; empty pending is safe.
        assert post(tid, 0x312, 0x5748, (0x57 << 16) | 3)
        assert post(tid, 0x312, 0x5749, (0x44 << 16) | 3)
        time.sleep(.1)
        assert not visible(find(None, "等回音"))
        second = start()
        until(lambda: wait(second.hProcess, 0) == 0, 40)
        assert not visible(find(None, "等回音"))
        assert post(tid, 0x312, 0x5746, (0x87 << 16) | 3)
        board = until(lambda: (h if (h:=find(None,"等回音")) and visible(h) else None))
        ex = bind(user,"GetWindowLongW",w.LONG,w.HWND,c.c_int)(board,-20)
        assert ex & 0x80 and ex & 8 and not ex & 0x40000
        until(lambda: not free(6, 0x86))
        assert bind(user,"PostMessageW",w.BOOL,w.HWND,w.UINT,w.WPARAM,w.LPARAM)(board,0x10,0,0)
        until(lambda: not visible(board) and not free(6, 0x86))
        assert post(tid, 0x12, 0, 0)
        until(lambda: wait(first.hProcess, 0) == 0)
        code = w.DWORD()
        assert bind(kernel,"GetExitCodeProcess",w.BOOL,w.HANDLE,c.POINTER(w.DWORD))(first.hProcess,c.byref(code))
        assert code.value == 0 and free(3, 0x87) and free(6, 0x86) and free(3, 0x57) and free(3, 0x44)
        con = sqlite3.connect(db)
        assert con.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert con.execute("SELECT count(*) FROM cards").fetchone() == (0,)
        assert con.execute("SELECT count(*) FROM local_state WHERE key='chinese_ocr_missing'").fetchone()==(0,)
        con.close()
        print("PASS packaged EXE: tray, single instance, legacy config with four live/released hotkeys, disposition keys empty-pending no-ops, custom toggle, topmost board, clean zero exit and empty intact SQLite.")
        status_path=db.parent/"app.log"
        statuses=[line.split(",",1)[-1] for line in status_path.read_text("utf-8").splitlines() if ",ReplyWatch " in line] if status_path.exists() else []
        for status in statuses:
            print("NATIVE_REPLY_STATUS:",status)
        if not statuses:
            print("NATIVE_REPLY_STATUS: no status recorded before shutdown; no native fallback conclusion")
    finally:
        for p in (second, first):
            if p:
                if wait(p.hProcess, 0) == 258:
                    subprocess.run(["taskkill","/PID",str(p.pid),"/T","/F"],capture_output=True)
                close(p.hProcess)
