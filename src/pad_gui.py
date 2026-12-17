import atexit
import ctypes
import json
import math
import queue
import sys
import time
import tkinter as tk
from tkinter import ttk
from ctypes import wintypes
from pathlib import Path

import vgamepad as vg
from pynput import mouse

import modbridge
import camsync
import dsu

HERE = (Path(sys.executable).parent if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parent.parent)
PROFILE = HERE / "keyboard.json"
F8, F3, ESC = 0x77, 0x72, 0x1B
LEGACY_CONFIG = HERE / "mousecam" / "mousecam_config.json"
MAPS = [
    ("Keyboard & mouse", "CemuPad keyboard & mouse", "keyboard-mapping.png"),
    ("Controller layout", "CemuPad controller layout", "controller-labels.png"),
]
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
# Map zoom: the wheel drives the right stick up/down while the map is open.
MAP_ZOOM_PULSE = 0.12   # seconds the stick is held per wheel notch
MAP_ZOOM_GAP = 0.05     # pause between notches
MAP_ZOOM_INVERT = False  # set True if scrolling up zooms out in your game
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

BG, HEADER, CARD, FIELD = "#12161b", "#161b21", "#1a2027", "#232a33"
LINE, EDGE = "#2a323c", "#3a4452"
TEXT, MUTED, TINT = "#e6e9ed", "#9aa4b0", "#7fd9c8"
ACCENT, ACCENT_HI, ON_ACCENT = "#3ec9b0", "#5fe0c9", "#0b1f1b"
AMBER, GREEN, RED = "#e0a84a", "#8fd18f", "#e06c6c"
UI, MONO = "Segoe UI", "Consolas"

# (section title, [(action name, short label, controller badge)])
GROUPS = [
    [("Movement", [("up", "Move forward", ""), ("down", "Move back", ""),
                   ("left", "Move left", ""), ("right", "Move right", "")]),
     ("Actions", [("a", "Interact", "A"), ("b", "Sprint / cancel", "B"),
                  ("x", "Jump", "X"), ("ls", "Crouch", "L3")]),
     ("Menus and runes", [("plus", "Inventory", "+"), ("minus", "Map", "-"),
                          ("l", "Use rune", "L")])],
    [("Combat", [("y", "Attack", "Y"), ("zl", "Lock-on", "ZL"), ("zl2", "Shield", "ZL"),
                 ("zr", "Bow", "ZR"), ("arrows", "Arrow wheel (hold)", ""),
                 ("r", "Throw weapon", "R"), ("rs", "Scope", "R3")]),
     ("D-pad", [("d1", "Up", ""), ("d2", "Down", ""), ("d3", "Left", ""), ("d4", "Right", "")])],
]


def flat_button(parent, text, command, primary=False):
    bg, fg = (ACCENT, ON_ACCENT) if primary else (FIELD, TEXT)
    edge = ACCENT if primary else EDGE
    button = tk.Button(parent, text=text, command=command, bg=bg, fg=fg,
                       activebackground=ACCENT_HI if primary else EDGE, activeforeground=fg,
                       relief="flat", bd=0, highlightthickness=1, highlightbackground=edge,
                       highlightcolor=ACCENT, cursor="hand2", font=(UI, 10, "bold"),
                       padx=14, pady=6)
    if not primary:
        button.bind("<Enter>", lambda _: button.config(highlightbackground=ACCENT))
        button.bind("<Leave>", lambda _: button.config(highlightbackground=EDGE))
    return button


def keycap(parent, command):
    button = tk.Button(parent, command=command, width=13, bg=FIELD, fg=TEXT,
                       activebackground=EDGE, activeforeground=TEXT, relief="flat", bd=0,
                       highlightthickness=1, highlightbackground=EDGE, highlightcolor=ACCENT,
                       cursor="hand2", font=(MONO, 10, "bold"), pady=3)
    button.bind("<Enter>", lambda _: button.config(highlightbackground=ACCENT))
    button.bind("<Leave>", lambda _: button.config(highlightbackground=EDGE))
    return button


def card(parent):
    outer = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=LINE)
    inner = tk.Frame(outer, bg=CARD)
    inner.pack(fill="both", expand=True, padx=20, pady=16)
    return outer, inner


def section(parent, text, top=0):
    tk.Label(parent, text=text.upper(), bg=CARD, fg=TINT, anchor="w",
             font=(UI, 8, "bold")).pack(fill="x", pady=(top, 2))
    tk.Frame(parent, bg=LINE, height=1).pack(fill="x", pady=(0, 4))


def check(parent, text, variable, command=None):
    box = tk.Checkbutton(parent, text=text, variable=variable, command=command, bg=CARD,
                         fg=TEXT, selectcolor=FIELD, activebackground=CARD,
                         activeforeground=TEXT, highlightthickness=0, bd=0,
                         font=(UI, 10), anchor="w", cursor="hand2")
    box.pack(anchor="w", pady=1)
    return box


LOG_TABS = (("all", "All"), ("app", "App"), ("mod", "Camera mod"), ("dsu", "DSU gyro"))


def style_menu(menu, width):
    menu.config(bg=FIELD, fg=TEXT, activebackground=EDGE, activeforeground=TEXT,
                relief="flat", bd=0, highlightthickness=1, highlightbackground=EDGE,
                font=(UI, 10), width=width, anchor="w", padx=10, pady=5)
    menu["menu"].config(bg=FIELD, fg=TEXT, activebackground=ACCENT,
                        activeforeground=ON_ACCENT, bd=0, font=(UI, 10))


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


def asset(name):
    """Locate a file shipped in docs/, both from source and inside the onefile exe."""
    root = Path(getattr(sys, "_MEIPASS", HERE))
    return root / "docs" / name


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
        sens, use_mod, auto = 35, True, False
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
        self.map_open, self.prev_held = False, set()
        self.gyro = self.was_f3 = False
        self.tilt = dsu.Tilt()
        self.gyro_time = 0.0
        self.gyro_log_at = 0.0
        self.gyro_last_move = 0.0
        self.gyro_moving = False
        self.gyro_sum_x = self.gyro_sum_y = 0
        self.log_queue = queue.Queue()
        self.dsu = dsu.DsuServer(log=self.queue_log)
        self.focused = False
        self.last_mode = None
        self.hide_at = 0.0
        self.zoom_until = self.zoom_next = 0.0
        self.zoom_dir = 0
        self.map_window = None
        self.toggle_at = float("-inf")
        self.vx = self.vy = self.last_time = 0.0
        mouse.Listener(on_scroll=self.on_scroll).start()

        root.title("Cemu Keyboard Controller")
        root.resizable(True, True)
        root.configure(bg=BG)
        self.buttons = {}
        self.setup_style()
        self.build_header()
        body = self.build_scroll_area()
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        left = tk.Frame(body, bg=BG)
        left.grid(row=0, column=0, sticky="nsew")
        right = tk.Frame(body, bg=BG)
        right.grid(row=0, column=1, sticky="nsew", padx=(20, 0))
        self.build_bindings(left, sens)
        self.build_setup(left)
        self.build_mod_panel(right)
        self.refresh()
        self.fit_window()
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.dsu.start()
        self.tick()

    def build_scroll_area(self):
        area = tk.Frame(self.root, bg=BG)
        area.pack(fill="both", expand=True)
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(area, bg=BG, highlightthickness=0, yscrollincrement=30)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        ybar = ttk.Scrollbar(area, orient="vertical", command=self.canvas.yview)
        ybar.grid(row=0, column=1, sticky="ns")
        xbar = ttk.Scrollbar(area, orient="horizontal", command=self.canvas.xview)
        xbar.grid(row=1, column=0, sticky="ew")
        self.canvas.config(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
        self.page = tk.Frame(self.canvas, bg=BG)
        body = tk.Frame(self.page, bg=BG)
        body.pack(fill="both", expand=True, padx=24, pady=20)
        self.page_id = self.canvas.create_window(0, 0, window=self.page, anchor="nw")
        self.canvas.bind("<Configure>", self.layout)
        self.root.bind_all("<MouseWheel>", self.scroll_page)
        return body

    def layout(self, event=None):
        width = max(self.canvas.winfo_width(), self.page.winfo_reqwidth())
        height = max(self.canvas.winfo_height(), self.page.winfo_reqheight())
        self.canvas.itemconfigure(self.page_id, width=width, height=height)
        self.canvas.config(scrollregion=(0, 0, width, height))

    def scroll_page(self, event):
        if (self.map_window is not None and event.widget.winfo_toplevel() is self.map_window):
            return
        if event.widget not in self.log_boxes.values() and event.delta:
            self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def fit_window(self):
        """Open at full size, but never larger than the screen."""
        self.root.update_idletasks()
        self.canvas.config(width=self.page.winfo_reqwidth(), height=self.page.winfo_reqheight())
        self.root.update_idletasks()
        width = min(self.root.winfo_reqwidth(), self.root.winfo_screenwidth() - 40)
        height = min(self.root.winfo_reqheight(), self.root.winfo_screenheight() - 100)
        self.root.geometry(f"{width}x{height}+10+0")
        self.root.minsize(min(640, width), min(400, height))

    def setup_style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("Card.Horizontal.TScale", background=ACCENT, troughcolor=LINE,
                        bordercolor=CARD, lightcolor=ACCENT, darkcolor=ACCENT)
        style.map("Card.Horizontal.TScale", background=[("active", ACCENT_HI)])
        style.configure("Log.TNotebook", background=CARD, borderwidth=0,
                        bordercolor=LINE, lightcolor=LINE, darkcolor=LINE, tabmargins=0)
        style.configure("Log.TNotebook.Tab", background=FIELD, foreground=MUTED,
                        bordercolor=LINE, lightcolor=FIELD, font=(UI, 9), padding=(8, 3))
        style.map("Log.TNotebook.Tab", background=[("selected", ACCENT)],
                  foreground=[("selected", ON_ACCENT)], lightcolor=[("selected", ACCENT)])

    def build_header(self):
        bar = tk.Frame(self.root, bg=HEADER)
        bar.pack(fill="x")
        inner = tk.Frame(bar, bg=HEADER)
        inner.pack(fill="x", padx=24, pady=14)
        tk.Label(inner, text="Cemu Keyboard Controller", bg=HEADER, fg=TEXT,
                 font=(UI, 14, "bold")).pack(side="left")
        tk.Label(inner, text="Keyboard and mouse bindings for Cemu", bg=HEADER, fg=MUTED,
                 font=(UI, 9)).pack(side="left", padx=12)
        self.status = tk.Button(inner, command=self.toggle, relief="flat", bd=0,
                                cursor="hand2", font=(UI, 10, "bold"), padx=18, pady=7,
                                fg=ON_ACCENT)
        self.status.pack(side="right")
        pill = tk.Frame(inner, bg=FIELD)
        pill.pack(side="right", padx=14)
        self.pill_dot = tk.Label(pill, text="\u25cf", bg=FIELD, fg=AMBER, font=(UI, 9))
        self.pill_dot.pack(side="left", padx=(10, 4), pady=5)
        self.pill_text = tk.Label(pill, text="Cemu not running", bg=FIELD, fg=TEXT,
                                  font=(UI, 9))
        self.pill_text.pack(side="left", padx=(0, 12))
        maps = tk.Frame(inner, bg=HEADER)
        maps.pack(side="right")
        for i, (label, title, filename) in enumerate(MAPS):
            flat_button(maps, label, lambda t=title, f=filename: self.show_map(t, f)).pack(
                side="left", padx=(0, 8) if i == 0 else 0)
        tk.Frame(self.root, bg=LINE, height=1).pack(fill="x")

    def build_bindings(self, parent, sens):
        outer, inner = card(parent)
        outer.pack(fill="both", expand=True)
        top = tk.Frame(inner, bg=CARD)
        top.pack(fill="x", pady=(0, 8))
        tk.Label(top, text="Key bindings", bg=CARD, fg=TEXT, font=(UI, 11, "bold")).pack(side="left")
        tk.Label(top, text="Click a key to rebind", bg=CARD, fg=MUTED, font=(UI, 9)).pack(side="right")
        columns = tk.Frame(inner, bg=CARD)
        columns.pack(fill="both", expand=True)
        for c, groups in enumerate(GROUPS):
            columns.columnconfigure(c, weight=1, uniform="cols")
            col = tk.Frame(columns, bg=CARD)
            col.grid(row=0, column=c, sticky="new", padx=(0, 14) if c == 0 else (14, 0))
            for g, (title, items) in enumerate(groups):
                section(col, title, top=0 if g == 0 else 12)
                for name, label, badge in items:
                    line = tk.Frame(col, bg=CARD)
                    line.pack(fill="x", pady=2)
                    tk.Label(line, text=label, bg=CARD, fg=TEXT, font=(UI, 10),
                             anchor="w").pack(side="left")
                    button = keycap(line, lambda n=name: self.change(n))
                    button.pack(side="right")
                    if badge:
                        tk.Label(line, text=badge, bg=CARD, fg=MUTED, font=(UI, 8, "bold"),
                                 highlightthickness=1, highlightbackground=EDGE,
                                 padx=5).pack(side="right", padx=8)
                    self.buttons[name] = button

        tk.Frame(inner, bg=LINE, height=1).pack(fill="x", pady=(16, 10))
        head = tk.Frame(inner, bg=CARD)
        head.pack(fill="x")
        tk.Label(head, text="Camera speed", bg=CARD, fg=TEXT, font=(UI, 10)).pack(side="left")
        self.speed_label = tk.Label(head, text=str(sens), bg=CARD, fg=TINT, font=(MONO, 10, "bold"))
        self.speed_label.pack(side="right")
        self.sens = tk.IntVar(value=sens)
        scale = ttk.Scale(inner, from_=5, to=100, style="Card.Horizontal.TScale",
                          command=self.speed_moved)
        scale.pack(fill="x", pady=(4, 0))
        scale.set(sens)

    def speed_moved(self, raw):
        value = int(round(float(raw)))
        self.speed_label.config(text=str(value))
        if value != self.sens.get():
            self.sens.set(value)
            self.save()

    def build_setup(self, parent):
        outer, inner = card(parent)
        outer.pack(fill="x", pady=(16, 0))
        tk.Label(inner, text="Map inputs in Cemu", bg=CARD, fg=TEXT,
                 font=(UI, 10, "bold")).pack(anchor="w")
        tk.Label(inner, text="Pick an input, press Send, then click its box in Cemu "
                             "within 4 seconds.", bg=CARD, fg=MUTED, font=(UI, 9),
                 anchor="w").pack(anchor="w", pady=(2, 8))
        self.bindable = {a[0]: n for n, a in ACTIONS.items() if a[1] is not None}
        for side in ("Left", "Right"):
            for way in ("up", "down", "left", "right"):
                self.bindable[f"{side} stick {way}"] = (side, way)
        self.choice = tk.StringVar(value=next(iter(self.bindable)))
        row = tk.Frame(inner, bg=CARD)
        row.pack(fill="x")
        menu = tk.OptionMenu(row, self.choice, *self.bindable)
        style_menu(menu, 22)
        menu.pack(side="left")
        flat_button(row, "Send", self.send, primary=True).pack(side="left", padx=8)
        flat_button(row, "Reset keys", self.reset_keys).pack(side="right")

    def show_map(self, title, filename):
        path = asset(filename)
        if not path.is_file():
            self.log(f"Image not found: {path}")
            return
        if self.map_window is not None and self.map_window.winfo_exists():
            self.map_window.destroy()
        self.map_window = tk.Toplevel(self.root)
        window = self.map_window
        window.title(f"{title} - Esc closes")
        window.configure(bg=BG)
        image = tk.PhotoImage(file=str(path))
        width, height = image.width(), image.height()
        screen_w = window.winfo_screenwidth() - 100
        screen_h = window.winfo_screenheight() - 140
        factor = 1
        while width // factor > screen_w or height // factor > screen_h:
            factor += 1
        if factor > 1:
            image = image.subsample(factor)
            width, height = image.width(), image.height()
        view_w = min(width, screen_w)
        view_h = min(height, screen_h)
        frame = tk.Frame(window, bg=BG)
        frame.pack(fill="both", expand=True, padx=10, pady=10)
        canvas = tk.Canvas(frame, bg=BG, highlightthickness=0,
                           width=view_w, height=view_h, yscrollincrement=40)
        canvas.grid(row=0, column=0, sticky="nsew")
        if view_h < height:
            ybar = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
            ybar.grid(row=0, column=1, sticky="ns")
            canvas.config(yscrollcommand=ybar.set)
        if view_w < width:
            xbar = ttk.Scrollbar(frame, orient="horizontal", command=canvas.xview)
            xbar.grid(row=1, column=0, sticky="ew")
            canvas.config(xscrollcommand=xbar.set)
        canvas.create_image(0, 0, image=image, anchor="nw")
        canvas.image = image
        canvas.config(scrollregion=(0, 0, width, height))

        def scroll_map(event):
            canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
            return "break"

        canvas.bind("<MouseWheel>", scroll_map)
        window.bind("<Escape>", lambda _: window.destroy())
        window.focus_set()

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
                self.log("Gyro: no DSU client connected yet — add DSUController "
                         "127.0.0.1:26760 in Cemu with Use motion ticked, then "
                         "restart Cemu while CemuPad is running", "dsu")
        else:
            self.log("Gyro Stopped", "dsu")
        self.refresh()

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

    def build_mod_panel(self, parent):
        outer, panel = card(parent)
        outer.pack(fill="both", expand=True)
        head = tk.Frame(panel, bg=CARD)
        head.pack(fill="x", pady=(0, 8))
        tk.Label(head, text="Mouse camera mod", bg=CARD, fg=TEXT, font=(UI, 11, "bold")).pack(side="left")
        self.mod_status = tk.Label(panel, justify="left", anchor="w", width=40, height=5,
                                   bg=CARD, fg=MUTED, font=(UI, 9))
        self.mod_status.pack(anchor="w", pady=(0, 6))
        row = tk.Frame(panel, bg=CARD)
        row.pack(fill="x")
        self.inject_button = flat_button(row, "Inject", self.inject_clicked, primary=True)
        self.inject_button.pack(side="left", fill="x", expand=True, padx=(0, 4))
        flat_button(row, "Rescan", lambda: self.bridge.request("req_reset")
                    ).pack(side="left", fill="x", expand=True, padx=(4, 0))
        self.admin_button = flat_button(panel, "Restart as administrator",
                                        modbridge.restart_as_admin)
        self.admin_row = row

        section(panel, "Options", top=12)
        check(panel, "Use the mod for the camera", self.use_mod, self.mod_toggled)
        check(panel, "Inject when Cemu starts", self.auto_inject, self.save)
        self.mod_vars = {}
        settings = self.bridge.settings
        for name, label in CHECKS:
            var = tk.BooleanVar(value=bool(settings[name]))
            check(panel, label, var)
            self.watch(name, var)
        var = tk.BooleanVar(value=bool(settings["fps_magnesis"]))
        self.first_person_check = check(panel, "First person Magnesis", var,
                                        self.show_first_person)
        self.watch("fps_magnesis", var)
        self.first_person = tk.Frame(panel, bg=CARD)
        for name, label, low, high, step in FIRST_PERSON:
            self.slider(self.first_person, name, label, low, high, step)
        self.show_first_person()

        section(panel, "Sensitivity", top=12)
        for name, label, low, high, step in SLIDERS:
            self.slider(panel, name, label, low, high, step)

        self.speed = tk.StringVar(value=SPEEDS[max(0, min(2, int(settings["magnesis_speed_mode"])))])
        line = tk.Frame(panel, bg=CARD)
        line.pack(fill="x", pady=(8, 0))
        tk.Label(line, text="Magnesis speed", bg=CARD, fg=MUTED, font=(UI, 9)).pack(side="left")
        menu = tk.OptionMenu(line, self.speed, *SPEEDS, command=self.speed_chosen)
        style_menu(menu, 10)
        menu.pack(side="right")

        tabs = ttk.Notebook(panel, style="Log.TNotebook")
        tabs.pack(fill="x", pady=(12, 0))
        self.log_boxes = {}
        for name, title in LOG_TABS:
            box = tk.Text(tabs, height=12, width=40, wrap="word", state="disabled",
                          bg="#0e1216", fg=MUTED, font=(MONO, 9), relief="flat",
                          highlightthickness=1, highlightbackground=LINE, padx=10, pady=8)
            tabs.add(box, text=title)
            self.log_boxes[name] = box

    def watch(self, name, var):
        self.mod_vars[name] = var
        var.trace_add("write", lambda *_: self.mod_changed(name))

    def slider(self, parent, name, label, low, high, step):
        var = tk.DoubleVar(value=float(self.bridge.settings[name]))
        places = 2 if step < 0.1 else 1
        head = tk.Frame(parent, bg=CARD)
        head.pack(fill="x", pady=(6, 0))
        tk.Label(head, text=label, bg=CARD, fg=MUTED, font=(UI, 9)).pack(side="left")
        shown = tk.Label(head, text=f"{var.get():.{places}f}", bg=CARD, fg=TINT,
                         font=(MONO, 9, "bold"))
        shown.pack(side="right")

        def moved(raw):
            snapped = round(low + round((float(raw) - low) / step) * step, 4)
            shown.config(text=f"{snapped:.{places}f}")
            if abs(var.get() - snapped) > 1e-9:
                var.set(snapped)

        scale = ttk.Scale(parent, from_=low, to=high, style="Card.Horizontal.TScale",
                          command=moved)
        scale.pack(fill="x", pady=(2, 0))
        scale.set(var.get())
        self.watch(name, var)

    def show_first_person(self):
        if self.mod_vars["fps_magnesis"].get():
            self.first_person.pack(fill="x", after=self.first_person_check)
        else:
            self.first_person.pack_forget()
        self.root.after_idle(self.layout)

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
        if not self.use_mod.get() and self.bridge.camera_active():
            self.bridge.request("req_toggle")
            self.log("Mouse camera turned off with the mod.", "mod")
        self.save()

    def queue_log(self, text):
        """Thread-safe log from background threads; drained by the tick loop."""
        self.log_queue.put(text)

    def drain_logs(self):
        while True:
            try:
                self.log(self.log_queue.get_nowait(), "dsu")
            except queue.Empty:
                return

    def log(self, text, source="app"):
        """Add a line to the All tab and to the tab for its source."""
        for box in (self.log_boxes["all"], self.log_boxes[source]):
            box.config(state="normal")
            box.insert("end", text + "\n")
            box.delete("1.0", "end - 201 lines")
            box.see("end")
            box.config(state="disabled")

    def do_inject(self):
        error = self.bridge.inject()
        if error == "denied":
            self.log("Access denied. Cemu is probably running as administrator.", "mod")
            self.admin_button.pack(pady=2, after=self.admin_row)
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
            self.log(line, "mod")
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
                "Mouse camera: " + ("on" if state["active"] else "off"),
            ])
        if self.bridge.dll is None:
            dot, summary = RED, "Mod DLL missing"
        elif not state["cemu"]:
            dot, summary = AMBER, "Cemu not running"
        elif not state["loaded"]:
            dot, summary = AMBER, "Cemu running \u00b7 mod not loaded"
        else:
            dot, summary = GREEN, "Cemu running \u00b7 mod loaded"
        self.pill_dot.config(fg=dot)
        self.pill_text.config(text=summary)
        self.mod_status.config(text=text)
        self.inject_button.config(text="Eject" if state["loaded"] else "Inject")
        self.root.after_idle(self.layout)

    def refresh(self):
        for name, button in self.buttons.items():
            button.config(text=key_name(self.keys[name]), bg=FIELD, fg=TEXT)
        if self.enabled and self.gyro:
            self.status.config(text="Gyro mode  \u00b7  F3 to leave", bg=GREEN,
                               activebackground=GREEN)
        elif self.enabled:
            self.status.config(text="Controller ON  \u00b7  F8 to turn off", bg=GREEN,
                               activebackground=GREEN)
        else:
            self.status.config(text="Controller OFF  \u00b7  F8 to turn on", bg=ACCENT,
                               activebackground=ACCENT_HI)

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
        self.log("Controller ON" if self.enabled else "Controller OFF")
        if not self.enabled:
            self.set_gyro(False)
        if self.enabled:
            self.inject_for_camera()
        self.refresh()

    def inject_for_camera(self):
        if not self.use_mod.get() or self.bridge.loaded:
            return
        self.poll()
        if not self.bridge.loaded:
            self.do_inject()

    def sync_camera(self):
        now = time.monotonic()
        if camsync.camera_request(self.enabled and not self.gyro, self.use_mod.get(),
                                  self.bridge.state(),
                                  now, self.toggle_at):
            self.bridge.request("req_toggle")
            self.toggle_at = now

    def change(self, name):
        self.refresh()
        self.waiting, self.armed = name, False
        self.buttons[name].config(text="Press a key", bg=ACCENT, fg=ON_ACCENT)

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
        if key not in (ESC, F8, F3):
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
        self.map_open, self.prev_held, self.zoom_dir = False, set(), 0
        self.set_gyro(False)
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
        self.drain_logs()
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
        if self.waiting:
            self.listen()
        if time.monotonic() >= self.poll_at:
            self.poll_at = time.monotonic() + 1.0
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
        self.root.after(15, self.tick)

    def play(self, hwnd):
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        cx, cy = (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        dx, dy = (point.x - cx, point.y - cy) if self.capturing else (0, 0)
        mod = self.use_mod.get() and self.bridge.camera_active() and not self.gyro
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
            self.menu, self.notches, self.vx, self.vy = None, 0, 0.0, 0.0
            self.pad.right_joystick_float(0.0, 0.0)
            self.pad.update()
            self.drive_gyro(dx, dy)
            return
        if self.map_open:
            # wheel zooms the map; the mouse must not nudge the stick here
            self.menu = None
            self.vx = self.vy = 0.0
            self.pad.right_joystick_float(0.0, self.map_zoom())
            self.pad.update()
            return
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
        self.dsu.stop()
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
