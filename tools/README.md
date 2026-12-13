# tools

Scripts used to find the camera in Cemu's memory. Not needed to play. Run them from the open world with no menu open and `src/pad_gui.py` closed.

| Script | What it does |
|---|---|
| `camscan.py` | Read-only scanner, shared by the others |
| `camfind.py` | Turns the right stick with a virtual pad and narrows down camera candidates |
| `camhunt.py <offset>` | Takes a view matrix offset and lists positions and look-at pairs |
| `camtest.py` | Writes to those pairs to see which ones move the camera |
| `mousecam.py` | Mouse camera written from outside the process. Experimental, the game overwrites it and the view jumps |

Offsets from one run are in `addresses.md`.
