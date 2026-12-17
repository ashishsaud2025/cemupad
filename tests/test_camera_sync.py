import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pad_gui


class FakeBridge:
    def __init__(self, clock, active=False, loaded=True, camera=True):
        self.clock, self.active = clock, active
        self.loaded, self.camera = loaded, camera
        self.sent = []

    def state(self):
        return {"loaded": self.loaded, "camera": self.camera, "active": self.active}

    def camera_active(self):
        return self.active

    def request(self, name):
        self.sent.append(self.clock[0])
        self.active = not self.active


class Var:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


def make_app(bridge, enabled=True, use_mod=True):
    app = pad_gui.App.__new__(pad_gui.App)
    app.bridge, app.enabled = bridge, enabled
    app.gyro = False
    app.use_mod, app.toggle_at = Var(use_mod), float("-inf")
    app.logs = []
    app.log = lambda text, source="app": app.logs.append(text)
    app.release = lambda: None
    app.save = lambda: None
    app.poll = lambda: None
    return app


def run_ticks(app, clock, seconds, switch_at=None):
    """Drive sync_camera every 15 ms, optionally flipping the controller at switch_at."""
    step = 0.015
    for tick in range(int(round(seconds / step))):
        clock[0] = tick * step
        if switch_at is not None and clock[0] >= switch_at:
            app.enabled = not app.enabled
            switch_at = None
        app.sync_camera()


class CameraSyncTest(unittest.TestCase):
    def test_fast_off_switch_lands_on_the_final_state(self):
        clock = [0.0]
        bridge = FakeBridge(clock, active=False)
        app = make_app(bridge, enabled=True)
        with mock.patch("pad_gui.time.monotonic", lambda: clock[0]):
            run_ticks(app, clock, 1.0, switch_at=0.2)
        self.assertFalse(bridge.active)

    def test_requests_are_at_least_half_a_second_apart(self):
        clock = [0.0]
        bridge = FakeBridge(clock, active=False)
        app = make_app(bridge, enabled=True)
        with mock.patch("pad_gui.time.monotonic", lambda: clock[0]):
            run_ticks(app, clock, 1.0)
        gaps = [later - earlier for earlier, later in zip(bridge.sent, bridge.sent[1:])]
        self.assertTrue(bridge.sent, "the camera should have been turned on")
        self.assertTrue(all(gap >= 0.5 for gap in gaps), "a toggle was sent inside the 0.5 s gap")

    def test_sync_never_sends_while_the_mod_is_unticked(self):
        clock = [0.0]
        bridge = FakeBridge(clock, active=True)
        app = make_app(bridge, enabled=True, use_mod=False)
        with mock.patch("pad_gui.time.monotonic", lambda: clock[0]):
            run_ticks(app, clock, 0.6)
        self.assertEqual(bridge.sent, [])
        self.assertTrue(bridge.active)

    def test_unticking_the_mod_turns_a_live_camera_off(self):
        clock = [0.0]
        bridge = FakeBridge(clock, active=True)
        app = make_app(bridge, enabled=True, use_mod=False)
        app.mod_toggled()
        self.assertFalse(bridge.active)

    def test_unticking_with_the_camera_off_sends_nothing(self):
        clock = [0.0]
        bridge = FakeBridge(clock, active=False)
        app = make_app(bridge, enabled=True, use_mod=False)
        app.mod_toggled()
        self.assertEqual(bridge.sent, [])


if __name__ == "__main__":
    unittest.main()
