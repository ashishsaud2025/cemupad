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

import modbridge

HERE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).parent
PROFILE = HERE / "keyboard.json"
F8, ESC = 0x77, 0x1B
LEGACY_CONFIG = HERE / "mousecam" / "mousecam_config.json"
SPEEDS = ["Vanilla", "Extended", "Unlimited"]
CHECKS = [
    ("full_orbit_camera", "Full orbit camera"),
    ("use_independent_sens", "Separate vertical sensitivity"),
    ("magnesis_enabled", "Mouse controls Magnesis"),
    ("use_independent_magne_sens", "Separate vertical Magnesis sensitivity"),
    ("cemu_experimental", "Cemu Experimental build"),
]
SLIDERS = [
    ("sensitivity_x", "Camera sensitivity", 0.1, 10.0, 0.1),
    ("sensitivity_y", "Vertical sensitivity", 0.1, 10.0, 0.1),
    ("magnesis_sensitivity", "Magnesis sensitivity", 0.05, 2.0, 0.05),
    ("magnesis_sensitivity_y", "Magnesis vertical sensitivity", 0.05, 2.0, 0.05),
    ("magnesis_pull_sensitivity", "Magnesis pull sensitivity", 1.0, 10.0, 0.5),
]
FIRST_PERSON = [
    ("fps_magne_eye_height", "Eye height", -2.0, 5.0, 0.05),
    ("fps_magne_offset_forward", "Forward offset", -5.0, 5.0, 0.05),
    ("fps_magne_offset_side", "Side offset", -5.0, 5.0, 0.05),
]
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
        self.bridge = modbridge.Bridge(modbridge.find_dll(HERE))
        sens, use_mod, auto = 35, self.bridge.dll is not None, False
        saved = {}
        try:
            saved = json.loads(PROFILE.read_text())
            self.keys.update({k: int(v) for k, v in saved["keys"].items() if k in ACTIONS})
            sens = int(saved["sens"])
            use_mod = bool(saved.get("mod", use_mod))
            auto = bool(saved.get("auto_inject", auto))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        self.load_mod_settings(saved)
        self.auto_inject = tk.BooleanVar(value=auto)
        self.seen_pid, self.auto_tried, self.poll_at = 0, False, 0.0
        self.hidden = False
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

    def load_mod_settings(self, saved):
        settings = dict(modbridge.DEFAULTS)
        try:
            old = json.loads(LEGACY_CONFIG.read_text())
            settings.update({k: old[k] for k in settings if k in old})
        except (OSError, ValueError, TypeError):
            pass
        stored = saved.get("mod_settings")
        if isinstance(stored, dict):
            settings.update({k: stored[k] for k in settings if k in stored})
        self.bridge.settings = settings

    def build_mod_panel(self):
        panel = tk.LabelFrame(self.root, text="Mouse camera mod", padx=8, pady=8)
        panel.grid(row=0, column=4, rowspan=15, sticky="n", padx=8, pady=8)
        tk.Checkbutton(panel, text="Use the mod for the camera", variable=self.use_mod,
                       command=self.mod_toggled).pack(anchor="w")
        tk.Checkbutton(panel, text="Inject when Cemu starts", variable=self.auto_inject,
                       command=self.save).pack(anchor="w")
        self.mod_status = tk.Label(panel, justify="left", anchor="w", width=36, height=5)
        self.mod_status.pack(anchor="w", pady=4)
        row = tk.Frame(panel)
        row.pack()
        self.inject_button = tk.Button(row, text="Inject", width=8, command=self.inject_clicked)
        self.inject_button.pack(side="left", padx=2)
        tk.Button(row, text="Camera on/off", command=lambda: self.bridge.request("req_toggle")
                  ).pack(side="left", padx=2)
        tk.Button(row, text="Rescan", command=lambda: self.bridge.request("req_reset")
                  ).pack(side="left", padx=2)
        self.admin_button = tk.Button(panel, text="Restart as administrator",
                                      command=modbridge.restart_as_admin)
        self.admin_row = row

        self.mod_vars = {}
        settings = self.bridge.settings
        for name, label in CHECKS:
            var = tk.BooleanVar(value=bool(settings[name]))
            tk.Checkbutton(panel, text=label, variable=var).pack(anchor="w")
            self.watch(name, var)
        for name, label, low, high, step in SLIDERS:
            self.slider(panel, name, label, low, high, step)

        self.speed = tk.StringVar(value=SPEEDS[max(0, min(2, int(settings["magnesis_speed_mode"])))])
        line = tk.Frame(panel)
        line.pack(anchor="w", pady=2)
        tk.Label(line, text="Magnesis speed").pack(side="left")
        tk.OptionMenu(line, self.speed, *SPEEDS, command=self.speed_chosen).pack(side="left", padx=6)

        self.first_person = tk.Frame(panel)
        var = tk.BooleanVar(value=bool(settings["fps_magnesis"]))
        self.first_person_check = tk.Checkbutton(panel, text="First person Magnesis", variable=var,
                                                 command=self.show_first_person)
        self.first_person_check.pack(anchor="w")
        self.watch("fps_magnesis", var)
        for name, label, low, high, step in FIRST_PERSON:
            self.slider(self.first_person, name, label, low, high, step)
        self.show_first_person()

        self.log_box = tk.Text(panel, height=6, width=40, wrap="word", state="disabled")
        self.log_box.pack(pady=(8, 0))

    def watch(self, name, var):
        self.mod_vars[name] = var
        var.trace_add("write", lambda *_: self.mod_changed(name))

    def slider(self, parent, name, label, low, high, step):
        var = tk.DoubleVar(value=float(self.bridge.settings[name]))
        tk.Scale(parent, label=label, variable=var, from_=low, to=high, resolution=step,
                 orient="horizontal", length=240).pack(anchor="w")
        self.watch(name, var)

    def show_first_person(self):
        if self.mod_vars["fps_magnesis"].get():
            self.first_person.pack(anchor="w", after=self.first_person_check)
        else:
            self.first_person.pack_forget()

    def speed_chosen(self, choice):
        self.bridge.settings["magnesis_speed_mode"] = SPEEDS.index(choice)
        self.bridge.push()
        self.save()

    def mod_changed(self, name):
        try:
            value = self.mod_vars[name].get()
        except tk.TclError:
            return
        self.bridge.settings[name] = value
        self.bridge.push()
        if name == "cemu_experimental":
            self.bridge.request("req_reset")
        self.save()

    def mod_toggled(self):
        self.release()
        self.save()

    def log(self, text):
        self.log_box.config(state="normal")
        self.log_box.insert("end", text + "\n")
        self.log_box.delete("1.0", "end - 61 lines")
        self.log_box.see("end")
        self.log_box.config(state="disabled")

    def do_inject(self):
        error = self.bridge.inject()
        if error == "denied":
            self.log("Access denied. Cemu is probably running as administrator.")
            self.admin_button.pack(pady=2, after=self.admin_row)
        elif error:
            self.log(error)
        else:
            self.log("Injected. Waiting for the camera.")

    def inject_clicked(self):
        if self.bridge.loaded:
            self.log("Ejected." if self.bridge.eject() else "Could not eject.")
        else:
            self.do_inject()
        self.poll()

    def poll(self):
        pid = self.bridge.refresh()
        if pid != self.seen_pid:
            self.seen_pid, self.auto_tried = pid, False
            self.admin_button.pack_forget()
        if (pid and self.auto_inject.get() and not self.bridge.loaded
                and not self.auto_tried and self.bridge.dll):
            self.auto_tried = True
            self.do_inject()
        for line in self.bridge.messages():
            self.log(line)
        state = self.bridge.state()
        if self.bridge.dll is None:
            text = "botw-mousecam-rewrite.dll not found.\nPut it in the mousecam folder."
        elif not state["cemu"]:
            text = "Cemu: not running"
        elif not state["loaded"]:
            text = "Cemu: running\nMod: not loaded"
        else:
            text = "\n".join([
                "Cemu: running",
                "Mod: loaded",
                "Camera: " + ("found" if state["camera"] else "searching"),
                "Menus: " + ("found" if state["menu"] else "not found, open and close a menu"),
                "Mouse camera: " + ("on" if state["active"] else "off (F2 in game)"),
            ])
        self.mod_status.config(text=text)
        self.inject_button.config(text="Eject" if state["loaded"] else "Inject")

    def refresh(self):
        for name, button in self.buttons.items():
            button.config(text=key_name(self.keys[name]))
        self.status.config(text="ON  (F8 to turn off)" if self.enabled
                           else "OFF  (F8 to turn on)",
                           bg="#8fd18f" if self.enabled else "#e0e0e0")

    def save(self):
        try:
            PROFILE.write_text(json.dumps({
                "keys": self.keys, "sens": self.sens.get(), "mod": self.use_mod.get(),
                "auto_inject": self.auto_inject.get(),
                "mod_settings": self.bridge.settings}))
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
            self.capturing = self.hidden = False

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
        if time.monotonic() >= self.poll_at:
            self.poll_at = time.monotonic() + 1.0
            self.poll()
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
        mod = self.use_mod.get() and self.bridge.camera_active()
        self.capturing = True
        if mod:
            self.hidden = False
        else:
            if not self.hidden:
                hide_cursor()
                self.hidden = True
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
        if self.bridge.loaded:
            self.bridge.eject()
        self.root.destroy()


if __name__ == "__main__":
    user32.SetProcessDPIAware()
    ctypes.WinDLL("winmm").timeBeginPeriod(1)
    show_cursor()
    atexit.register(show_cursor)
    App(tk.Tk())
    tk.mainloop()