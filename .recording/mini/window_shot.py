import ctypes
import time
from ctypes import wintypes

from PIL import ImageGrab

user32 = ctypes.windll.user32
h = wintypes.HWND(657658)
user32.ShowWindow(h, 9)
time.sleep(0.5)
user32.ShowWindow(h, 3)
user32.SetWindowPos(h, wintypes.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
time.sleep(1.2)
rect = wintypes.RECT()
user32.GetWindowRect(h, ctypes.byref(rect))
print("rect", rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
x = rect.left + 786
y = rect.top + 145
img = ImageGrab.grab(bbox=(x, y, x + 356, y + 760))
img.save(".recording/mini/region-check.png")
print("saved", img.size)
