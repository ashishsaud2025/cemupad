"""Create and install Cemu controller profiles for CemuPad.

Cemu stores the active controllers in controllerProfiles/controller0.xml and
saved profiles in controllerProfiles/<name>.xml. Pressing "Controller profile"
in the window writes the profiles below and makes CemuPad the active Controller 1,
without touching any other saved profiles.
"""
import os
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

GAMEPAD_UUID = "0_0300b9695e0400008e02000000007200"
GAMEPAD_MAPPINGS = (
    (1, 1), (2, 0), (3, 3), (4, 2),
    (5, 9), (6, 10), (7, 42), (8, 43),
    (9, 6), (10, 4),
    (11, 11), (12, 12), (13, 13), (14, 14),
    (15, 7), (16, 8),
    (17, 45), (18, 39), (19, 44), (20, 38),
    (21, 47), (22, 41), (23, 46), (24, 40),
)
GYRO_PROFILE = "CemuPad"
PLAIN_PROFILE = "CemuPad No Gyro"


class ProfileError(Exception):
    pass


def _gamepad_block():
    entries = "\n".join(
        f"""\t\t\t<entry>\n\t\t\t\t<mapping>{mapping}</mapping>\n\t\t\t\t<button>{button}</button>\n\t\t\t</entry>"""
        for mapping, button in GAMEPAD_MAPPINGS
    )
    return f"""\t<controller>
\t\t<api>SDLController</api>
\t\t<uuid>{GAMEPAD_UUID}</uuid>
\t\t<display_name>Xbox 360 Controller</display_name>
\t\t<rumble>0</rumble>
\t\t<axis>
\t\t\t<deadzone>0.25</deadzone>
\t\t\t<range>1</range>
\t\t</axis>
\t\t<rotation>
\t\t\t<deadzone>0.25</deadzone>
\t\t\t<range>1</range>
\t\t</rotation>
\t\t<trigger>
\t\t\t<deadzone>0.25</deadzone>
\t\t\t<range>1</range>
\t\t</trigger>
\t\t<mappings>
{entries}
\t\t</mappings>
\t</controller>"""


def _dsu_block():
    return """\t<controller>
\t\t<api>DSUController</api>
\t\t<uuid>0</uuid>
\t\t<display_name>Controller 1</display_name>
\t\t<motion>true</motion>
\t\t<axis>
\t\t\t<deadzone>0.25</deadzone>
\t\t\t<range>1</range>
\t\t</axis>
\t\t<rotation>
\t\t\t<deadzone>0.25</deadzone>
\t\t\t<range>1</range>
\t\t</rotation>
\t\t<trigger>
\t\t\t<deadzone>0.25</deadzone>
\t\t\t<range>1</range>
\t\t</trigger>
\t\t<ip>127.0.0.1</ip>
\t\t<port>26760</port>
\t\t<mappings />
\t</controller>"""


def profile_xml(name, gyro=True):
    controllers = [_gamepad_block()]
    if gyro:
        controllers.append(_dsu_block())
    body = "\n".join(controllers)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<emulated_controller>\n'
        f'\t<type>Wii U GamePad</type>\n'
        f'\t<profile>{name}</profile>\n'
        f'\t<toggle_display>0</toggle_display>\n'
        f'{body}\n'
        f'</emulated_controller>\n'
    )


def resolve_data_folder(folder):
    """Return the folder Cemu reads controllerProfiles/settings.xml from."""
    if not folder or not str(folder).strip():
        raise ProfileError("Enter the folder that contains Cemu.exe.")
    raw = str(folder).strip().strip('"')
    path = Path(os.path.expandvars(raw)).expanduser()
    if not path.exists():
        raise ProfileError(f"Folder not found: {path}")
    if not path.is_dir():
        raise ProfileError(f"Not a folder: {path}")
    if (path / "controllerProfiles").is_dir() or (path / "settings.xml").is_file():
        return path
    if (path / "portable").exists():
        return path
    has_exe = any((path / name).is_file() for name in ("cemu.exe", "cemu_release.exe"))
    if not has_exe:
        raise ProfileError("Pick the folder that contains Cemu.exe.")
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    return base / "Cemu"


def _backup(path):
    if not path.exists():
        return None
    number = 1
    while True:
        suffix = ".bak" if number == 1 else f".bak{number}"
        candidate = path.with_name(path.name + suffix)
        if not candidate.exists():
            break
        number += 1
    shutil.copy2(path, candidate)
    return candidate


def _write_if_changed(path, text, backup=True):
    if path.exists():
        try:
            if path.read_text(encoding="utf-8") == text:
                return None, False
        except (OSError, UnicodeDecodeError):
            pass
    saved = _backup(path) if backup else None
    path.write_text(text, encoding="utf-8", newline="\n")
    return saved, True


def _ensure_dsu_setting(data_dir, say):
    """Add Cemu's global DSUC entry to settings.xml if it is missing."""
    path = data_dir / "settings.xml"
    if not path.is_file():
        say("settings.xml not found; skipped the DSU entry")
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        say("Could not read settings.xml; skipped the DSU entry")
        return None
    if re.search(r"<DSUC\b", text):
        say("DSU gyro server already configured in settings.xml")
        return None
    entry = '<DSUC host="127.0.0.1" port="26760"/>'
    if re.search(r"<Input\s*/>", text):
        new = re.sub(r"<Input\s*/>", f"<Input>\n        {entry}\n    </Input>", text, count=1)
    elif re.search(r"<Input\b[^>]*>.*?</Input>", text, re.S):
        new = re.sub(
            r"(<Input\b[^>]*>)(.*?)(</Input>)",
            lambda m: m.group(1) + m.group(2).rstrip() + f"\n        {entry}\n    " + m.group(3),
            text, count=1, flags=re.S)
    elif "</content>" in text:
        new = text.replace(
            "</content>",
            f'    <Input>\n        {entry}\n    </Input>\n</content>', 1)
    else:
        say("Could not find where to add the DSU entry in settings.xml; skipped it")
        return None
    try:
        ET.fromstring(new)
    except ET.ParseError:
        say("settings.xml is not valid XML; skipped the DSU entry")
        return None
    saved = _backup(path)
    path.write_text(new, encoding="utf-8", newline="")
    say(f"Added the DSU gyro server (127.0.0.1:26760) to settings.xml")
    if saved:
        say(f"Backed up old settings.xml to {saved.name}")
    return saved


def install(folder, cemu_running=False, log=None):
    """Write CemuPad's profiles and make CemuPad the active Controller 1."""
    say = log or (lambda _text: None)
    say(f"Installing controller profiles for Cemu folder: {folder}")
    if cemu_running:
        raise ProfileError("Close Cemu first, then install the controller profiles.")
    data_dir = resolve_data_folder(folder)
    say(f"Cemu data folder: {data_dir}")
    profiles_dir = data_dir / "controllerProfiles"
    say(f"Profiles folder: {profiles_dir}")
    try:
        if not profiles_dir.is_dir():
            say("Creating controllerProfiles folder")
        profiles_dir.mkdir(parents=True, exist_ok=True)
        profiles = {
            f"{GYRO_PROFILE}.xml": profile_xml(GYRO_PROFILE, gyro=True),
            f"{PLAIN_PROFILE}.xml": profile_xml(PLAIN_PROFILE, gyro=False),
        }
        written, backups = [], []
        for filename, text in profiles.items():
            saved, changed = _write_if_changed(profiles_dir / filename, text)
            if saved:
                backups.append(saved)
                say(f"Backed up old {filename} to {saved.name}")
            if changed:
                written.append(filename)
                say(f"Wrote {filename}")
            else:
                say(f"{filename} is already up to date")
        active = profiles_dir / "controller0.xml"
        say(f"Loading {GYRO_PROFILE} as Controller 1 in controller0.xml")
        saved, changed = _write_if_changed(active, profiles[f"{GYRO_PROFILE}.xml"])
        if saved:
            backups.append(saved)
            say(f"Backed up old controller0.xml to {saved.name}")
        if changed and "controller0.xml" not in written:
            written.append("controller0.xml")
        if changed:
            say(f"Wrote controller0.xml ({GYRO_PROFILE})")
        else:
            say("controller0.xml already loads CemuPad")
        settings_backup = _ensure_dsu_setting(data_dir, say)
        if settings_backup:
            backups.append(settings_backup)
        say("Restart Cemu to apply the controller profiles")
        return {
            "data_dir": data_dir,
            "profiles_dir": profiles_dir,
            "written": written,
            "loaded": "controller0.xml",
            "backups": backups,
            "settings_updated": settings_backup is not None,
        }
    except OSError as error:
        raise ProfileError(f"Could not write the Cemu profiles: {error}") from error
