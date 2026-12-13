import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from camsync import camera_request


def mod_state(active=False, camera=True, loaded=True):
    return {"loaded": loaded, "camera": camera, "active": active}


class CameraRequestTest(unittest.TestCase):
    def test_tick_box_off_never_requests(self):
        self.assertFalse(camera_request(True, False, mod_state(), 10.0, 0.0))

    def test_controller_off_turns_camera_off(self):
        self.assertTrue(camera_request(False, True, mod_state(active=True), 10.0, 0.0))

    def test_controller_on_turns_camera_on(self):
        self.assertTrue(camera_request(True, True, mod_state(active=False), 10.0, 0.0))

    def test_matching_state_requests_nothing(self):
        self.assertFalse(camera_request(True, True, mod_state(active=True), 10.0, 0.0))
        self.assertFalse(camera_request(False, True, mod_state(active=False), 10.0, 0.0))

    def test_camera_not_found_requests_nothing(self):
        self.assertFalse(camera_request(True, True, mod_state(camera=False), 10.0, 0.0))

    def test_dll_not_loaded_requests_nothing(self):
        self.assertFalse(camera_request(True, True, mod_state(loaded=False), 10.0, 0.0))

    def test_rate_limited_within_gap(self):
        self.assertFalse(camera_request(True, True, mod_state(), 10.2, 10.0))
        self.assertTrue(camera_request(True, True, mod_state(), 10.5, 10.0))

    def test_unticked_requests_nothing_even_when_camera_is_on(self):
        self.assertFalse(camera_request(True, False, mod_state(active=True), 10.0, 0.0))

    def test_camera_lost_while_on_requests_nothing(self):
        self.assertFalse(camera_request(False, True, mod_state(active=True, camera=False), 10.0, 0.0))


if __name__ == "__main__":
    unittest.main()
