import ctypes
import json
import shutil
import subprocess
import threading
import time
from ctypes import wintypes
from pathlib import Path

from PIL import Image

HWND = 657658
PHONE = (786, 145, 356, 760)
FRAME_DIR = Path(".recording/mini/frames-pw")
PW_RENDERFULLCONTENT = 0x00000002

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


def window_rect(hwnd):
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


def grab_phone(hwnd):
    left, top, width, height = window_rect(hwnd)
    if width < 800 or height < 600:
        raise RuntimeError(f"window too small: {width}x{height}")
    hdc = user32.GetWindowDC(hwnd)
    mem = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, width, height)
    gdi32.SelectObject(mem, bmp)
    user32.PrintWindow(hwnd, mem, PW_RENDERFULLCONTENT)
    info = BITMAPINFO()
    info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    info.bmiHeader.biWidth = width
    info.bmiHeader.biHeight = -height
    info.bmiHeader.biPlanes = 1
    info.bmiHeader.biBitCount = 32
    info.bmiHeader.biCompression = 0
    buf = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(mem, bmp, 0, height, buf, ctypes.byref(info), 0)
    image = Image.frombuffer("RGBA", (width, height), buf, "raw", "BGRA", 0, 1).convert("RGB")
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(hwnd, hdc)
    x, y, w, h = PHONE
    return image.crop((x, y, x + w, y + h))


def main():
    if FRAME_DIR.exists():
        shutil.rmtree(FRAME_DIR)
    FRAME_DIR.mkdir(parents=True)

    user32.ShowWindow(HWND, 9)
    time.sleep(0.5)
    user32.ShowWindow(HWND, 3)
    time.sleep(1.0)
    print("window", window_rect(HWND))

    prep = subprocess.run(
        ["node", ".recording/mini/prep-mini.js"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    print(prep.stdout.strip())
    if prep.returncode != 0:
        raise SystemExit(prep.stderr)

    stop = threading.Event()
    stamps = []
    started = time.time()

    def watchdog():
        while not stop.is_set():
            if user32.IsIconic(HWND):
                user32.ShowWindow(HWND, 9)
                user32.ShowWindow(HWND, 3)
            else:
                _, _, width, height = window_rect(HWND)
                if width < 1800 or height < 900:
                    user32.ShowWindow(HWND, 3)
            stop.wait(0.4)

    def capture():
        index = 0
        next_at = time.time()
        while not stop.is_set():
            try:
                frame = grab_phone(HWND)
                at = time.time() - started
                path = FRAME_DIR / f"f-{index:05d}.jpg"
                frame.save(path, quality=94)
                stamps.append({"file": path.name, "t": round(at, 3)})
                index += 1
            except Exception as error:
                print("frame error", error)
            next_at += 1 / 12
            delay = next_at - time.time()
            if delay > 0:
                time.sleep(delay)

    threading.Thread(target=watchdog, daemon=True).start()
    capture_thread = threading.Thread(target=capture, daemon=True)
    capture_thread.start()
    time.sleep(0.8)

    result = subprocess.run(
        ["node", ".recording/mini/record-mini.js"],
        capture_output=True,
        text=True,
        timeout=160,
    )
    print(result.stdout)
    if result.stderr:
        print(result.stderr)
    print("node exit", result.returncode)
    time.sleep(1.0)
    stop.set()
    capture_thread.join(timeout=10)
    (FRAME_DIR / "timestamps.json").write_text(json.dumps(stamps), encoding="utf-8")
    print("frames", len(stamps), "seconds", round(stamps[-1]["t"], 2) if stamps else 0)


if __name__ == "__main__":
    main()
