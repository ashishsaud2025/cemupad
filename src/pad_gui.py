"""CemuPad window, built with Qt. All the input work lives in engine.py."""
import atexit
import ctypes
import queue
import sys
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPlainTextEdit, QPushButton,
    QScrollArea, QSlider, QTabWidget, QVBoxLayout, QWidget)

import cemu_profiles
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
LOG_TABS = (("all", "All"), ("app", "App"), ("mod", "Camera mod"), ("dsu", "DSU gyro"))

BG, HEADER, CARD, FIELD = "#12161b", "#161b21", "#1a2027", "#232a33"
LINE, EDGE = "#2a323c", "#3a4452"
TEXT, MUTED, TINT = "#e6e9ed", "#9aa4b0", "#7fd9c8"
ACCENT, ACCENT_HI, ON_ACCENT = "#3ec9b0", "#5fe0c9", "#0b1f1b"
AMBER, GREEN, RED = "#e0a84a", "#8fd18f", "#e06c6c"
DOTS = {"red": RED, "amber": AMBER, "green": GREEN}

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

STYLE = f"""
* {{ font-family: "Segoe UI"; font-size: 10pt; color: {TEXT}; }}
QMainWindow, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {BG}; }}
QScrollArea {{ border: none; }}
QWidget#header {{ background: {HEADER}; border-bottom: 1px solid {LINE}; }}
QFrame#card {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 10px; }}
QFrame#card QLabel, QFrame#card QCheckBox {{ background: transparent; }}
QLabel#title {{ font-size: 14pt; font-weight: 600; }}
QLabel#heading {{ font-size: 11pt; font-weight: 600; }}
QLabel#muted, QLabel#subtitle {{ color: {MUTED}; font-size: 9pt; }}
QLabel#section {{ color: {TINT}; font-size: 8pt; font-weight: 700; letter-spacing: 1px; }}
QLabel#value {{ color: {TINT}; font-family: Consolas; font-weight: 700; }}
QLabel#badge {{ color: {MUTED}; font-size: 8pt; font-weight: 700; border: 1px solid {EDGE};
               border-radius: 4px; padding: 0 5px; }}
QFrame#rule {{ background: {LINE}; max-height: 1px; border: none; }}
QWidget#pill {{ background: {FIELD}; border-radius: 12px; }}
QWidget#pill QLabel {{ background: transparent; font-size: 9pt; }}

QPushButton {{ background: {FIELD}; border: 1px solid {EDGE}; border-radius: 6px;
              padding: 6px 14px; font-weight: 600; }}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton:pressed {{ background: {EDGE}; }}
QPushButton[primary="true"] {{ background: {ACCENT}; border-color: {ACCENT}; color: {ON_ACCENT}; }}
QPushButton[primary="true"]:hover {{ background: {ACCENT_HI}; border-color: {ACCENT_HI}; }}
QPushButton#keycap {{ font-family: Consolas; padding: 3px 0; min-width: 120px; }}
QPushButton#keycap[armed="true"] {{ background: {ACCENT}; color: {ON_ACCENT}; border-color: {ACCENT}; }}
QPushButton#status {{ background: {ACCENT}; border: none; color: {ON_ACCENT}; padding: 8px 18px; }}
QPushButton#status:hover {{ background: {ACCENT_HI}; }}
QPushButton#status[on="true"], QPushButton#status[on="true"]:hover {{ background: {GREEN}; }}

QCheckBox {{ spacing: 8px; padding: 2px 0; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {EDGE};
                       border-radius: 4px; background: {FIELD}; }}
QCheckBox::indicator:hover {{ border-color: {ACCENT}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}

QSlider::groove:horizontal {{ height: 4px; background: {LINE}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {ACCENT}; width: 14px; margin: -6px 0; border-radius: 7px; }}
QSlider::handle:horizontal:hover {{ background: {ACCENT_HI}; }}

QComboBox {{ background: {FIELD}; border: 1px solid {EDGE}; border-radius: 6px; padding: 5px 10px; }}
QComboBox:hover {{ border-color: {ACCENT}; }}
QLineEdit {{ background: {FIELD}; border: 1px solid {EDGE}; border-radius: 6px; padding: 5px 10px; }}
QLineEdit:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {FIELD}; border: 1px solid {EDGE};
                               selection-background-color: {ACCENT};
                               selection-color: {ON_ACCENT}; outline: none; }}

QTabWidget::pane {{ border: 1px solid {LINE}; border-radius: 6px; top: -1px; }}
QTabBar::tab {{ background: {FIELD}; color: {MUTED}; padding: 4px 10px; font-size: 9pt;
               border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; }}
QTabBar::tab:selected {{ background: {ACCENT}; color: {ON_ACCENT}; }}
QPlainTextEdit {{ background: #0e1216; color: {MUTED}; border: none; padding: 6px;
                  font-family: Consolas; font-size: 9pt; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {EDGE}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {ACCENT}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {EDGE}; border-radius: 4px; min-width: 30px; }}
QScrollBar::handle:horizontal:hover {{ background: {ACCENT}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{ background: {FIELD}; color: {TEXT}; border: 1px solid {EDGE}; }}
"""


def asset(name):
    """Locate a file shipped in docs/, both from source and inside the onefile exe."""
    root = Path(getattr(sys, "_MEIPASS", HERE))
    return root / "docs" / name


def set_flag(widget, name, value):
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def button(text, command, primary=False):
    widget = QPushButton(text.replace("&", "&&"))  # a lone & would become a shortcut
    widget.setCursor(Qt.PointingHandCursor)
    widget.clicked.connect(lambda: command())
    widget.setProperty("primary", primary)
    return widget


def label(text, name=""):
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    return widget


def card():
    frame = QFrame()
    frame.setObjectName("card")
    box = QVBoxLayout(frame)
    box.setContentsMargins(20, 16, 20, 16)
    return frame, box


def section(box, text, top=0):
    if top:
        box.addSpacing(top)
    box.addWidget(label(text.upper(), "section"))
    rule = QFrame()
    rule.setObjectName("rule")
    box.addWidget(rule)


class Slider(QWidget):
    """A labelled slider that snaps to a step and reports the snapped value."""

    def __init__(self, text, low, high, step, value, changed):
        super().__init__()
        self.low, self.step, self.changed = low, step, changed
        self.places = 2 if step < 0.1 else 1
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 6, 0, 0)
        box.setSpacing(2)
        head = QHBoxLayout()
        head.addWidget(label(text, "muted"))
        self.shown = label("", "value")
        head.addStretch()
        head.addWidget(self.shown)
        box.addLayout(head)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, round((high - low) / step))
        self.slider.setValue(round((value - low) / step))
        self.slider.setCursor(Qt.PointingHandCursor)
        self.slider.wheelEvent = lambda event: event.ignore()  # the page scrolls instead
        self.slider.valueChanged.connect(self.moved)
        box.addWidget(self.slider)
        self.shown.setText(f"{self.value():.{self.places}f}")

    def value(self):
        return round(self.low + self.slider.value() * self.step, 4)

    def moved(self, _):
        value = self.value()
        self.shown.setText(f"{value:.{self.places}f}")
        self.changed(value)


class MapViewer(QDialog):
    def __init__(self, parent, title, path):
        super().__init__(parent)
        self.setWindowTitle(f"{title} - Esc closes")
        pixmap = QPixmap(str(path))
        screen = self.screen().availableGeometry()
        limit = QSize(screen.width() - 100, screen.height() - 140)
        if pixmap.width() > limit.width() or pixmap.height() > limit.height():
            pixmap = pixmap.scaled(limit, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        image = QLabel()
        image.setPixmap(pixmap)
        area = QScrollArea()
        area.setWidget(image)
        box = QVBoxLayout(self)
        box.setContentsMargins(10, 10, 10, 10)
        box.addWidget(area)
        self.resize(pixmap.width() + 40, pixmap.height() + 40)


class ProfileDialog(QDialog):
    """Ask for the Cemu folder and install CemuPad's controller profiles."""

    def __init__(self, parent, initial=""):
        super().__init__(parent)
        self.parent_app = parent
        self.setWindowTitle("Controller profile")
        self.setMinimumWidth(560)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 18)
        box.setSpacing(10)
        box.addWidget(label("Install Cemu controller profiles", "heading"))
        box.addWidget(label(
            "Pick the folder that contains Cemu.exe. CemuPad adds its profiles "
            "to Cemu's controllerProfiles folder and loads CemuPad as Controller 1.",
            "muted"))
        box.addWidget(label("Cemu folder"))
        row = QHBoxLayout()
        self.path = QLineEdit(initial)
        self.path.setPlaceholderText(r"e.g. D:\Games\Cemu\Cemu_2.6")
        row.addWidget(self.path, 1)
        row.addWidget(button("Browse", self.browse))
        box.addLayout(row)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setObjectName("muted")
        self.status.setMinimumHeight(self.fontMetrics().lineSpacing() * 3)
        box.addWidget(self.status)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(button("Close", self.close))
        actions.addWidget(button("Install", self.install, primary=True))
        box.addLayout(actions)

    def browse(self):
        start = self.path.text().strip() or str(Path.home())
        chosen = QFileDialog.getExistingDirectory(self, "Select Cemu folder", start)
        if chosen:
            self.path.setText(str(Path(chosen)))

    def install(self):
        folder = self.path.text().strip()
        try:
            running = bool(modbridge.find_process(modbridge.CEMU_EXES))
            result = cemu_profiles.install(folder, cemu_running=running)
        except cemu_profiles.ProfileError as error:
            self.status.setStyleSheet(f"color: {RED};")
            self.status.setText(str(error))
            return
        self.parent_app.send_command("cemu_folder", folder)
        written = ", ".join(result["written"]) or "the profiles"
        text = (f"Installed {written} in {result['profiles_dir']}. "
                f"Loaded {result['loaded']} as Controller 1. Restart Cemu to apply.")
        if result["backups"]:
            names = ", ".join(path.name for path in result["backups"])
            text += f" Backups: {names}."
        self.status.setStyleSheet(f"color: {GREEN};")
        self.status.setText(text)
        self.parent_app.log(f"Controller profiles installed in {result['profiles_dir']}")
        if result["settings_updated"]:
            self.parent_app.log("Added the DSU gyro server to Cemu's settings.xml")


class App(QMainWindow):
    def __init__(self):
        super().__init__()
        self.engine = engine.Engine(HERE)
        self.shown = None
        self.viewer = None
        self.keycaps = {}
        self.vars = {}
        eng = self.engine
        self.setWindowTitle("Cemu Keyboard Controller")
        self.setWindowIcon(QIcon(str(asset("cemupad-icon.png"))))

        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.build_header())
        page = QWidget()
        columns = QHBoxLayout(page)
        columns.setContentsMargins(24, 20, 24, 20)
        columns.setSpacing(20)
        left = QVBoxLayout()
        left.addWidget(self.build_bindings(eng.sens))
        left.addWidget(self.build_setup())
        left.addStretch()
        columns.addLayout(left, 1)
        right = QVBoxLayout()
        right.addWidget(self.build_mod_panel())
        right.addStretch()
        columns.addLayout(right, 1)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(page)
        outer.addWidget(area, 1)
        self.setCentralWidget(root)
        self.setStyleSheet(STYLE)
        self.refresh(eng.status)
        screen = self.screen().availableGeometry()
        self.resize(min(max(self.sizeHint().width(), 980), screen.width() - 40),
                    min(max(self.sizeHint().height(), 700), screen.height() - 60))
        eng.start()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.pump)
        self.timer.start(50)

    def send_command(self, *message):
        self.engine.command(*message)

    # -- building ----------------------------------------------------------

    def build_header(self):
        bar = QWidget()
        bar.setObjectName("header")
        row = QHBoxLayout(bar)
        row.setContentsMargins(24, 14, 24, 14)
        row.addWidget(label("Cemu Keyboard Controller", "title"))
        row.addWidget(label("Keyboard and mouse bindings for Cemu", "subtitle"))
        row.addStretch()
        for text, title, filename in MAPS:
            row.addWidget(button(text, lambda t=title, f=filename: self.show_map(t, f)))
        pill = QWidget()
        pill.setObjectName("pill")
        inside = QHBoxLayout(pill)
        inside.setContentsMargins(12, 5, 14, 5)
        inside.setSpacing(6)
        self.pill_dot = QLabel("\u25cf")
        self.pill_text = QLabel()
        inside.addWidget(self.pill_dot)
        inside.addWidget(self.pill_text)
        row.addSpacing(6)
        row.addWidget(pill)
        self.status = QPushButton()
        self.status.setObjectName("status")
        self.status.setCursor(Qt.PointingHandCursor)
        self.status.clicked.connect(lambda: self.send_command("toggle"))
        row.addSpacing(6)
        row.addWidget(self.status)
        return bar

    def build_bindings(self, sens):
        frame, box = card()
        top = QHBoxLayout()
        top.addWidget(label("Key bindings", "heading"))
        top.addStretch()
        top.addWidget(label("Click a key to rebind", "muted"))
        box.addLayout(top)
        box.addSpacing(8)
        columns = QHBoxLayout()
        columns.setSpacing(28)
        for groups in GROUPS:
            col = QVBoxLayout()
            col.setSpacing(4)
            for g, (title, items) in enumerate(groups):
                section(col, title, top=0 if g == 0 else 12)
                for name, text, badge in items:
                    line = QHBoxLayout()
                    line.addWidget(label(text))
                    line.addStretch()
                    if badge:
                        line.addWidget(label(badge, "badge"))
                    cap = QPushButton()
                    cap.setObjectName("keycap")
                    cap.setCursor(Qt.PointingHandCursor)
                    cap.clicked.connect(lambda _=False, n=name: self.change(n))
                    line.addWidget(cap)
                    col.addLayout(line)
                    self.keycaps[name] = cap
            col.addStretch()
            columns.addLayout(col, 1)
        box.addLayout(columns)
        rule = QFrame()
        rule.setObjectName("rule")
        box.addSpacing(14)
        box.addWidget(rule)
        box.addSpacing(8)
        head = QHBoxLayout()
        head.addWidget(label("Camera speed"))
        head.addStretch()
        self.speed_label = label(str(sens), "value")
        head.addWidget(self.speed_label)
        box.addLayout(head)
        self.sens = QSlider(Qt.Horizontal)
        self.sens.setRange(5, 100)
        self.sens.setValue(sens)
        self.sens.setCursor(Qt.PointingHandCursor)
        self.sens.wheelEvent = lambda event: event.ignore()
        self.sens.valueChanged.connect(self.speed_moved)
        box.addWidget(self.sens)
        return frame

    def build_setup(self):
        frame, box = card()
        box.addWidget(label("Map inputs in Cemu", "heading"))
        box.addWidget(label("Pick an input, press Send, then click its box in Cemu "
                            "within 4 seconds.", "muted"))
        box.addSpacing(8)
        self.bindable = {a[0]: n for n, a in ACTIONS.items() if a[1] is not None}
        for side in ("Left", "Right"):
            for way in ("up", "down", "left", "right"):
                self.bindable[f"{side} stick {way}"] = (side, way)
        self.choice = QComboBox()
        self.choice.addItems(list(self.bindable))
        self.choice.setMinimumWidth(220)
        row = QHBoxLayout()
        row.addWidget(self.choice)
        row.addWidget(button("Send", self.send, primary=True))
        row.addStretch()
        row.addWidget(button("Reset keys", lambda: self.send_command("reset_keys")))
        box.addLayout(row)
        box.addSpacing(10)
        profile = QHBoxLayout()
        profile.addWidget(label("Install the Cemu controller profiles automatically.", "muted"))
        profile.addStretch()
        profile.addWidget(button("Controller profile", self.open_profile_dialog))
        box.addLayout(profile)
        return frame

    def open_profile_dialog(self):
        ProfileDialog(self, self.engine.cemu_folder).exec()

    def check(self, box, text, value, changed):
        widget = QCheckBox(text)
        widget.setChecked(bool(value))
        widget.setCursor(Qt.PointingHandCursor)
        widget.toggled.connect(changed)
        box.addWidget(widget)
        return widget

    def mod_check(self, box, name, text):
        return self.check(box, text, self.engine.bridge.settings[name],
                          lambda value, n=name: self.send_command("setting", n, value))

    def mod_slider(self, box, name, text, low, high, step):
        slider = Slider(text, low, high, step, float(self.engine.bridge.settings[name]),
                        lambda value, n=name: self.send_command("setting", n, value))
        box.addWidget(slider)
        return slider

    def build_mod_panel(self):
        frame, box = card()
        eng = self.engine
        settings = eng.bridge.settings
        box.addWidget(label("Mouse camera mod", "heading"))
        box.addSpacing(8)
        self.mod_status = QLabel()
        self.mod_status.setObjectName("muted")
        self.mod_status.setMinimumHeight(self.fontMetrics().lineSpacing() * 5 + 4)
        self.mod_status.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        box.addWidget(self.mod_status)
        row = QHBoxLayout()
        self.inject_button = button("Inject", lambda: self.send_command("inject_clicked"),
                                    primary=True)
        row.addWidget(self.inject_button, 1)
        row.addWidget(button("Rescan", lambda: self.send_command("rescan")), 1)
        box.addLayout(row)
        self.admin_button = button("Restart as administrator", modbridge.restart_as_admin)
        box.addWidget(self.admin_button)

        section(box, "Options", top=12)
        self.check(box, "Use the mod for the camera", eng.use_mod,
                   lambda value: self.send_command("use_mod", value))
        self.check(box, "Inject when Cemu starts", eng.auto_inject,
                   lambda value: self.send_command("auto_inject", value))
        for name, text in CHECKS:
            self.mod_check(box, name, text)
        first = self.mod_check(box, "fps_magnesis", "First person Magnesis")
        self.first_person = QWidget()
        inner = QVBoxLayout(self.first_person)
        inner.setContentsMargins(0, 0, 0, 0)
        for name, text, low, high, step in FIRST_PERSON:
            self.mod_slider(inner, name, text, low, high, step)
        box.addWidget(self.first_person)
        first.toggled.connect(self.first_person.setVisible)
        self.first_person.setVisible(first.isChecked())

        section(box, "Sensitivity", top=12)
        for name, text, low, high, step in SLIDERS:
            self.mod_slider(box, name, text, low, high, step)
        line = QHBoxLayout()
        line.addWidget(label("Magnesis speed", "muted"))
        line.addStretch()
        self.speed = QComboBox()
        self.speed.addItems(SPEEDS)
        self.speed.setCurrentIndex(max(0, min(2, int(settings["magnesis_speed_mode"]))))
        self.speed.currentIndexChanged.connect(lambda i: self.send_command("speed", i))
        line.addWidget(self.speed)
        box.addSpacing(8)
        box.addLayout(line)

        tabs = QTabWidget()
        self.logs = {}
        for name, title in LOG_TABS:
            view = QPlainTextEdit()
            view.setReadOnly(True)
            view.setMaximumBlockCount(200)
            view.setMinimumHeight(190)
            tabs.addTab(view, title)
            self.logs[name] = view
        box.addSpacing(12)
        box.addWidget(tabs)
        return frame

    # -- actions -----------------------------------------------------------

    def change(self, name):
        set_flag(self.keycaps[name], "armed", True)
        self.keycaps[name].setText("Press a key")
        self.send_command("rebind", name)

    def send(self):
        self.send_command("send", self.bindable[self.choice.currentText()])

    def speed_moved(self, value):
        self.speed_label.setText(str(value))
        self.send_command("sens", value)

    def show_map(self, title, filename):
        path = asset(filename)
        if not path.is_file():
            self.log(f"Image not found: {path}")
            return
        if self.viewer is not None:
            self.viewer.close()
        self.viewer = MapViewer(self, title, path)
        self.viewer.show()

    def log(self, text, source="app"):
        """Add a line to the All tab and to the tab for its source."""
        self.logs["all"].appendPlainText(text)
        self.logs[source if source in self.logs else "app"].appendPlainText(text)

    # -- engine messages ---------------------------------------------------

    def pump(self):
        """Every 50 ms: show new log lines and redraw if the engine published news."""
        for _ in range(200):
            try:
                _, source, text = self.engine.events.get_nowait()
            except queue.Empty:
                break
            self.log(text, source)
        status = self.engine.status
        if status is not self.shown:
            self.refresh(status)

    def refresh(self, status):
        self.shown = status
        for name, cap in self.keycaps.items():
            armed = status["waiting"] == name
            set_flag(cap, "armed", armed)
            cap.setText("Press a key" if armed else key_name(status["keys"][name]))
        if status["enabled"] and status["gyro"]:
            text = "Gyro mode  \u00b7  F3 to leave"
        elif status["enabled"]:
            text = "Controller ON  \u00b7  F8 to turn off"
        else:
            text = "Controller OFF  \u00b7  F8 to turn on"
        self.status.setText(text)
        set_flag(self.status, "on", status["enabled"])
        self.pill_dot.setStyleSheet(f"color: {DOTS[status['dot']]};")
        self.pill_text.setText(status["summary"])
        self.mod_status.setText(status["mod_text"])
        self.inject_button.setText(status["inject_label"])
        self.admin_button.setVisible(status["need_admin"])
        if status["save_failed"]:
            self.setWindowTitle("Could not save keyboard.json")

    def closeEvent(self, event):
        self.timer.stop()
        self.engine.stop()
        event.accept()


if __name__ == "__main__":
    ctypes.WinDLL("winmm").timeBeginPeriod(1)
    ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID("CemuPad")  # own taskbar icon
    engine.show_cursor()
    atexit.register(engine.show_cursor)
    application = QApplication(sys.argv)
    window = App()
    window.show()
    sys.exit(application.exec())
