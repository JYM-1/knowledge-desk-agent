import ctypes
import subprocess
import time
from ctypes import wintypes
from pathlib import Path

import imageio_ffmpeg

HWND = 657658
WINDOW_REL_PHONE = (786, 145, 356, 760)
OUT = Path(".recording/mini/mini-raw.mp4")
LOG = Path(".recording/mini/record.log")

user32 = ctypes.windll.user32
h = wintypes.HWND(HWND)
user32.ShowWindow(h, 9)  # restore
time.sleep(0.6)
user32.ShowWindow(h, 3)  # maximize
user32.SetWindowPos(h, wintypes.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # topmost
user32.SetForegroundWindow(h)
time.sleep(1.2)

rect = wintypes.RECT()
user32.GetWindowRect(h, ctypes.byref(rect))
if rect.left < -10000 or rect.top < -10000:
    raise SystemExit(f"window is not visible: {rect.left},{rect.top}")
x = rect.left + WINDOW_REL_PHONE[0]
y = rect.top + WINDOW_REL_PHONE[1]
w, hh = WINDOW_REL_PHONE[2], WINDOW_REL_PHONE[3]
print("window", rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
print("record region", x, y, w, hh)

print("preparing chat page")
prep = subprocess.run(
    ["node", ".recording/mini/prep-mini.js"],
    capture_output=True,
    text=True,
    timeout=60,
)
print(prep.stdout)
if prep.stderr:
    print(prep.stderr)
if prep.returncode != 0:
    raise SystemExit(f"prep failed: {prep.returncode}")
time.sleep(1.0)

ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
cmd = [
    ffmpeg, "-y", "-f", "gdigrab", "-framerate", "15",
    "-offset_x", str(x), "-offset_y", str(y),
    "-video_size", f"{w}x{hh}", "-i", "desktop",
    "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
    "-pix_fmt", "yuv420p", "-t", "110", str(OUT),
]
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
time.sleep(1.5)

with LOG.open("w", encoding="utf-8") as log:
    result = subprocess.run(
        ["node", ".recording/mini/record-mini.js"],
        capture_output=True,
        text=True,
        timeout=130,
    )
    log.write("NODE EXIT " + str(result.returncode) + "\n")
    log.write("STDOUT\n" + result.stdout + "\nSTDERR\n" + result.stderr + "\n")
    print(result.stdout)
    if result.stderr:
        print(result.stderr)
    print("node exit", result.returncode)

time.sleep(1.0)
try:
    if proc.stdin:
        proc.stdin.write(b"q")
        proc.stdin.flush()
    proc.wait(timeout=15)
except Exception:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()
user32.SetWindowPos(h, wintypes.HWND(-2), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # not topmost
print("video", OUT.exists(), OUT.stat().st_size if OUT.exists() else 0)
