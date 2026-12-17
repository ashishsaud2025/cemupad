import atexit
import ctypes
import queue
import sys
import tkinter as tk
from tkinter import ttk
from pathlib import Path

import engine
import modbridge
from engine import ACTIONS, key_name

HERE = (Path(sys.executable).parent if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parent.parent)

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



def asset(name):
    """Locate a file shipped in docs/, both from source and inside the onefile exe."""
    root = Path(getattr(sys, "_MEIPASS", HERE))
    return root / "docs" / name


class App:
    def __init__(self, root):
        self.root = root
        self.engine = engine.Engine(HERE)
        self.shown = None
        self.map_window = None
        self.layout_text = None
        eng = self.engine

        root.title("Cemu Keyboard Controller")
        root.resizable(True, True)
        root.configure(bg=BG)
        self.buttons = {}
        self.auto_inject = tk.BooleanVar(value=eng.auto_inject)
        self.use_mod = tk.BooleanVar(value=eng.use_mod)
        self.setup_style()
        self.build_header()
        body = self.build_scroll_area()
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        left = tk.Frame(body, bg=BG)
        left.grid(row=0, column=0, sticky="nsew")
        right = tk.Frame(body, bg=BG)
        right.grid(row=0, column=1, sticky="nsew", padx=(20, 0))
        self.build_bindings(left, eng.sens)
        self.build_setup(left)
        self.build_mod_panel(right)
        self.refresh(eng.status)
        self.fit_window()
        root.protocol("WM_DELETE_WINDOW", self.close)
        eng.start()
        self.pump()

    def send_command(self, *message):
        self.engine.command(*message)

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
            self.send_command("sens", value)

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
        flat_button(row, "Rescan", lambda: self.send_command("rescan")
                    ).pack(side="left", fill="x", expand=True, padx=(4, 0))
        self.admin_button = flat_button(panel, "Restart as administrator",
                                        modbridge.restart_as_admin)
        self.admin_row = row

        section(panel, "Options", top=12)
        check(panel, "Use the mod for the camera", self.use_mod, self.mod_toggled)
        check(panel, "Inject when Cemu starts", self.auto_inject, self.auto_inject_changed)
        self.mod_vars = {}
        settings = self.engine.bridge.settings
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
        var = tk.DoubleVar(value=float(self.engine.bridge.settings[name]))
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
        self.send_command("speed", SPEEDS.index(choice))

    def mod_changed(self, name):
        try:
            value = self.mod_vars[name].get()
        except tk.TclError:
            return
        self.send_command("setting", name, value)

    def mod_toggled(self):
        self.send_command("use_mod", self.use_mod.get())

    def auto_inject_changed(self):
        self.send_command("auto_inject", self.auto_inject.get())

    def inject_clicked(self):
        self.send_command("inject_clicked")

    def change(self, name):
        self.buttons[name].config(text="Press a key", bg=ACCENT, fg=ON_ACCENT)
        self.send_command("rebind", name)

    def reset_keys(self):
        self.send_command("reset_keys")

    def send(self):
        self.send_command("send", self.bindable[self.choice.get()])

    def toggle(self):
        self.send_command("toggle")

    def log(self, text, source="app"):
        """Add a line to the All tab and to the tab for its source."""
        for box in (self.log_boxes["all"], self.log_boxes[source]):
            box.config(state="normal")
            box.insert("end", text + "\n")
            box.delete("1.0", "end - 201 lines")
            box.see("end")
            box.config(state="disabled")

    def pump(self):
        """Every 50 ms: show new log lines and redraw if the engine published news."""
        for _ in range(200):
            try:
                kind, source, text = self.engine.events.get_nowait()
            except queue.Empty:
                break
            self.log(text, source if source in self.log_boxes else "app")
        status = self.engine.status
        if status is not self.shown:
            self.refresh(status)
        self.root.after(50, self.pump)

    def refresh(self, status):
        self.shown = status
        for name, button in self.buttons.items():
            if status["waiting"] == name:
                button.config(text="Press a key", bg=ACCENT, fg=ON_ACCENT)
            else:
                button.config(text=key_name(status["keys"][name]), bg=FIELD, fg=TEXT)
        if status["enabled"] and status["gyro"]:
            self.status.config(text="Gyro mode  \u00b7  F3 to leave", bg=GREEN,
                               activebackground=GREEN)
        elif status["enabled"]:
            self.status.config(text="Controller ON  \u00b7  F8 to turn off", bg=GREEN,
                               activebackground=GREEN)
        else:
            self.status.config(text="Controller OFF  \u00b7  F8 to turn on", bg=ACCENT,
                               activebackground=ACCENT_HI)
        dots = {"red": RED, "amber": AMBER, "green": GREEN}
        self.pill_dot.config(fg=dots[status["dot"]])
        self.pill_text.config(text=status["summary"])
        self.mod_status.config(text=status["mod_text"])
        self.inject_button.config(text=status["inject_label"])
        if status["need_admin"]:
            self.admin_button.pack(pady=2, after=self.admin_row)
        else:
            self.admin_button.pack_forget()
        if status["save_failed"]:
            self.root.title("Could not save keyboard.json")
        if status["mod_text"] != self.layout_text:
            self.layout_text = status["mod_text"]
            self.root.after_idle(self.layout)

    def close(self):
        self.engine.stop()
        self.root.destroy()


if __name__ == "__main__":
    ctypes.WinDLL("user32").SetProcessDPIAware()
    ctypes.WinDLL("winmm").timeBeginPeriod(1)
    engine.show_cursor()
    atexit.register(engine.show_cursor)
    App(tk.Tk())
    tk.mainloop()
