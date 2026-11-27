import ctypes
import time
from ctypes import wintypes

user32 = ctypes.windll.user32
h = 657658
print("IsWindow", user32.IsWindow(h))
print("IsVisible", user32.IsWindowVisible(h))
print("IsIconic", user32.IsIconic(h))
print("IsZoomed", user32.IsZoomed(h))
print("ShowWindow(restore)", user32.ShowWindow(h, 9))
time.sleep(0.8)
print("ShowWindow(max)", user32.ShowWindow(h, 3))
time.sleep(1.2)
print("foreground", user32.SetForegroundWindow(h))
time.sleep(0.8)
rect = wintypes.RECT()
user32.GetWindowRect(h, ctypes.byref(rect))
print("rect", rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
print("IsVisible", user32.IsWindowVisible(h), "IsIconic", user32.IsIconic(h), "IsZoomed", user32.IsZoomed(h))
