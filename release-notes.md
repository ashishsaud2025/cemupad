Play Breath of the Wild on Cemu with a keyboard and mouse. The app creates a virtual Xbox 360 controller, so Cemu sees a normal gamepad. Windows only. Needs Cemu 2.6 or Cemu Experimental for the mouse camera.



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



1. In Cemu go to Options > Input settings. Add a controller profile, pick the virtual Xbox 360 controller as the API and set it as Controller 1.

2. In CemuPad choose an input in the dropdown and press Send. Within 4 seconds, click the matching field in Cemu.

3. Repeat for every button, ZL, ZR and all eight stick directions, then save the profile in Cemu.



## Play



Start the game, then press F8 to turn CemuPad on or off. It only reacts while the focused window is a game in Cemu. Click any key box in the app to rebind it.



Move with W A S D, look with the mouse, attack with left click, bow with right click, lock on with middle click, shield with Q. The scroll wheel opens the weapon menu. While aiming, it changes bows, or arrows if you hold Ctrl. The full list is in the README.



## Mouse camera (optional)



1. Start Cemu and load your save.

2. Click Inject in the Mouse camera mod panel.

3. Wait for `Camera: found`, then open and close the inventory a few times until `Menus: found`.

4. Press F2 in game to switch the mouse camera on or off.



If injecting says access denied, click Restart as administrator.



## Heads up



The exe is not code signed and it loads a DLL into Cemu, so Windows or your antivirus may warn about it. The source is in this repo, including the mouse camera mod under `third_party`, and the exe is built from it. The mod is BOTW Mousecam Rewrite, MIT licensed, see `MOUSECAM-LICENSE`.

