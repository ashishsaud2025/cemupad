# CemuPad

Play Breath of the Wild on Cemu with a keyboard and mouse. The app creates a virtual Xbox 360 controller and feeds it your key presses and mouse movement, so Cemu sees a normal gamepad. Made so friends without a controller can play. Windows only.

## Files

| File | Purpose |
|---|---|
| `pad_gui.py` | Main app: settings window, key rebinding, camera, weapon wheel scrolling |
| `pad.py` | Older console-only version with fixed keys (optional) |
| `requirements.txt` | Python packages |
| `keyboard.json` | Your saved keys and settings. Created on first run, not in the repo |
| `mousecam/` | Optional mouse camera mod. Not in the repo, see below |

## Requirements

- Windows 10 or 11
- Python 3.9 or newer with Tcl/Tk (the python.org installer includes it)
- Cemu
- The ViGEmBus driver (installed with `vgamepad`)

## Install

1. Install Python from python.org and tick **Add Python to PATH**.
2. In this folder run:

   ```
   pip install -r requirements.txt
   ```

   Accept the ViGEmBus driver prompt if it appears. If Cemu can't see the controller later, install ViGEmBus manually and reboot.

## Run

```
py pad_gui.py
```

Keep the window open while you play.

## Set up Cemu (one time)

1. Start `pad_gui.py`, then open Cemu and go to **Options > Input settings**.
2. Add a controller profile, set the API to the virtual Xbox 360 controller (XInput or SDL) and pick Controller 1.
3. In the app, choose an input in the dropdown and press **Send**. Within 4 seconds click the matching field in Cemu. Repeat for every button, ZL, ZR and all eight stick directions.
4. Save the profile in Cemu.

## Playing

1. Start the game in Cemu. The app only reacts while the focused window is a running game in `cemu.exe`.
2. Press **F8** to turn it on or off, or click the status button at the top.
3. Click a key box in the app to rebind it, then press the new key. `Esc` and `F8` can't be used. A key can only do one thing, so reassigning it clears the old action.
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
| Use rune (L) | G |
| Throw weapon (R) | R |
| Inventory (+) | Tab |
| Map (-) | M |
| Crouch (left stick click) | C |
| Scope (right stick click) | V |
| D-pad up / down / left / right | 1 / 2 / 3 / 4 |

Scroll wheel opens the weapon menu and moves through items. Hold Q (or 3) first to scroll shields instead.

## Mouse camera mod (optional)

Without the mod, the mouse is recentered every frame and turned into right stick movement. With it, the mod reads the mouse itself, which gives a smoother camera and mouse control of Magnesis.

The mod is someone else's compiled work, so it is not included here. Download BOTW Mousecam Rewrite from its official Nexus Mods page only, and scan it on VirusTotal first. It runs as administrator and injects into Cemu.

1. Put `mousecam-companion.exe`, `botw-mousecam-rewrite.dll` and `mousecam_config.json` in a `mousecam` folder next to `pad_gui.py`.
2. In the app, tick **Use the mod for the camera** and adjust the sliders.
3. Click **Save settings and open mod** and approve the Windows administrator prompt.
4. In the mod window click **Inject**, then press **F2** in game to toggle the mod camera.
5. After changing mod settings, save and inject again.

## Old console version

```
python pad.py bind    # one time, like Send in the app
python pad.py         # F8 on/off, F10 quit
```

Keys and sensitivity are set at the top of `pad.py`.

## Troubleshooting

- **Nothing happens in game:** the app must be ON and the focused window must be a running game in `cemu.exe`. Menus and settings dialogs are ignored on purpose.
- **Cemu doesn't see the controller:** check ViGEmBus is installed and the Cemu input API matches.
- **Cursor stays hidden after a crash:** start `pad_gui.py` again and close it normally, or sign out and back in.
- **Settings not saving:** make sure the folder is writable.

## Limitations

- Motion controls (some shrines) are not supported.
- Windows only.
