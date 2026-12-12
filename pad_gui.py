import atexit
import ctypes
import json
import math
import sys
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path

import vgamepad as vg
from pynput import mouse

HERE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).parent
PROFILE = HERE / "keyboard.json"
F8, ESC = 0x77, 0x1B
MOD_EXE = HERE / "mousecam" / "mousecam-companion.exe"
MOD_CONFIG = HERE / "mousecam" / "mousecam_config.json"
MOD_SETTINGS = {
    "sensitivity_x": ("Horizontal sensitivity", 1.0, 5.0),
    "sensitivity_y": ("Vertical sensitivity", 1.0, 5.0),
    "use_independent_sens": ("Separate vertical sensitivity", False, None),
    "full_orbit_camera": ("Full orbit camera", True, None),
    "magnesis_enabled": ("Mouse controls Magnesis", True, None),
    "magnesis_sensitivity": ("Magnesis sensitivity", 1.0, 2.0),
    "magnesis_pull_sensitivity": ("Magnesis pull sensitivity", 1.0, 2.0),
}
MIN_TILT = 0.20

B = vg.XUSB_BUTTON
ACTIONS = {
    "up": ("Move forward", None, ord("W")),
    "down": ("Move back", None, ord("S")),
    "left": ("Move left", None, ord("A")),
    "right": ("Move right", None, ord("D")),
    "a": ("Interact (A)", B.XUSB_GAMEPAD_B, ord("E")),
    "b": ("Sprint / cancel (B)", B.XUSB_GAMEPAD_A, 0x10),
    "x": ("Jump (X)", B.XUSB_GAMEPAD_Y, 0x20),
    "y": ("Attack (Y)", B.XUSB_GAMEPAD_X, 0x01),
    "zl": ("Lock-on (ZL)", "zl", 0x04),
    "zl2": ("Shield (ZL)", "zl", ord("Q")),
    "zr": ("Bow (ZR)", "zr", 0x02),
    "l": ("Use rune (L)", B.XUSB_GAMEPAD_LEFT_SHOULDER, ord("G")),
    "r": ("Throw weapon (R)", B.XUSB_GAMEPAD_RIGHT_SHOULDER, ord("R")),
    "plus": ("Inventory (+)", B.XUSB_GAMEPAD_START, 0x09),
    "minus": ("Map (-)", B.XUSB_GAMEPAD_BACK, ord("M")),
    "ls": ("Crouch (left stick click)", B.XUSB_GAMEPAD_LEFT_THUMB, ord("C")),
    "rs": ("Scope (right stick click)", B.XUSB_GAMEPAD_RIGHT_THUMB, ord("V")),
    "d1": ("D-pad up", B.XUSB_GAMEPAD_DPAD_UP, ord("1")),
    "d2": ("D-pad down", B.XUSB_GAMEPAD_DPAD_DOWN, ord("2")),
    "d3": ("D-pad left", B.XUSB_GAMEPAD_DPAD_LEFT, ord("3")),
    "d4": ("D-pad right", B.XUSB_GAMEPAD_DPAD_RIGHT, ord("4")),
}
NAMES = {0: "(none)", 1: "Left click", 2: "Right click", 4: "Middle click",
         5: "Mouse 4", 6: "Mouse 5", 8: "Backspace", 9: "Tab", 13: "Enter",
         16: "Shift", 17: "Ctrl", 18: "Alt", 20: "Caps Lock", 32: "Space",
         37: "Left arrow", 38: "Up arrow", 39: "Right arrow", 40: "Down arrow"}

user32 = ctypes.WinDLL("user32")
kernel32 = ctypes.WinDLL("kernel32")
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.CreateCursor.restype = wintypes.HANDLE
user32.CreateCursor.argtypes = [wintypes.HINSTANCE] + [ctypes.c_int] * 4 + [ctypes.c_void_p] * 2
user32.SetSystemCursor.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


def down(key):
    return key != 0 and bool(user32.GetAsyncKeyState(key) & 0x8000)


def key_name(key):
    if key in NAMES:
        return NAMES[key]
    if 48 <= key <= 90:
        return chr(key)
    return f"Key {key}"


def show_cursor():
    user32.SystemParametersInfoW(0x57, 0, None, 0)


def hide_cursor():
    and_mask = (ctypes.c_ubyte * 128)(*[0xFF] * 128)
    xor_mask = (ctypes.c_ubyte * 128)()
    for cursor_id in (32512, 32513, 32649):
        blank = user32.CreateCursor(None, 0, 0, 32, 32, and_mask, xor_mask)
        user32.SetSystemCursor(blank, cursor_id)


def game_window():
    hwnd = user32.GetForegroundWindow()
    title = ctypes.create_unicode_buffer(300)
    user32.GetWindowTextW(hwnd, title, 300)
    if "TitleId" not in title.value:
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    handle = kernel32.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return None
    path = ctypes.create_unicode_buffer(520)
    size = wintypes.DWORD(520)
    ok = kernel32.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
    kernel32.CloseHandle(handle)
    return hwnd if ok and path.value.lower().endswith("\\cemu.exe") else None


class App:
    def __init__(self, root):
        self.root = root
        self.pad = vg.VX360Gamepad()
        self.keys = {name: a[2] for name, a in ACTIONS.items()}
        sens, use_mod = 35, MOD_EXE.exists()
        try:
            saved = json.loads(PROFILE.read_text())
            self.keys.update({k: int(v) for k, v in saved["keys"].items() if k in ACTIONS})
            sens = int(saved["sens"])
            use_mod = bool(saved.get("mod", use_mod))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        self.enabled = self.capturing = self.was_f8 = self.armed = self.sending = False
        self.waiting = None
        self.use_mod = tk.BooleanVar(value=use_mod)
        self.notches, self.menu = 0, None
        self.vx = self.vy = self.last_time = 0.0
        mouse.Listener(on_scroll=self.on_scroll).start()

        root.title("Cemu Keyboard Controller")
        root.resizable(False, False)
        self.status = tk.Button(root, width=40, command=self.toggle)
        self.status.grid(row=0, column=0, columnspan=4, pady=8)

        self.buttons = {}
        for i, (name, action) in enumerate(ACTIONS.items()):
            row, col = i % 11 + 1, (i // 11) * 2
            tk.Label(root, text=action[0]).grid(row=row, column=col, sticky="w", padx=8)
            button = tk.Button(root, width=14, command=lambda n=name: self.change(n))
            button.grid(row=row, column=col + 1, padx=8, pady=1)
            self.buttons[name] = button

        tk.Label(root, text="Camera speed").grid(row=12, column=0, sticky="w", padx=8)
        self.sens = tk.Scale(root, from_=5, to=100, orient="horizontal", length=300,
                             command=lambda _: self.save())
        self.sens.set(sens)
        self.sens.grid(row=12, column=1, columnspan=3)

        tk.Label(root, text="Setting up Cemu: pick an input, press Send,\n"
                            "then click its box in Cemu within 4 seconds.").grid(
            row=13, column=0, columnspan=4, pady=(10, 2))
        self.bindable = {a[0]: n for n, a in ACTIONS.items() if a[1] is not None}
        for side in ("Left", "Right"):
            for way in ("up", "down", "left", "right"):
                self.bindable[f"{side} stick {way}"] = (side, way)
        self.choice = tk.StringVar(value=next(iter(self.bindable)))
        tk.OptionMenu(root, self.choice, *self.bindable).grid(row=14, column=0, columnspan=2)
        tk.Button(root, text="Send", width=10, command=self.send).grid(row=14, column=2)
        tk.Button(root, text="Reset keys", command=self.reset_keys).grid(row=14, column=3, pady=8)

        self.build_mod_panel()
        self.refresh()
        if use_mod and MOD_EXE.exists():
            root.after(500, self.start_mod)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.tick()

    def camera(self, dx, dy):
        now = time.monotonic()
        dt = min(0.05, max(0.001, now - self.last_time))
        self.last_time = now
        if dx * self.vx + dy * self.vy < 0:
            self.vx = self.vy = 0.0
        gain = self.sens.get() / 10000
        self.vx += dx * gain
        self.vy += dy * gain
        left = math.hypot(self.vx, self.vy)
        if left < 0.005:
            self.vx = self.vy = 0.0
            return 0.0, 0.0
        if left > 0.4:
            self.vx, self.vy = self.vx * 0.4 / left, self.vy * 0.4 / left
            left = 0.4
        size = MIN_TILT + (1 - MIN_TILT) * min(1.0, left / 0.04)
        x, y = self.vx / left * size, self.vy / left * size
        keep = max(0.0, left - dt) / left
        self.vx, self.vy = self.vx * keep, self.vy * keep
        return x, y

    def on_scroll(self, x, y, dx, dy):
        if self.capturing and dy:
            step = -1 if dy > 0 else 1
            self.notches = max(-20, min(20, self.notches + step))

    def wheel(self, held):
        now = time.monotonic()
        if self.menu is None:
            if not self.notches:
                return None
            shields = "d3" in held or "zl2" in held
            self.menu = (B.XUSB_GAMEPAD_DPAD_LEFT if shields
                         else B.XUSB_GAMEPAD_DPAD_RIGHT)
            self.next_step = now + 0.3
            self.pulse_end = 0
            self.close_at = now + 0.9
        if self.notches and now >= self.next_step:
            self.direction = 1 if self.notches > 0 else -1
            self.notches -= self.direction
            self.pulse_end = now + 0.08
            self.next_step = now + 0.16
            self.close_at = now + 0.6
        if not self.notches and now > self.close_at:
            self.menu = None
            return None
        self.pad.press_button(button=self.menu)
        return self.direction if now < self.pulse_end else 0

    def read_mod_config(self):
        try:
            data = json.loads(MOD_CONFIG.read_text())
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def build_mod_panel(self):
        panel = tk.LabelFrame(self.root, text="Mouse camera mod", padx=8, pady=8)
        panel.grid(row=0, column=4, rowspan=15, sticky="n", padx=8, pady=8)
        tk.Checkbutton(panel, text="Use the mod for the camera", variable=self.use_mod,
                       command=self.mod_toggled).pack(anchor="w")
        config = self.read_mod_config()
        self.mod_vars = {}
        for name, (label, default, top) in MOD_SETTINGS.items():
            value = config.get(name, default)
            if top is None:
                var = tk.BooleanVar(value=bool(value))
                tk.Checkbutton(panel, text=label, variable=var).pack(anchor="w")
            else:
                var = tk.DoubleVar(value=value)
                tk.Scale(panel, label=label, variable=var, from_=0.05,
                         to=max(top, var.get()), resolution=0.05,
                         orient="horizontal", length=220).pack(anchor="w")
            self.mod_vars[name] = var
        tk.Button(panel, text="Save settings and open mod", command=self.start_mod).pack(pady=8)
        self.mod_note = tk.Label(panel, wraplength=220, justify="left",
                                 text="In the mod window click Inject, then press F2 "
                                      "in game. After changing settings, re-inject.")
        self.mod_note.pack()

    def mod_toggled(self):
        self.release()
        self.save()

    def start_mod(self):
        if not MOD_EXE.exists():
            self.mod_note.config(text=f"Not found: {MOD_EXE}")
            return
        config = self.read_mod_config()
        config.update({n: v.get() for n, v in self.mod_vars.items()})
        config["scroll_helper"] = False
        try:
            MOD_CONFIG.write_text(json.dumps(config, indent=2))
        except OSError:
            self.mod_note.config(text="Could not save the mod settings.")
            return
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", str(MOD_EXE), None, str(MOD_EXE.parent), 1)

    def refresh(self):
        for name, button in self.buttons.items():
            button.config(text=key_name(self.keys[name]))
        self.status.config(text="ON  (F8 to turn off)" if self.enabled
                           else "OFF  (F8 to turn on)",
                           bg="#8fd18f" if self.enabled else "#e0e0e0")

    def save(self):
        try:
            PROFILE.write_text(json.dumps({"keys": self.keys, "sens": self.sens.get(),
                                          "mod": self.use_mod.get()}))
        except OSError:
            self.root.title("Could not save keyboard.json")

    def toggle(self):
        self.enabled = not self.enabled
        self.refresh()

    def change(self, name):
        self.refresh()
        self.waiting, self.armed = name, False
        self.buttons[name].config(text="Press a key...")

    def reset_keys(self):
        self.keys = {name: a[2] for name, a in ACTIONS.items()}
        self.save()
        self.refresh()

    def listen(self):
        pressed = [k for k in range(1, 256) if down(k)]
        if not self.armed:
            self.armed = not pressed
            return
        if not pressed:
            return
        key = min(pressed)
        if key != ESC and key != F8:
            for other in self.keys:
                if self.keys[other] == key:
                    self.keys[other] = 0
            self.keys[self.waiting] = key
            self.save()
        self.waiting = None
        self.refresh()

    def release(self):
        self.pad.reset()
        self.pad.update()
        self.notches, self.menu = 0, None
        self.vx = self.vy = 0.0
        if self.capturing:
            show_cursor()
            self.capturing = False

    def send(self):
        if self.sending:
            return
        self.sending, self.enabled = True, False
        self.release()
        self.refresh()
        target = self.bindable[self.choice.get()]

        def press():
            if isinstance(target, tuple):
                side, way = target
                x, y = {"up": (0, 1), "down": (0, -1),
                        "left": (-1, 0), "right": (1, 0)}[way]
                stick = (self.pad.left_joystick_float if side == "Left"
                         else self.pad.right_joystick_float)
                stick(x, y)
            else:
                self.output(ACTIONS[target][1])
            self.pad.update()
            self.root.after(500, done)

        def done():
            self.release()
            self.sending = False

        self.root.after(4000, press)

    def output(self, out):
        if out == "zl":
            self.pad.left_trigger_float(1.0)
        elif out == "zr":
            self.pad.right_trigger_float(1.0)
        else:
            self.pad.press_button(button=out)

    def tick(self):
        f8 = down(F8)
        if f8 and not self.was_f8 and not self.sending:
            self.toggle()
        self.was_f8 = f8
        if self.waiting:
            self.listen()
        hwnd = game_window() if self.enabled and not self.waiting else None
        if hwnd:
            self.play(hwnd)
        elif self.capturing:
            self.release()
        self.root.after(15, self.tick)

    def play(self, hwnd):
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        cx, cy = (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        dx, dy = (point.x - cx, point.y - cy) if self.capturing else (0, 0)
        mod = self.use_mod.get()
        if not self.capturing:
            if not mod:
                hide_cursor()
            self.capturing = True
        if not mod:
            user32.SetCursorPos(cx, cy)

        held = {name for name, key in self.keys.items() if down(key)}
        self.pad.reset()
        for name in held:
            if ACTIONS[name][1] is not None:
                self.output(ACTIONS[name][1])
        x = ("right" in held) - ("left" in held)
        y = ("up" in held) - ("down" in held)
        scale = 0.707 if x and y else 1.0
        self.pad.left_joystick_float(x * scale, y * scale)

        flick = self.wheel(held)
        if flick is None and mod:
            self.pad.right_joystick_float(0.0, 0.0)
        elif flick is None:
            self.pad.right_joystick_float(*self.camera(dx, -dy))
        else:
            self.pad.right_joystick_float(float(flick), 0.0)
        self.pad.update()

    def close(self):
        self.release()
        self.save()
        self.root.destroy()


if __name__ == "__main__":
    user32.SetProcessDPIAware()
    ctypes.WinDLL("winmm").timeBeginPeriod(1)
    show_cursor()
    atexit.register(show_cursor)
    App(tk.Tk())
    tk.mainloop()