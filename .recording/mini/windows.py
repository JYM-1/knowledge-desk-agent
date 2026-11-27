import ctypes
from ctypes import wintypes

user32 = ctypes.windll.user32
EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

TARGET_PID = 1936
WS_EX_TOPMOST = 0x00000008


def info(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    title = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, title, 256)
    cls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls, 256)
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    ex = user32.GetWindowLongW(hwnd, -20)
    return {
        "hwnd": hwnd,
        "pid": pid.value,
        "title": title.value,
        "class": cls.value,
        "visible": bool(user32.IsWindowVisible(hwnd)),
        "iconic": bool(user32.IsIconic(hwnd)),
        "topmost": bool(ex & WS_EX_TOPMOST),
        "rect": (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top),
    }


fg = user32.GetForegroundWindow()
print("FOREGROUND", info(fg))

rows = []


@EnumWindowsProc
def callback(hwnd, _):
    row = info(hwnd)
    if row["pid"] == TARGET_PID or row["hwnd"] == fg:
        rows.append(row)
    return True


user32.EnumWindows(callback, 0)
for row in rows:
    print(row)
