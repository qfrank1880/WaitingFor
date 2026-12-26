"""Run regression checks on a private desktop and retain the output for each DPR."""
import ctypes as C
from ctypes import wintypes as W
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

root=Path(__file__).resolve().parent
source=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else root.parent
assert (source/"main.py").is_file(), "Pass the source directory as the first argument."
pythonw=Path(sys.executable).with_name("pythonw.exe")
assert pythonw.is_file()
user=C.WinDLL("user32",use_last_error=True)
kernel=C.WinDLL("kernel32",use_last_error=True)
def api(dll,name,result,*types):
    function=getattr(dll,name)
    function.restype,function.argtypes=result,types
    return function

class Startup(C.Structure):
    _fields_=[("cb",W.DWORD),("lpReserved",W.LPWSTR),("lpDesktop",W.LPWSTR),("lpTitle",W.LPWSTR),
              *[(name,W.DWORD) for name in ("dwX","dwY","dwXSize","dwYSize","dwXCountChars","dwYCountChars","dwFillAttribute","dwFlags")],
              ("wShowWindow",W.WORD),("cbReserved2",W.WORD),("lpReserved2",C.c_void_p),
              ("hStdInput",W.HANDLE),("hStdOutput",W.HANDLE),("hStdError",W.HANDLE)]
class Process(C.Structure):
    _fields_=[("process",W.HANDLE),("thread",W.HANDLE),("pid",W.DWORD),("tid",W.DWORD)]

environment=os.environ.copy()
environment["QT_SCALE_FACTOR"]="1"
probe=subprocess.run([sys.executable,"-B","-c",
                      "from PySide6.QtWidgets import QApplication; a=QApplication([]); print(a.primaryScreen().devicePixelRatio())"],
                     env=environment,capture_output=True,text=True,check=True)
baseline=float(probe.stdout.strip())
name="WaitingFor-BatchOne-"+uuid.uuid4().hex
desktop=api(user,"CreateDesktopW",W.HANDLE,W.LPCWSTR,W.LPCWSTR,C.c_void_p,W.DWORD,W.DWORD,C.c_void_p)(name,None,None,0,0xF01FF,None)
assert desktop
assert api(user,"SetThreadDesktop",W.BOOL,W.HANDLE)(desktop)
create=api(kernel,"CreateProcessW",W.BOOL,W.LPCWSTR,W.LPWSTR,C.c_void_p,C.c_void_p,W.BOOL,W.DWORD,C.c_void_p,W.LPCWSTR,C.POINTER(Startup),C.POINTER(Process))
wait=api(kernel,"WaitForSingleObject",W.DWORD,W.HANDLE,W.DWORD)
close=api(kernel,"CloseHandle",W.BOOL,W.HANDLE)
profile=tempfile.TemporaryDirectory(prefix="isolated-profile-",dir=root)
original_profile=os.environ.get("LOCALAPPDATA")
os.environ["LOCALAPPDATA"]=profile.name
try:
    cases=[
        ("check_batch_one.py",1.25,"run-1.25.log"),
        ("check_batch_one.py",1.5,"run-1.5.log"),
        ("check_second_batch.py",1.5,"second-batch.log"),
        ("check_custom_keys.py",1.5,"custom-keys.log"),
        ("check_sea_ui.py",1.5,"sea-ui.log"),
        ("check_reply_watch.py",1.5,"reply-watch.log"),
        ("check_source_jump.py",1.5,"source-jump.log"),
        ("check_reply_notice.py",1.5,"reply-notice.log"),
        ("check_reply_actions.py",1.5,"reply-actions.log"),
        ("check_pet.py",1.5,"pet.log"),
        ("check_edge.py",1.5,"messenger.log"),
    ]
    for script,ratio,filename in cases:
        os.environ["QT_SCALE_FACTOR"]=str(ratio/baseline)
        output=root/filename
        args=C.create_unicode_buffer(subprocess.list2cmdline([
            str(pythonw),"-B",str(root/script),str(source),str(output)]))
        startup=Startup()
        startup.cb=C.sizeof(startup)
        startup.lpDesktop="WinSta0\\"+name
        process=Process()
        assert create(str(pythonw),args,None,None,False,0,None,str(root),C.byref(startup),C.byref(process)),C.get_last_error()
        close(process.thread)
        try:
            if wait(process.process,180000 if script in ("check_edge.py","check_pet.py") else 40000)!=0:
                subprocess.run(["taskkill","/PID",str(process.pid),"/T","/F"],capture_output=True)
                raise AssertionError("Private desktop check timed out")
            code=W.DWORD()
            assert api(kernel,"GetExitCodeProcess",W.BOOL,W.HANDLE,C.POINTER(W.DWORD))(process.process,C.byref(code))
            print(output.read_text("utf-8"),end="")
            assert code.value==0,code.value
        finally:
            close(process.process)
finally:
    api(user,"CloseDesktop",W.BOOL,W.HANDLE)(desktop)
    if original_profile is None:
        os.environ.pop("LOCALAPPDATA",None)
    else:
        os.environ["LOCALAPPDATA"]=original_profile
    profile.cleanup()
