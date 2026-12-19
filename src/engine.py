"""Input engine: turns the keyboard and mouse into a virtual Xbox pad.

It runs on its own thread, so redrawing the window never delays the input and
the input work never makes the window stutter. The window talks to it through
two things only: commands() goes in, and events plus the status snapshot come
out. Nothing in here touches a UI toolkit.
"""
import ctypes
import json
import math
import queue
import threading
import time
import traceback
from ctypes import wintypes

import vgamepad as vg
from pynput import mouse

import camsync
import dsu
import modbridge

F8, F3, ESC = 0x77, 0x72, 0x1B
LEFT_ALT = 0xA4
TICK = 0.015
MIN_TILT = 0.20
# Map zoom: the wheel drives the right stick up/down while the map is open.
MAP_ZOOM_PULSE = 0.12   # seconds the stick is held per wheel notch
MAP_ZOOM_GAP = 0.05     # pause between notches
MAP_ZOOM_INVERT = False  # set True if scrolling up zooms out in your game
# Camera distance: Left Alt + wheel moves the mouse camera in/out.
CAMERA_ZOOM_STEP = 0.5  # distance units per wheel notch
# Gyro mode (F3): the mouse tips a virtual pad, sent to Cemu as DSU motion.
GYRO_DEG_PER_COUNT = 0.12   # degrees of tilt per mouse count; raise for a faster tilt
GYRO_INVERT_PITCH = False   # mouse forward tips the pad's top away
GYRO_INVERT_ROLL = False    # mouse right tips the pad's right side down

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
    "arrows": ("Arrow wheel (hold)", None, 0x11),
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


class Engine:
    def __init__(self, here):
        self.profile = here / "keyboard.json"
        self.legacy_config = here / "mousecam" / "mousecam_config.json"
        self.pad = vg.VX360Gamepad()
        self.keys = {name: a[2] for name, a in ACTIONS.items()}
        self.bridge = modbridge.Bridge(modbridge.find_dll(here))
        self.sens, self.use_mod, self.auto_inject = 35, True, False
        self.cemu_folder = ""
        saved = {}
        try:
            saved = json.loads(self.profile.read_text())
            self.keys.update({k: int(v) for k, v in saved["keys"].items() if k in ACTIONS})
            self.sens = int(saved["sens"])
            self.use_mod = bool(saved.get("mod", self.use_mod))
            self.auto_inject = bool(saved.get("auto_inject", self.auto_inject))
            self.cemu_folder = str(saved.get("cemu_folder", "") or "")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        self.load_mod_settings(saved)

        self.events = queue.Queue()      # ("log", source, text), read by the window
        self.commands = queue.Queue()    # (name, *args), sent by the window
        self.status = {}
        self.dirty = True
        self.running = False
        self.thread = None
        self.save_failed = False

        self.seen_pid, self.auto_tried, self.poll_at = 0, False, 0.0
        self.need_admin = False
        self.hidden = False
        self.enabled = self.capturing = self.was_f8 = self.armed = self.sending = False
        self.waiting = None
        self.send_target, self.send_at, self.send_done_at = None, 0.0, 0.0
        self.notches, self.zoom_notches, self.menu = 0, 0, None
        self.map_open, self.prev_held = False, set()
        self.gyro = self.was_f3 = False
        self.tilt = dsu.Tilt()
        self.gyro_time = 0.0
        self.gyro_log_at = 0.0
        self.gyro_last_move = 0.0
        self.gyro_moving = False
        self.gyro_sum_x = self.gyro_sum_y = 0
        self.dsu = dsu.DsuServer(log=lambda text: self.log(text, "dsu"))
        self.focused = False
        self.last_mode = None
        self.hide_at = 0.0
        self.zoom_until = self.zoom_next = 0.0
        self.zoom_dir = 0
        self.toggle_at = float("-inf")
        self.vx = self.vy = self.last_time = 0.0
        self.last_error = 0.0
        self.publish()

    # -- lifecycle ---------------------------------------------------------

    def start(self):
        mouse.Listener(on_scroll=self.on_scroll).start()
        self.dsu.start()
        self.running = True
        self.thread = threading.Thread(target=self.run, name="input", daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        if self.thread is not None:
            self.thread.join(timeout=2)

    def run(self):
        while self.running:
            began = time.perf_counter()
            try:
                self.tick()
            except Exception:
                now = time.monotonic()
                if now - self.last_error > 5:
                    self.last_error = now
                    self.log("Input loop error:\n" + traceback.format_exc().rstrip())
            wait = TICK - (time.perf_counter() - began)
            if wait > 0:
                time.sleep(wait)
        self.shutdown()

    def shutdown(self):
        self.release()
        self.dsu.stop()
        self.save()
        if self.bridge.loaded:
            self.bridge.eject()

    def command(self, *message):
        self.commands.put(message)

    # -- messages out ------------------------------------------------------

    def log(self, text, source="app"):
        self.events.put(("log", source, text))

    def publish(self):
        """Build the snapshot the window draws from. Called on the input thread."""
        state = self.bridge.state()
        if self.bridge.dll is None:
            text = "botw-mousecam-rewrite.dll not found.\nPut it in the mousecam folder."
            dot, summary = "red", "Mod DLL missing"
        elif not state["cemu"]:
            text = "Cemu: not running"
            dot, summary = "amber", "Cemu not running"
        elif not state["loaded"]:
            text = "Cemu: running\nMod: not loaded"
            dot, summary = "amber", "Cemu running \u00b7 mod not loaded"
        else:
            text = "\n".join([
                "Cemu: running",
                "Mod: loaded",
                "Camera: " + ("found" if state["camera"] else "searching"),
                "Menus: " + ("found" if state["menu"] else "not found, open and close a menu"),
                "Mouse camera: " + ("on" if state["active"] else "off"),
            ])
            dot, summary = "green", "Cemu running \u00b7 mod loaded"
        self.status = {
            "enabled": self.enabled, "gyro": self.gyro, "waiting": self.waiting,
            "keys": dict(self.keys), "mod_text": text, "dot": dot, "summary": summary,
            "inject_label": "Eject" if state["loaded"] else "Inject",
            "need_admin": self.need_admin, "save_failed": self.save_failed,
        }
        self.dirty = False

    # -- commands in -------------------------------------------------------

    def handle(self, name, *args):
        if name == "toggle":
            self.toggle()
        elif name == "rebind":
            self.waiting, self.armed = args[0], False
        elif name == "reset_keys":
            self.keys = {n: a[2] for n, a in ACTIONS.items()}
            self.save()
        elif name == "send":
            self.start_send(args[0])
        elif name == "inject_clicked":
            self.inject_clicked()
        elif name == "rescan":
            self.bridge.request("req_reset")
        elif name == "sens":
            self.sens = int(args[0])
            self.save()
        elif name == "use_mod":
            self.use_mod = bool(args[0])
            self.mod_toggled()
        elif name == "auto_inject":
            self.auto_inject = bool(args[0])
            self.save()
        elif name == "setting":
            self.mod_changed(args[0], args[1])
        elif name == "speed":
            self.bridge.settings["magnesis_speed_mode"] = int(args[0])
            self.bridge.push()
            self.save()
        elif name == "cemu_folder":
            self.cemu_folder = str(args[0])
            self.save()
        self.dirty = True

    def load_mod_settings(self, saved):
        settings = dict(modbridge.DEFAULTS)
        try:
            old = json.loads(self.legacy_config.read_text())
            settings.update({k: old[k] for k in settings if k in old})
        except (OSError, ValueError, TypeError):
            pass
        stored = saved.get("mod_settings")
        if isinstance(stored, dict):
            settings.update({k: stored[k] for k in settings if k in stored})
        self.bridge.settings = settings

    def save(self):
        try:
            self.profile.write_text(json.dumps({
                "keys": self.keys, "sens": self.sens, "mod": self.use_mod,
                "auto_inject": self.auto_inject, "cemu_folder": self.cemu_folder,
                "mod_settings": self.bridge.settings}))
            self.save_failed = False
        except OSError:
            self.save_failed = True

    # -- mod bridge --------------------------------------------------------

    def mod_changed(self, name, value):
        self.bridge.settings[name] = value
        self.bridge.push()
        if name == "cemu_experimental":
            self.bridge.request("req_reset")
        self.save()

    def mod_toggled(self):
        self.release()
        if not self.use_mod and self.bridge.camera_active():
            self.bridge.request("req_toggle")
            self.log("Mouse camera turned off with the mod.", "mod")
        self.save()

    def do_inject(self):
        error = self.bridge.inject()
        if error == "denied":
            self.log("Access denied. Cemu is probably running as administrator.", "mod")
            self.need_admin = True
        elif error:
            self.log(error, "mod")
        else:
            self.log("Injected. Waiting for the camera.", "mod")

    def inject_clicked(self):
        if self.bridge.loaded:
            self.log("Ejected." if self.bridge.eject() else "Could not eject.", "mod")
        else:
            self.do_inject()
        self.poll()

    def inject_for_camera(self):
        if not self.use_mod or self.bridge.loaded:
            return
        self.poll()
        if not self.bridge.loaded:
            self.do_inject()

    def poll(self):
        pid = self.bridge.refresh()
        if pid != self.seen_pid:
            self.seen_pid, self.auto_tried = pid, False
            self.need_admin = False
        if (pid and self.auto_inject and not self.bridge.loaded
                and not self.auto_tried and self.bridge.dll):
            self.auto_tried = True
            self.do_inject()
        for line in self.bridge.messages():
            self.log(line, "mod")
        self.dirty = True

    def sync_camera(self):
        now = time.monotonic()
        if camsync.camera_request(self.enabled and not self.gyro, self.use_mod,
                                  self.bridge.state(), now, self.toggle_at):
            self.bridge.request("req_toggle")
            self.toggle_at = now

    # -- controller on/off, rebinding, sending ----------------------------

    def toggle(self):
        self.enabled = not self.enabled
        self.log("Controller ON" if self.enabled else "Controller OFF")
        if not self.enabled:
            self.set_gyro(False)
        if self.enabled:
            self.inject_for_camera()
        self.dirty = True

    def listen(self):
        pressed = [k for k in range(1, 256) if down(k)]
        if not self.armed:
            self.armed = not pressed
            return
        if not pressed:
            return
        key = min(pressed)
        if key not in (ESC, F8, F3):
            for other in self.keys:
                if self.keys[other] == key:
                    self.keys[other] = 0
            self.keys[self.waiting] = key
            self.save()
        self.waiting = None
        self.dirty = True

    def start_send(self, target):
        """Hold one input on the pad after a 4 second delay, so it can be mapped in Cemu."""
        if self.sending:
            return
        self.sending, self.enabled = True, False
        self.release()
        self.send_target = target
        self.send_at = time.monotonic() + 4.0
        self.send_done_at = 0.0

    def run_send(self, now):
        if self.send_done_at == 0.0:
            if now < self.send_at:
                return
            target = self.send_target
            if isinstance(target, (tuple, list)):
                side, way = target
                x, y = {"up": (0, 1), "down": (0, -1),
                        "left": (-1, 0), "right": (1, 0)}[way]
                stick = (self.pad.left_joystick_float if side == "Left"
                         else self.pad.right_joystick_float)
                stick(x, y)
            else:
                self.output(ACTIONS[target][1])
            self.pad.update()
            self.send_done_at = now + 0.5
        elif now >= self.send_done_at:
            self.release()
            self.sending = False
            self.send_done_at = 0.0
            self.dirty = True

    def output(self, out):
        if out == "zl":
            self.pad.left_trigger_float(1.0)
        elif out == "zr":
            self.pad.right_trigger_float(1.0)
        else:
            self.pad.press_button(button=out)

    def release(self):
        self.pad.reset()
        self.pad.update()
        self.notches, self.zoom_notches, self.menu = 0, 0, None
        self.map_open, self.prev_held, self.zoom_dir = False, set(), 0
        self.set_gyro(False)
        self.vx = self.vy = 0.0
        if self.capturing:
            show_cursor()
            self.capturing = self.hidden = False

    # -- gyro --------------------------------------------------------------

    def set_gyro(self, on):
        if on == self.gyro:
            return
        self.gyro = on
        self.tilt.reset()
        self.dsu.set_motion(*self.tilt.motion())
        self.gyro_time = time.monotonic()
        self.gyro_log_at = 0.0
        self.gyro_last_move = 0.0
        self.gyro_moving = False
        self.gyro_sum_x = self.gyro_sum_y = 0
        if on:
            clients = self.dsu.client_count()
            self.log(f"Gyro Started, Taking Inputs (DSU clients: {clients})", "dsu")
            if not self.dsu.running:
                self.log("Gyro: DSU server is NOT running "
                         "(could not bind UDP port 26760)", "dsu")
            elif not clients:
                self.log("Gyro: no DSU client connected yet \u2014 add DSUController "
                         "127.0.0.1:26760 in Cemu with Use motion ticked, then "
                         "restart Cemu while CemuPad is running", "dsu")
        else:
            self.log("Gyro Stopped", "dsu")
        self.dirty = True

    def drive_gyro(self, dx, dy):
        now = time.monotonic()
        dt = min(0.05, max(0.001, now - self.gyro_time))
        self.gyro_time = now
        pitch = dy * GYRO_DEG_PER_COUNT * (-1 if GYRO_INVERT_PITCH else 1)
        roll = -dx * GYRO_DEG_PER_COUNT * (-1 if GYRO_INVERT_ROLL else 1)
        self.tilt.move(pitch, roll, dt)
        accel, gyro = self.tilt.motion()
        self.dsu.set_motion(accel, gyro)
        self.gyro_sum_x += dx
        self.gyro_sum_y += dy
        if dx or dy:
            self.gyro_last_move = now
            self.gyro_moving = True
        if self.gyro_moving and now - self.gyro_last_move > 0.4:
            self.gyro_moving = False
            self.gyro_sum_x = self.gyro_sum_y = 0
            self.log(f"Gyro Inputs: idle \u2014 tilt="
                     f"({self.tilt.pitch:+.1f}, {self.tilt.roll:+.1f})\u00b0 "
                     f"clients={self.dsu.client_count()}", "dsu")
        elif self.gyro_moving and now - self.gyro_log_at >= 0.3:
            self.gyro_log_at = now
            self.log(
                f"Gyro Inputs: (dx={self.gyro_sum_x:+d}, dy={self.gyro_sum_y:+d}) "
                f"tilt=({self.tilt.pitch:+.1f}, {self.tilt.roll:+.1f})\u00b0 "
                f"gyro=({gyro[0]:+.1f}, {gyro[1]:+.1f}, {gyro[2]:+.1f})\u00b0/s "
                f"accel=({accel[0]:+.2f}, {accel[1]:+.2f}, {accel[2]:+.2f}) "
                f"clients={self.dsu.client_count()}", "dsu")
            self.gyro_sum_x = self.gyro_sum_y = 0

    # -- camera, wheel and map --------------------------------------------

    def camera(self, dx, dy):
        now = time.monotonic()
        dt = min(0.05, max(0.001, now - self.last_time))
        self.last_time = now
        if dx * self.vx + dy * self.vy < 0:
            self.vx = self.vy = 0.0
        gain = self.sens / 10000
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
        if not (self.capturing and dy):
            return
        step = -1 if dy > 0 else 1
        if down(LEFT_ALT):
            self.zoom_notches = max(-20, min(20, self.zoom_notches + step))
        else:
            self.notches = max(-20, min(20, self.notches + step))

    def zoom_camera(self):
        """Move the mouse camera closer or farther with Left Alt + wheel."""
        if not self.zoom_notches:
            return
        step = self.zoom_notches * CAMERA_ZOOM_STEP
        self.zoom_notches = 0
        before = float(self.bridge.settings.get("camera_zoom", 0.0))
        after = max(modbridge.CAMERA_ZOOM_MIN,
                    min(modbridge.CAMERA_ZOOM_MAX, round(before + step, 3)))
        if after == before:
            return
        self.bridge.settings["camera_zoom"] = after
        self.bridge.push()
        self.save()
        distance = modbridge.CAMERA_BASE_RADIUS + after
        direction = "closer" if step < 0 else "farther"
        self.log(f"Camera zoom: {direction} (distance {distance:.1f})", "mod")

    def wheel(self, held):
        now = time.monotonic()
        # D-pad left is shields, or arrows while the bow is out
        left = not held.isdisjoint(("arrows", "d3", "zl2"))
        side = B.XUSB_GAMEPAD_DPAD_LEFT if left else B.XUSB_GAMEPAD_DPAD_RIGHT
        if self.notches and self.menu not in (None, side):
            self.menu = None  # let go for one frame before opening the other side
            return None
        if self.menu is None:
            if not self.notches:
                return None
            self.menu = side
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

    def track_map(self, held):
        """Follow whether the in-game map is open, from the keys pressed."""
        new = held - self.prev_held
        self.prev_held = set(held)
        if "minus" in new:
            self.map_open = not self.map_open
        elif self.map_open and not new.isdisjoint(("b", "plus")):
            self.map_open = False

    def map_zoom(self):
        """Right stick Y for the map: each wheel notch is one short push."""
        now = time.monotonic()
        if self.notches and now >= max(self.zoom_until, self.zoom_next):
            # wheel up (negative notches) zooms in
            self.zoom_dir = 1 if self.notches < 0 else -1
            if MAP_ZOOM_INVERT:
                self.zoom_dir = -self.zoom_dir
            self.notches += 1 if self.notches < 0 else -1
            self.zoom_until = now + MAP_ZOOM_PULSE
            self.zoom_next = self.zoom_until + MAP_ZOOM_GAP
        return float(self.zoom_dir) if now < self.zoom_until else 0.0

    # -- the loop ----------------------------------------------------------

    def tick(self):
        while True:
            try:
                message = self.commands.get_nowait()
            except queue.Empty:
                break
            self.handle(*message)
        now = time.monotonic()
        f8 = down(F8)
        if f8 and not self.was_f8 and not self.sending:
            self.log("F8 pressed")
            self.toggle()
        self.was_f8 = f8
        f3 = down(F3)
        if f3 and not self.was_f3:
            self.log("F3 pressed", "dsu")
            if self.sending or self.waiting:
                self.log("Gyro toggle ignored while binding or sending", "dsu")
            elif not self.enabled:
                self.log("Gyro toggle ignored: controller is OFF (press F8 first)", "dsu")
            else:
                self.set_gyro(not self.gyro)
        self.was_f3 = f3
        if self.sending:
            self.run_send(now)
        if self.waiting:
            self.listen()
        if now >= self.poll_at:
            self.poll_at = now + 1.0
            self.poll()
        self.sync_camera()
        hwnd = (game_window() if self.enabled and not self.waiting and not self.sending
                else None)
        if hwnd:
            if not self.focused:
                self.focused = True
                self.log("Cemu focused: taking inputs")
            self.play(hwnd)
        else:
            if self.focused:
                self.focused = False
                self.log("Cemu not focused: inputs paused")
            if self.capturing:
                self.release()
        if self.dirty:
            self.publish()

    def play(self, hwnd):
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        cx, cy = (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        dx, dy = (point.x - cx, point.y - cy) if self.capturing else (0, 0)
        mod = self.use_mod and self.bridge.camera_active() and not self.gyro
        self.capturing = True
        now = time.monotonic()
        if mod:
            self.hidden = False
        else:
            if not self.hidden or now >= self.hide_at:
                hide_cursor()
                self.hidden = True
                self.hide_at = now + 0.2
            user32.SetCursorPos(cx, cy)
        mode = ("gyro" if self.gyro else "map zoom" if self.map_open
                else "mouse camera (mod)" if mod else "mouse camera")
        if mode != self.last_mode:
            self.last_mode = mode
            self.log(f"Input mode: {mode}")

        held = {name for name, key in self.keys.items() if down(key)}
        self.pad.reset()
        for name in held:
            if ACTIONS[name][1] is not None:
                self.output(ACTIONS[name][1])
        x = ("right" in held) - ("left" in held)
        y = ("up" in held) - ("down" in held)
        scale = 0.707 if x and y else 1.0
        self.pad.left_joystick_float(x * scale, y * scale)

        self.track_map(held)
        if self.gyro:
            # the mouse tips the virtual pad instead of turning the camera
            self.menu, self.notches, self.zoom_notches = None, 0, 0
            self.vx = self.vy = 0.0
            self.pad.right_joystick_float(0.0, 0.0)
            self.pad.update()
            self.drive_gyro(dx, dy)
            return
        if self.map_open:
            # wheel zooms the map; the mouse must not nudge the stick here
            self.menu, self.zoom_notches = None, 0
            self.vx = self.vy = 0.0
            self.pad.right_joystick_float(0.0, self.map_zoom())
            self.pad.update()
            return
        if self.zoom_notches:
            self.menu = None
            self.zoom_camera()
            flick = None
        else:
            flick = self.wheel(held)
        if flick is None and mod:
            self.pad.right_joystick_float(0.0, 0.0)
        elif flick is None:
            self.pad.right_joystick_float(*self.camera(dx, -dy))
        else:
            self.pad.right_joystick_float(float(flick), 0.0)
        self.pad.update()
