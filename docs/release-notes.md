Play Breath of the Wild on Cemu with a keyboard and mouse. The app creates a virtual Xbox 360 controller, so Cemu sees a normal gamepad. Windows only. Needs Cemu 2.6 or Cemu Experimental for the mouse camera.



## What's new in v0.10



- **Controller profile button:** under **Map inputs in Cemu**, click **Controller profile**, pick the folder that contains `Cemu.exe` and press **Install**. CemuPad writes its controller profiles into Cemu's `controllerProfiles` folder, loads `CemuPad` as Controller 1 (Xbox 360 pad plus the DSU gyro source), backs up the old files and adds the DSU entry to `settings.xml` if missing.
- **Two profiles:** `CemuPad` (Xbox 360 pad and DSU gyro) and `CemuPad No Gyro` (Xbox 360 pad only). CemuPad cannot install profiles while Cemu is running.
- **Profile install logs:** every step (folders checked, files written, backups, settings changes, errors) is shown in the **All** and **App** log tabs.
- **README:** documents where Cemu keeps its profiles (`%APPDATA%\Cemu`) and the new install step.



## What's new in v0.9.1



- **App icon:** CemuPad now shows its gamepad icon on the window, in the Windows taskbar and on the exe.



## What's new in v0.9



- **New Qt window:** the settings window is rebuilt with PySide6 and keeps the dark teal look, with smoother scrolling. Tcl/Tk is no longer needed.
- **Input on its own thread:** keys, mouse, gamepad, gyro and the camera mod now run in a background engine, so scrolling or redrawing the window no longer delays input.
- **Log tabs:** the log is split into **All**, **App**, **Camera mod** and **DSU gyro**, and records controller, focus, gyro and DSU activity.
- **Input fixes:** game input pauses while the app is sending keys to Cemu, and the cursor keeps re-hiding while input is captured.
- **DSU fixes:** the gyro server now matches Cemu's version and port replies, so Cemu reliably sees it as a motion controller.



## Before you start



Install the ViGEmBus driver once. In PowerShell or Command Prompt:



```

winget install --id ViGEm.ViGEmBus -e

```



Reboot if the installer asks.



## Install



1. Download the `CemuPad` zip from this page and unzip it anywhere.

2. Run `CemuPad.exe`. Keep its window open while you play.



## Set up Cemu (one time)



1. In CemuPad click **Controller profile**, pick the folder that contains `Cemu.exe` and press **Install**. Close Cemu first if it is running, then start Cemu after installing.

2. To set it up by hand instead: in Cemu go to Options > Input settings. Add a controller profile, pick the virtual Xbox 360 controller as the API and set it as Controller 1.

3. In CemuPad choose an input in the dropdown and press Send. Within 4 seconds, click the matching field in Cemu.

4. Repeat for every button, ZL, ZR and all eight stick directions, then save the profile in Cemu.



## Play



Start the game, then press F8 to turn CemuPad on or off. It only reacts while the focused window is a game in Cemu. Click any key box in the app to rebind it. The two buttons at the top open the default key map and the controller layout.



Move with W A S D, look with the mouse, attack with left click, bow with right click, lock on with middle click, shield with Q. The scroll wheel opens the weapon menu. While aiming, it changes bows, or arrows if you hold Ctrl. The full list is in the README.



## Mouse camera (optional)



1. Start Cemu and load your save.

2. F8 turns the controller and the mouse camera on together, and injects the mod if it isn't loaded. Wait for `Camera: found`, then open and close the inventory a few times until `Menus: found`.

3. That's it. There is no F2 to press: turning the controller off with F8 turns the mouse camera off with it.



If injecting says access denied, click Restart as administrator.



## Heads up



The exe is not code signed and it loads a DLL into Cemu, so Windows or your antivirus may warn about it. The source is in this repo, including the mouse camera mod under `third_party`, and the exe is built from it. The mod is BOTW Mousecam Rewrite, MIT licensed, see `MOUSECAM-LICENSE`.

