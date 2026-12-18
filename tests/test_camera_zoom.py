import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import engine
import modbridge


class FakeBridge:
    def __init__(self, zoom=0.0):
        self.settings = {"camera_zoom": zoom}
        self.pushed = 0

    def push(self):
        self.pushed += 1


class DummyMemory:
    pass


def make_app(bridge):
    app = engine.Engine.__new__(engine.Engine)
    app.bridge = bridge
    app.notches = 0
    app.menu = None
    app.logs = []
    app.saved = 0
    app.log = lambda text, source="app": app.logs.append((source, text))
    app.save = lambda: setattr(app, "saved", app.saved + 1)
    return app


class CameraZoomTest(unittest.TestCase):
    def test_scroll_up_moves_the_camera_closer(self):
        bridge = FakeBridge()
        app = make_app(bridge)
        app.notches = -2
        app.zoom_camera()
        self.assertEqual(bridge.settings["camera_zoom"], -1.0)
        self.assertEqual(app.notches, 0)
        self.assertEqual(bridge.pushed, 1)
        self.assertEqual(app.saved, 1)
        self.assertEqual(app.logs, [("mod", "Camera zoom: closer (distance 4.5)")])

    def test_scroll_down_moves_the_camera_farther(self):
        bridge = FakeBridge()
        app = make_app(bridge)
        app.notches = 2
        app.zoom_camera()
        self.assertEqual(bridge.settings["camera_zoom"], 1.0)
        self.assertEqual(
            app.logs, [("mod", "Camera zoom: farther (distance 6.5)")])

    def test_zoom_stops_at_the_limits_without_repeating_work(self):
        bridge = FakeBridge()
        app = make_app(bridge)
        app.notches = -20
        app.zoom_camera()
        self.assertEqual(bridge.settings["camera_zoom"], modbridge.CAMERA_ZOOM_MIN)
        self.assertEqual(bridge.pushed, 1)
        app.notches = -1
        app.zoom_camera()
        self.assertEqual(bridge.settings["camera_zoom"], modbridge.CAMERA_ZOOM_MIN)
        self.assertEqual(bridge.pushed, 1)
        self.assertEqual(app.saved, 1)

        app.notches = 20
        app.zoom_camera()
        self.assertEqual(bridge.settings["camera_zoom"], modbridge.CAMERA_ZOOM_MAX)
        self.assertEqual(bridge.pushed, 2)

    def test_no_scroll_notches_changes_nothing(self):
        bridge = FakeBridge(zoom=1.0)
        app = make_app(bridge)
        app.zoom_camera()
        self.assertEqual(bridge.settings["camera_zoom"], 1.0)
        self.assertEqual(bridge.pushed, 0)
        self.assertEqual(app.logs, [])

    def test_weapon_actions_keep_the_wheel_on_the_weapon_menu(self):
        for action in engine.WEAPON_ACTIONS:
            self.assertFalse({action}.isdisjoint(engine.WEAPON_ACTIONS))
        self.assertTrue(set().isdisjoint(engine.WEAPON_ACTIONS))
        self.assertTrue({"up", "a"}.isdisjoint(engine.WEAPON_ACTIONS))


class BridgeZoomTest(unittest.TestCase):
    def test_camera_zoom_setting_is_pushed_and_clamped(self):
        bridge = modbridge.Bridge(None)
        bridge.mem = DummyMemory()
        bridge.push()
        self.assertEqual(bridge.mem.camera_zoom, 0.0)
        bridge.settings["camera_zoom"] = 99
        bridge.push()
        self.assertEqual(bridge.mem.camera_zoom, modbridge.CAMERA_ZOOM_MAX)
        bridge.settings["camera_zoom"] = -99
        bridge.push()
        self.assertEqual(bridge.mem.camera_zoom, modbridge.CAMERA_ZOOM_MIN)


if __name__ == "__main__":
    unittest.main()
