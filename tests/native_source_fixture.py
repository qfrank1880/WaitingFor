"""Synthetic window for the isolated desktop test; no user applications."""
import ctypes as C
from ctypes import wintypes as W
import json
import os
from pathlib import Path
import sys

user=C.WinDLL("user32");kernel=C.WinDLL("kernel32")
def bind(dll,name,result,*args):
    function=getattr(dll,name);function.restype,function.argtypes=result,args;return function
callback=C.WINFUNCTYPE(C.c_ssize_t,W.HWND,W.UINT,W.WPARAM,W.LPARAM)
default=bind(user,"DefWindowProcW",C.c_ssize_t,W.HWND,W.UINT,W.WPARAM,W.LPARAM)
@callback
def procedure(hwnd,message,wparam,lparam):
    if message==2:
        user.PostQuitMessage(0)
        return 0
    return default(hwnd,message,wparam,lparam)
class WindowClass(C.Structure):
    _fields_=[("style",W.UINT),("procedure",callback),("class_extra",C.c_int),("window_extra",C.c_int),
              ("instance",W.HINSTANCE),("icon",W.HICON),("cursor",W.HANDLE),("background",W.HBRUSH),
              ("menu",W.LPCWSTR),("name",W.LPCWSTR)]
instance=bind(kernel,"GetModuleHandleW",W.HMODULE,W.LPCWSTR)(None)
window_class=WindowClass();window_class.procedure=procedure;window_class.instance=instance
window_class.name="WaitingForSyntheticOrigin"
assert bind(user,"RegisterClassW",W.WORD,C.POINTER(WindowClass))(C.byref(window_class))
create=bind(user,"CreateWindowExW",W.HWND,W.DWORD,W.LPCWSTR,W.LPCWSTR,W.DWORD,C.c_int,C.c_int,C.c_int,C.c_int,W.HWND,W.HMENU,W.HINSTANCE,C.c_void_p)
hwnd=create(0,window_class.name,"SIMULATED_NATIVE_SOURCE",0x00CF0000,10,10,300,200,None,None,instance,None)
assert hwnd
bind(user,"ShowWindow",W.BOOL,W.HWND,C.c_int)(hwnd,4)
Path(sys.argv[1]).write_text(json.dumps({"hwnd":int(hwnd),"pid":os.getpid()}),"utf-8")
message=W.MSG()
get=bind(user,"GetMessageW",W.BOOL,C.POINTER(W.MSG),W.HWND,W.UINT,W.UINT)
translate=bind(user,"TranslateMessage",W.BOOL,C.POINTER(W.MSG))
dispatch=bind(user,"DispatchMessageW",C.c_ssize_t,C.POINTER(W.MSG))
while get(C.byref(message),None,0,0)>0:
    translate(C.byref(message));dispatch(C.byref(message))
