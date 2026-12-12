import time

import vgamepad as vg

B = vg.XUSB_BUTTON
BUTTONS = {
    "A (interact)": B.XUSB_GAMEPAD_B,
    "B (sprint)": B.XUSB_GAMEPAD_A,
    "X (jump)": B.XUSB_GAMEPAD_Y,
    "Y (attack)": B.XUSB_GAMEPAD_X,
    "L (rune)": B.XUSB_GAMEPAD_LEFT_SHOULDER,
    "R (throw)": B.XUSB_GAMEPAD_RIGHT_SHOULDER,
    "+ (inventory)": B.XUSB_GAMEPAD_START,
    "- (map)": B.XUSB_GAMEPAD_BACK,
    "Left stick click (crouch)": B.XUSB_GAMEPAD_LEFT_THUMB,
    "Right stick click (scope)": B.XUSB_GAMEPAD_RIGHT_THUMB,
    "D-pad up": B.XUSB_GAMEPAD_DPAD_UP,
    "D-pad down": B.XUSB_GAMEPAD_DPAD_DOWN,
    "D-pad left": B.XUSB_GAMEPAD_DPAD_LEFT,
    "D-pad right": B.XUSB_GAMEPAD_DPAD_RIGHT,
}


def release(pad):
    pad.reset()
    pad.update()


def bind(pad):
    steps = [(name, lambda o=out: pad.press_button(button=o))
             for name, out in BUTTONS.items()]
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


def main():
    pad = vg.VX360Gamepad()
    try:
        bind(pad)
    finally:
        release(pad)


if __name__ == "__main__":
    main()
