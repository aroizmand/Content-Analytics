"""Give the dashboard's Edge app window the app's own taskbar identity (Windows only).

An `msedge --app=` window belongs to Edge, so Windows shows Edge's logo and groups it with
the browser. After the window opens we set, on that window only:
  - System.AppUserModel.ID = AUMID, the same ID as the Start menu / Desktop shortcuts, so the
    taskbar groups it under Content Analytics and shows the shortcut's icon;
  - RelaunchCommand / RelaunchDisplayNameResource / RelaunchIconResource, so "Pin to taskbar"
    pins Content Analytics (not Edge);
  - WM_SETICON, so the title bar and Alt+Tab show the app icon.
Pure ctypes, no extra packages. Everything is best effort: on failure the window still works.
"""
import ctypes
import os
import time
import uuid
from ctypes import wintypes

AUMID = "ContentAnalytics.App"  # must match AppUserModelID of the shortcuts in packaging/installer.iss

_PKEY_FMTID = "{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"  # System.AppUserModel.*
_PID_RELAUNCH_COMMAND, _PID_RELAUNCH_ICON, _PID_RELAUNCH_NAME, _PID_ID = 2, 3, 4, 5
_IID_IPROPERTYSTORE = "{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}"
_VT_LPWSTR = 31


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class _PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", _GUID), ("pid", wintypes.DWORD)]


class _PROPVARIANT(ctypes.Structure):  # 24 bytes on x64: vt + 3 reserved WORDs + 16-byte union
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort),
                ("r3", ctypes.c_ushort), ("pwszVal", ctypes.c_wchar_p), ("pad", ctypes.c_void_p)]


def _guid(s: str) -> _GUID:
    return _GUID.from_buffer_copy(uuid.UUID(s).bytes_le)


def _set_props(hwnd: int, values: dict[int, str]) -> bool:
    store = ctypes.c_void_p()
    iid = _guid(_IID_IPROPERTYSTORE)
    if ctypes.windll.shell32.SHGetPropertyStoreForWindow(hwnd, ctypes.byref(iid), ctypes.byref(store)) != 0:
        return False
    vtbl = ctypes.cast(store, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    set_value = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_PROPERTYKEY),
                                   ctypes.POINTER(_PROPVARIANT))(vtbl[6])
    commit = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vtbl[7])
    release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])
    ok = True
    try:
        for pid, text in values.items():  # relaunch properties first, the ID last (as Windows expects)
            key = _PROPERTYKEY(_guid(_PKEY_FMTID), pid)
            pv = _PROPVARIANT(vt=_VT_LPWSTR, pwszVal=text)
            ok &= set_value(store, ctypes.byref(key), ctypes.byref(pv)) >= 0
        ok &= commit(store) >= 0
    finally:
        release(store)
    return ok


def _set_icon(hwnd: int, ico_path: str) -> None:
    user32 = ctypes.windll.user32
    user32.LoadImageW.restype = wintypes.HANDLE
    for which, size in ((1, 32), (0, 16)):  # ICON_BIG, ICON_SMALL
        h = user32.LoadImageW(None, ico_path, 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
        if h:
            user32.SendMessageW(wintypes.HWND(hwnd), 0x80, which, wintypes.LPARAM(h))  # WM_SETICON


def _process_name(hwnd: int) -> str:
    pid = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buf))
        ok = ctypes.windll.kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size))
        return os.path.basename(buf.value).lower() if ok else ""
    finally:
        ctypes.windll.kernel32.CloseHandle(h)


def _app_windows(markers: tuple[str, ...]) -> list[int]:
    """Visible top-level Edge windows whose title shows the dashboard."""
    user32 = ctypes.windll.user32
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if cls.value != "Chrome_WidgetWin_1":
            return True
        title = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, title, 512)
        # App windows have no " - Microsoft Edge" suffix; normal browser windows do (never touch those).
        if (any(m in title.value for m in markers) and "Microsoft" not in title.value[-24:]
                and _process_name(hwnd) == "msedge.exe"):
            found.append(hwnd)
        return True

    user32.EnumWindows(each, 0)
    return found


def brand_app_window(relaunch_command: str, ico_path: str, markers: tuple[str, ...],
                     display_name: str, timeout: float = 25.0) -> int:
    """Wait for the dashboard window(s) to appear, then brand them. Returns how many were branded."""
    if os.name != "nt":
        return 0
    deadline, done = time.time() + timeout, set()
    props = {_PID_RELAUNCH_COMMAND: relaunch_command, _PID_RELAUNCH_NAME: display_name,
             _PID_RELAUNCH_ICON: f"{ico_path},0", _PID_ID: AUMID}
    while time.time() < deadline:
        for hwnd in _app_windows(markers):
            if hwnd not in done and _set_props(hwnd, props):
                _set_icon(hwnd, ico_path)
                done.add(hwnd)
        if done:
            # Edge can swap the icon when the page's favicon loads: re-apply briefly, then stop.
            time.sleep(2)
            for hwnd in done:
                _set_icon(hwnd, ico_path)
            break
        time.sleep(0.25)
    return len(done)


def read_aumid(hwnd: int) -> str | None:
    """For tests/diagnostics: the AppUserModel.ID currently set on a window."""
    store = ctypes.c_void_p()
    iid = _guid(_IID_IPROPERTYSTORE)
    if ctypes.windll.shell32.SHGetPropertyStoreForWindow(hwnd, ctypes.byref(iid), ctypes.byref(store)) != 0:
        return None
    vtbl = ctypes.cast(store, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    get_value = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_PROPERTYKEY),
                                   ctypes.POINTER(_PROPVARIANT))(vtbl[5])
    release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])
    try:
        pv = _PROPVARIANT()
        key = _PROPERTYKEY(_guid(_PKEY_FMTID), _PID_ID)
        return pv.pwszVal if get_value(store, ctypes.byref(key), ctypes.byref(pv)) >= 0 and pv.vt == _VT_LPWSTR else None
    finally:
        release(store)
