import ctypes
import math
import sys
import time
from ctypes import wintypes

import numpy as np

import camhunt as ch
import camscan as cs
import camtest as ct

SENS = 0.004
PITCH_LIMIT = math.radians(70)
SMOOTH = 0.025
F2, F10 = 0x71, 0x79

user32 = ctypes.WinDLL("user32")
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]


def down(key):
    return bool(user32.GetAsyncKeyState(key) & 0x8000)


def game_window():
    hwnd = user32.GetForegroundWindow()
    title = ctypes.create_unicode_buffer(300)
    user32.GetWindowTextW(hwnd, title, 300)
    return hwnd if "TitleId" in title.value else None


def angles(handle, addr):
    a = ch.floats(handle, addr, 24)
    if len(a) < 6 or not np.isfinite(a).all():
        return None
    v = a[:3] - a[3:]
    d = float(np.linalg.norm(v))
    if not 0.3 < d < 80:
        return None
    return math.atan2(v[0], v[2]), math.asin(max(-1.0, min(1.0, v[1] / d)))


def orbit(handle, write, addr, yaw, pitch, focus):
    a = ch.floats(handle, addr, 24)
    if len(a) < 6 or not np.isfinite(a).all():
        return
    at = a[3:]
    if np.linalg.norm(at - focus) > 5:
        return
    d = float(np.linalg.norm(a[:3] - at))
    if 0.3 < d < 80:
        direction = np.array([math.cos(pitch) * math.sin(yaw), math.sin(pitch),
                              math.cos(pitch) * math.cos(yaw)])
        write(addr, at + d * direction)


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: py mousecam.py 0x3a1cc7c4")
    user32.SetProcessDPIAware()
    handle, base, spans = cs.attach()
    matrix = base + int(sys.argv[1], 16)
    write = ct.writer()
    cs.countdown(8, "Save first. Click Cemu, stand in the open and do not touch anything.")
    eye, forward = ch.camera(handle, matrix)
    pairs = ct.find_pairs(handle, spans, eye, forward)
    ct.SECONDS = 0.4
    print(f"Testing {len(pairs)} positions...")
    movers = []
    for addr in pairs:
        eye, forward = ch.camera(handle, matrix)
        if ct.try_write(handle, write, matrix, [addr], pairs, eye, forward) > 5:
            movers.append(addr)
    if not movers:
        sys.exit("Nothing moved the camera. Run camfind.py again.")
    print(f"{len(movers)} found. F2 = mouse camera on/off, F10 = quit.")

    on = capturing = was_f2 = False
    target = shown = None
    last = time.monotonic()
    ctypes.WinDLL("winmm").timeBeginPeriod(1)
    while not down(F10):
        f2 = down(F2)
        if f2 and not was_f2:
            on = not on
            print("ON" if on else "OFF")
        was_f2 = f2
        hwnd = game_window() if on else None
        if not hwnd:
            capturing, target = False, None
            time.sleep(0.02)
            continue

        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        cx, cy = (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        dx, dy = (point.x - cx, point.y - cy) if capturing else (0, 0)
        user32.SetCursorPos(cx, cy)
        capturing = True

        now = time.monotonic()
        dt, last = min(0.05, now - last), now
        if target is None:
            target = shown = angles(handle, movers[0])
        if target:
            yaw = target[0] - dx * SENS
            pitch = max(-PITCH_LIMIT, min(PITCH_LIMIT, target[1] + dy * SENS))
            target = (yaw, pitch)
            blend = 1 - math.exp(-dt / SMOOTH)
            shown = tuple(s + (t - s) * blend for s, t in zip(shown, target))
            focus = ch.floats(handle, movers[0] + 12, 12)
            if len(focus) == 3:
                for addr in pairs:
                    orbit(handle, write, addr, *shown, focus)
        time.sleep(0.001)


if __name__ == "__main__":
    main()