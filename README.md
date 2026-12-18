# CemuPad

Play Breath of the Wild on Cemu with a keyboard and mouse. The app creates a virtual Xbox 360 controller and feeds it your key presses and mouse movement, so Cemu sees a normal gamepad. Made so friends without a controller can play. Windows only.

![The CemuPad settings window](docs/cemupad.png)

## Files

| File | Purpose |
|---|---|
| `src/pad_gui.py` | Settings window (Qt): key rebinding, mod options, log tabs |
| `src/engine.py` | Input loop on its own thread: keys, camera, weapon wheel and zoom, gyro |
| `src/dsu.py` | Motion server that feeds the simulated gyro to Cemu (DSU protocol) |
| `src/cemu_profiles.py` | Writes CemuPad's controller profiles into Cemu and loads them |
| `src/modbridge.py` | Loads the mouse camera mod into Cemu and talks to it |
| `tools/pad.py` | Older console-only version with fixed keys (optional) |
| `requirements.txt` | Python packages |
| `scripts/build_mod.bat` | Builds the mod DLL from `third_party` |
| `scripts/release.bat` | Run `scripts\release.bat v0.5` from the repo root: builds the exe and the DLL, zips them into `release/` and publishes a GitHub release |
| `docs/release-notes.md` | Notes attached to each release |
| `docs/cemupad.png`, `docs/cemupad-log-window.png` | Screenshots used in this README |
| `docs/keyboard-mapping.png`, `docs/controller-labels.png` | Reference cards, also shown by the app |
| `third_party/` | Source of the mouse camera mod, with its own licence |
| `tools/` | Scripts used to search Cemu's memory for the camera |
| `keyboard.json` | Your saved keys and settings. Created on first run, not in the repo |
| `mousecam/` | Where `botw-mousecam-rewrite.dll` goes. Not in the repo |

## Requirements

- Windows 10 or 11
- Python 3.9 or newer
- Cemu (2.6 or Cemu Experimental if you use the mouse camera mod)
- The ViGEmBus driver (installed with `vgamepad`)
- Visual Studio 2022, only if you build the mod DLL yourself

## Install

1. Install Python from python.org and tick **Add Python to PATH**.
2. In this folder run:

   ```
   pip install -r requirements.txt
   ```

   Accept the ViGEmBus driver prompt if it appears. If Cemu can't see the controller later, install ViGEmBus manually and reboot.
3. Start the app (see **Run** below), click **Controller profile**, pick the folder that contains `Cemu.exe` and press **Install**. CemuPad writes and loads its controller profiles in Cemu; see **Set up Cemu (one time)** for the details and the manual alternative.

## Run

```
py src\pad_gui.py
```

Keep the window open while you play.

## Set up Cemu (one time)

The quick way:

1. Start `src\pad_gui.py`. Under **Map inputs in Cemu**, click **Controller profile**.
2. Pick the folder that contains `Cemu.exe` and press **Install**.
3. CemuPad writes its profiles into Cemu's `controllerProfiles` folder, loads `CemuPad` as Controller 1 (Xbox 360 pad plus the DSU gyro source) and keeps a backup of the old `controller0.xml`. Start Cemu to use it.

Cemu keeps its user data, including `controllerProfiles`, in `%APPDATA%\Cemu` (usually `C:\Users\<you>\AppData\Roaming\Cemu`), not next to `Cemu.exe`. So when you pick the folder that contains `Cemu.exe`, CemuPad finds that data folder automatically. If Cemu is in portable mode (the chosen folder has a `portable` marker, or already contains `controllerProfiles` or `settings.xml`), the profiles go into the chosen folder instead. You can also point the dialog directly at `%APPDATA%\Cemu`.

`CemuPad` is loaded as Controller 1 and includes the DSU gyro controller. `CemuPad No Gyro` is saved as a second profile with only the Xbox 360 pad; to use it, select it in Cemu's input settings and click **Load**. Restart Cemu after installing.

To set it up by hand instead:

1. Start `src\pad_gui.py`, then open Cemu and go to **Options > Input settings**.
2. Add a controller profile, set the API to the virtual Xbox 360 controller (XInput or SDL) and pick Controller 1.
3. In the app, choose an input in the dropdown and press **Send**. Within 4 seconds click the matching field in Cemu. Repeat for every button, ZL, ZR and all eight stick directions.
4. Save the profile in Cemu.

## Playing

1. Start the game in Cemu. The app only reacts while the focused window is a running game in `cemu.exe`.
2. Press **F8** to turn it on or off, or click the status button at the top. With **Use the mod for the camera** ticked, F8 switches the game's mouse camera with it, and injects the mod if it isn't loaded yet.
3. Click a key box in the app to rebind it, then press the new key. `Esc`, `F8` and `F3` can't be used. A key can only do one thing, so reassigning it clears the old action.
4. **Reset keys** restores the defaults. **Camera speed** sets mouse turning when the mod is off.

### Default keys

| Action | Key |
|---|---|
| Move | W A S D |
| Camera | Mouse |
| Interact (A) | E |
| Sprint / cancel (B) | Shift |
| Jump (X) | Space |
| Attack (Y) | Left click |
| Lock-on (ZL) | Middle click |
| Shield (ZL) | Q (Q + E to parry) |
| Bow (ZR) | Right click |
| Arrow wheel (hold while aiming) | Ctrl |
| Use rune (L) | G |
| Throw weapon (R) | R |
| Inventory (+) | Tab |
| Map (-) | M |
| Crouch (left stick click) | C |
| Scope (right stick click) | V |
| D-pad up / down / left / right | 1 / 2 / 3 / 4 |

When no weapon is drawn (right click, middle click, Q, Ctrl and 3 are all released), the scroll wheel zooms the mouse camera: up moves closer to Link, down moves farther away. It needs the mouse camera mod.

While the map is open (M), the scroll wheel zooms it: up zooms in, down zooms out.

With a weapon drawn, the scroll wheel opens the weapon menu and moves through items. Hold Q (or 3) first to scroll shields instead.

While aiming (right click held), the wheel changes bows. Hold Ctrl as well to change arrows.

![Default keyboard and mouse bindings](docs/keyboard-mapping.png)

![Controller button names](docs/controller-labels.png)

The **Keyboard & mouse** and **Controller layout** buttons in the app open these two cards. They show the defaults, so they may differ from keys you have rebound.

### Log

The panel at the bottom of the window shows what the app is doing. The tabs split it into **All**, **App**, **Camera mod** and **DSU gyro**.

![The CemuPad log tabs](docs/cemupad-log-window.png)

## Gyro for shrines (optional)

Some shrines (the tilting maze puzzles) need the GamePad's motion sensors. The virtual Xbox 360 pad has none, so the app also acts as a motion server (DSU, UDP port 26760) and turns the mouse into a tilting pad.

If you used the **Controller profile** button, the DSU controller and motion are already set up; skip to the playing steps below. To set it up by hand, or if you chose **CemuPad No Gyro**, use these one-time Cemu settings:

1. Start CemuPad first, so Cemu can see its motion server, then start Cemu.
2. Open **Options > Input settings** and pick **Controller 1**, the Wii U GamePad profile that already has your keyboard controller (the virtual Xbox 360 pad).
3. Add a second controller to that profile with the API **DSUController** and choose **Controller 1** in its list. The server and port are `127.0.0.1` and `26760`.
4. Open that controller's settings (the button between **Calibrate** and **Pair**), tick **Use motion**, then save the profile.

Keep both controllers in the one profile: the Xbox 360 pad gives the buttons and the DSU controller gives the motion.

Every time you play, start CemuPad first and Cemu second. Wait for **DSU client connected** in the log (the **DSU gyro** tab) before pressing F3. If you started Cemu first, close it and start it again with CemuPad already running.

Playing:

1. Turn the app on with **F8** and focus Cemu as usual.
2. Press **F3** to enter gyro mode. The status button changes to "Gyro mode". The mouse now tips the pad instead of turning the camera: move it right or left to roll, forward or back to pitch. The pad stays tipped where you leave it.
3. Press **F3** again to leave. Entering gyro mode always starts level, so leaving and re-entering recentres the tilt.

Keys and the left stick still work in gyro mode. If a tilt goes the wrong way, or too fast or slow, change `GYRO_INVERT_PITCH`, `GYRO_INVERT_ROLL` or `GYRO_DEG_PER_COUNT` at the top of `src/pad_gui.py`. F3 can't be rebound to another action.

## Mouse camera mod (optional)

Without the mod, the mouse is recentered every frame and turned into right stick movement. With it, the game camera is moved directly, which is smoother and lets the mouse steer Magnesis.

The mod is BOTW Mousecam Rewrite. Its source is in `third_party/botw-mousecam`. `src/pad_gui.py` does the job of the mod's own companion app: it loads the DLL into Cemu, sends it your settings and shows what it found. The companion exe is not used.

You need `botw-mousecam-rewrite.dll` in the `mousecam` folder. Either:

- build it: install Visual Studio 2022 with the C++ desktop workload, open the **x64 Native Tools Command Prompt for VS 2022** in this folder and run `scripts\build_mod.bat`, or
- download it from the mod's Nexus Mods page and scan it on VirusTotal first. Building is safer, because the DLL has to match the source in `third_party`.

To use it:

1. Start `src\pad_gui.py`, start Cemu and load your save.
2. Click **Inject** in the mod panel, or tick **Inject when Cemu starts**. You don't have to: turning the controller on with F8 injects it too.
3. Wait for `Camera: found`. Then open and close the inventory a few times until `Menus: found`. Without it, loading a new area breaks the camera and you have to eject and inject again.
4. The mouse camera follows F8: on with the controller, off with it. There is no second switch to press. Until the mod is loaded, or if **Use the mod for the camera** is cleared, the normal mouse camera is used.

Settings apply straight away. **Rescan** makes the mod search for the camera again, and **Eject** (or closing the app) removes it from Cemu.

If Cemu runs as administrator, injecting says access denied. Use **Restart as administrator** then. It is not needed otherwise.

The mouse does not move through menus. Use W A S D and the wheel there.

## Old console version

```
python tools\pad.py bind    # one time, like Send in the app
python tools\pad.py         # F8 on/off, F10 quit
```

Keys and sensitivity are set at the top of `tools/pad.py`.

## Troubleshooting

- **Nothing happens in game:** the app must be ON and the focused window must be a running game in `cemu.exe`. Menus and settings dialogs are ignored on purpose.
- **Cemu doesn't see the controller:** check ViGEmBus is installed and the Cemu input API matches.
- **Cursor stays hidden after a crash:** start `src\pad_gui.py` again and close it normally, or sign out and back in.
- **Settings not saving:** make sure the folder is writable.
- **Inject says the DLL was not found:** it must be at `mousecam\botw-mousecam-rewrite.dll`.
- **Mod loaded but `Camera` stays on searching:** the scan needs the game running in the open world. Click **Rescan**. Check **Cemu Experimental build** matches the Cemu you use.

## Limitations

- Gyro is simulated from the mouse tilt, not from a real sensor, so it suits tilt puzzles better than fine gyro aiming.
- Windows only.

## Licence

CemuPad is under the MIT licence, see `LICENSE`. The mouse camera mod in `third_party/botw-mousecam` is separate work under its own MIT licence, see `third_party/README.md`.
