"""Exercise the actual one-file EXE on a private Win32 desktop."""
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid

root=Path(__file__).resolve().parent
exe=Path(sys.argv[1]).resolve()
user=c.WinDLL("user32",use_last_error=True)
kernel=c.WinDLL("kernel32",use_last_error=True)
def bind(dll, name, ret, *args):
    fn=getattr(dll,name); fn.restype=ret; fn.argtypes=args
    return fn

class Startup(c.Structure):
    _fields_=[("cb",w.DWORD),("lpReserved",w.LPWSTR),("lpDesktop",w.LPWSTR),("lpTitle",w.LPWSTR),
              *[(s,w.DWORD) for s in ("dwX","dwY","dwXSize","dwYSize","dwXCountChars","dwYCountChars","dwFillAttribute","dwFlags")],
              ("wShowWindow",w.WORD),("cbReserved2",w.WORD),("lpReserved2",c.c_void_p),
              *[(s,w.HANDLE) for s in ("hStdInput","hStdOutput","hStdError")]]
class Proc(c.Structure):
    _fields_=[("hProcess",w.HANDLE),("hThread",w.HANDLE),("pid",w.DWORD),("tid",w.DWORD)]

name="WaitingFor-Check-"+uuid.uuid4().hex
desktop=bind(user,"CreateDesktopW",w.HANDLE,w.LPCWSTR,w.LPCWSTR,c.c_void_p,w.DWORD,w.DWORD,c.c_void_p)(name,None,None,0,0xF01FF,None)
assert desktop and bind(user,"SetThreadDesktop",w.BOOL,w.HANDLE)(desktop)
create=bind(kernel,"CreateProcessW",w.BOOL,w.LPCWSTR,w.LPWSTR,c.c_void_p,c.c_void_p,w.BOOL,w.DWORD,c.c_void_p,w.LPCWSTR,c.POINTER(Startup),c.POINTER(Proc))
wait=bind(kernel,"WaitForSingleObject",w.DWORD,w.HANDLE,w.DWORD)
close=bind(kernel,"CloseHandle",w.BOOL,w.HANDLE)
find=bind(user,"FindWindowW",w.HWND,w.LPCWSTR,w.LPCWSTR)
visible=bind(user,"IsWindowVisible",w.BOOL,w.HWND)
def start():
    st=Startup(); st.cb=c.sizeof(st); st.lpDesktop="WinSta0\\"+name
    pr=Proc(); assert create(str(exe),None,None,None,False,0,None,str(root),c.byref(st),c.byref(pr)),c.get_last_error()
    close(pr.hThread); return pr
def until(predicate,seconds=20):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        value=predicate()
        if value: return value
        time.sleep(.05)
    raise AssertionError("timed out: "+str(predicate))

with tempfile.TemporaryDirectory(dir=root) as tmp:
    os.environ["LOCALAPPDATA"]=tmp
    first=start(); second=None
    try:
        db=Path(tmp)/"WaitingFor"/"waitingfor.sqlite3"
        until(lambda: db.exists() and db.stat().st_size>0)
        time.sleep(.65)
        assert not visible(find(None,"等回音")) and wait(first.hProcess,0)==258, "expected tray-only startup"
        second=start()
        until(lambda:wait(second.hProcess,0)==0)
        board=until(lambda: (h if (h:=find(None,"等回音")) and visible(h) else None))
        ex=bind(user,"GetWindowLongW",w.LONG,w.HWND,c.c_int)(board,-20)
        assert (ex&0x80) and (ex&8) and not (ex&0x40000),hex(ex)
        tid=bind(user,"GetWindowThreadProcessId",w.DWORD,w.HWND,c.POINTER(w.DWORD))(board,None)
        assert bind(user,"PostMessageW",w.BOOL,w.HWND,w.UINT,w.WPARAM,w.LPARAM)(board,0x10,0,0)
        until(lambda:not visible(board))
        post=bind(user,"PostThreadMessageW",w.BOOL,w.DWORD,w.UINT,w.WPARAM,w.LPARAM)
        assert post(tid,0x312,0x5746,(ord("Q")<<16)|1)
        until(lambda:visible(board))
        assert post(tid,0x12,0,0)
        until(lambda:wait(first.hProcess,0)==0)
        exitcode=w.DWORD()
        assert bind(kernel,"GetExitCodeProcess",w.BOOL,w.HANDLE,c.POINTER(w.DWORD))(first.hProcess,c.byref(exitcode))
        assert exitcode.value==0, exitcode.value
        with sqlite3.connect(db) as conn:
            assert conn.execute("PRAGMA integrity_check").fetchone()==("ok",)
        conn.close()
        print("Packaged EXE passed: tray-only startup, duplicate launch summons existing board, Win32 toolwindow/topmost, hide and WM_HOTKEY reopen, clean exit and database integrity.")
    finally:
        for p in (second,first):
            if p:
                if wait(p.hProcess,0)==258:
                    subprocess.run(["taskkill","/PID",str(p.pid),"/T","/F"],capture_output=True)
                close(p.hProcess)
