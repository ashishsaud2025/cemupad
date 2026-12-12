import ctypes
import sys
import time
from ctypes import wintypes

import vgamepad as vg

SENS_X, SENS_Y = 0.035, 0.035
MIN_TILT = 0.20

B = vg.XUSB_BUTTON
BUTTONS = {
    "A (interact)":   (B.XUSB_GAMEPAD_B, [ord("E")]),
    "B (sprint)":     (B.XUSB_GAMEPAD_A, [0x10]),
    "X (jump)":       (B.XUSB_GAMEPAD_Y, [0x20]),
    "Y (attack)":     (B.XUSB_GAMEPAD_X, [0x01]),
    "L (rune)":       (B.XUSB_GAMEPAD_LEFT_SHOULDER, [ord("Q")]),
    "R (throw)":      (B.XUSB_GAMEPAD_RIGHT_SHOULDER, [ord("R")]),
    "+ (inventory)":  (B.XUSB_GAMEPAD_START, [0x09]),
    "- (map)":        (B.XUSB_GAMEPAD_BACK, [ord("M")]),
    "Left stick click (crouch)": (B.XUSB_GAMEPAD_LEFT_THUMB, [ord("C")]),
    "Right stick click (scope)": (B.XUSB_GAMEPAD_RIGHT_THUMB, [0x04]),
    "D-pad up":       (B.XUSB_GAMEPAD_DPAD_UP, [ord("1")]),
    "D-pad down":     (B.XUSB_GAMEPAD_DPAD_DOWN, [ord("2")]),
    "D-pad left":     (B.XUSB_GAMEPAD_DPAD_LEFT, [ord("3")]),
    "D-pad right":    (B.XUSB_GAMEPAD_DPAD_RIGHT, [ord("4")]),
}
ZL_KEY, ZR_KEY = 0x02, ord("F")

user32 = ctypes.WinDLL("user32")
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]


def down(key):
    return bool(user32.GetAsyncKeyState(key) & 0x8000)


def tilt(delta, sens):
    if delta == 0:
        return 0.0
    size = min(1.0, MIN_TILT + abs(delta) * sens)
    return size if delta > 0 else -size


def release(pad):
    pad.reset()
    pad.update()


def bind(pad):
    steps = [(name, lambda o=out: pad.press_button(button=o))
             for name, (out, _) in BUTTONS.items()]
    steps += [
        ("ZL", lambda: pad.left_trigger_float(1.0)),
        ("ZR", lambda: pad.right_trigger_float(1.0)),
    ]
    for label, stick in (("Left", pad.left_joystick_float),
                         ("Right", pad.right_joystick_float)):
        for way, x, y in (("up", 0, 1), ("down", 0, -1),
                          ("left", -1, 0), ("right", 1, 0)):
            steps.append((f"{label} stick {way}",
                          lambda s=stick, x=x, y=y: s(x, y)))

    for name, press in steps:
        input(f"\nNext: {name}. Press Enter here, then click that field in Cemu.")
        time.sleep(4)
        press()
        pad.update()
        time.sleep(0.5)
        release(pad)
        print("sent")


def play(pad):
    print("Ctrl+C to quit.")
    capturing = False
    while True:
        hwnd = user32.GetForegroundWindow()
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        cx, cy = (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        dx, dy = (point.x - cx, point.y - cy) if capturing else (0, 0)
        user32.SetCursorPos(cx, cy)
        capturing = True

        pad.reset()
        for out, keys in BUTTONS.values():
            if any(down(k) for k in keys):
                pad.press_button(button=out)
        pad.left_trigger_float(1.0 if down(ZL_KEY) else 0.0)
        pad.right_trigger_float(1.0 if down(ZR_KEY) else 0.0)

        x = down(ord("D")) - down(ord("A"))
        y = down(ord("W")) - down(ord("S"))
        scale = 0.707 if x and y else 1.0
        pad.left_joystick_float(x * scale, y * scale)
        pad.right_joystick_float(tilt(dx, SENS_X), tilt(-dy, SENS_Y))
        pad.update()
        time.sleep(1 / 60)


def main():
    user32.SetProcessDPIAware()
    ctypes.WinDLL("winmm").timeBeginPeriod(1)
    pad = vg.VX360Gamepad()
    try:
        if sys.argv[1:] == ["bind"]:
            bind(pad)
        else:
            play(pad)
    finally:
        release(pad)


if __name__ == "__main__":
    main()
