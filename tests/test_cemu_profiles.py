import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import cemu_profiles


class ProfileXmlTest(unittest.TestCase):
    def test_gyro_profile_is_valid_and_has_both_controllers(self):
        root = ET.fromstring(cemu_profiles.profile_xml("CemuPad", gyro=True))
        self.assertEqual(root.findtext("profile"), "CemuPad")
        self.assertEqual(root.findtext("type"), "Wii U GamePad")
        controllers = root.findall("controller")
        self.assertEqual(len(controllers), 2)
        pad, motion = controllers
        self.assertEqual(pad.findtext("api"), "SDLController")
        self.assertEqual(len(pad.findall("mappings/entry")), 24)
        self.assertEqual(motion.findtext("api"), "DSUController")
        self.assertEqual(motion.findtext("motion"), "true")
        self.assertEqual(motion.findtext("ip"), "127.0.0.1")
        self.assertEqual(motion.findtext("port"), "26760")

    def test_plain_profile_has_only_the_pad(self):
        root = ET.fromstring(cemu_profiles.profile_xml("CemuPad No Gyro", gyro=False))
        controllers = root.findall("controller")
        self.assertEqual(len(controllers), 1)
        self.assertEqual(controllers[0].findtext("api"), "SDLController")


class ResolveFolderTest(unittest.TestCase):
    def test_cemu_exe_folder_uses_appdata_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            base, appdata = Path(tmp), Path(tmp) / "roaming"
            cemu = base / "Cemu_2.6"
            cemu.mkdir()
            (cemu / "Cemu.exe").write_bytes(b"")
            appdata.mkdir()
            with mock.patch.dict(os.environ, {"APPDATA": str(appdata)}):
                data = cemu_profiles.resolve_data_folder(str(cemu))
            self.assertEqual(data, appdata / "Cemu")

    def test_portable_marker_keeps_profiles_next_to_the_exe(self):
        with tempfile.TemporaryDirectory() as tmp:
            cemu = Path(tmp) / "Cemu"
            cemu.mkdir()
            (cemu / "Cemu.exe").write_bytes(b"")
            (cemu / "portable").mkdir()
            self.assertEqual(cemu_profiles.resolve_data_folder(str(cemu)), cemu)

    def test_data_folder_can_be_given_directly(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "Cemu"
            (data / "controllerProfiles").mkdir(parents=True)
            self.assertEqual(cemu_profiles.resolve_data_folder(str(data)), data)

    def test_non_cemu_folder_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(cemu_profiles.ProfileError):
                cemu_profiles.resolve_data_folder(tmp)
            with self.assertRaises(cemu_profiles.ProfileError):
                cemu_profiles.resolve_data_folder(str(Path(tmp) / "missing"))


class InstallTest(unittest.TestCase):
    def test_install_writes_profiles_loads_slot_zero_and_backs_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            cemu = Path(tmp) / "Cemu_2.6"
            profiles = cemu / "controllerProfiles"
            profiles.mkdir(parents=True)
            old = profiles / "controller0.xml"
            old.write_text("<old />", encoding="utf-8")
            settings = cemu / "settings.xml"
            settings.write_text(
                '<?xml version="1.0" encoding="UTF-8"?>\n<content>\n'
                '    <Input>\n    </Input>\n</content>\n', encoding="utf-8")
            logs = []
            result = cemu_profiles.install(str(cemu), log=logs.append)
            self.assertTrue(any("Cemu data folder" in line for line in logs))
            self.assertTrue(any("Wrote CemuPad.xml" in line for line in logs))
            self.assertTrue(any("Backed up old controller0.xml" in line for line in logs))
            self.assertTrue(any("Loading CemuPad as Controller 1" in line for line in logs))
            self.assertTrue(any("Added the DSU gyro server" in line for line in logs))
            self.assertTrue(any("Restart Cemu" in line for line in logs))
            data = cemu
            # Picking a folder that already has controllerProfiles treats it as data.
            self.assertEqual(result["data_dir"], data)
            self.assertTrue((profiles / "CemuPad.xml").is_file())
            self.assertTrue((profiles / "CemuPad No Gyro.xml").is_file())
            self.assertEqual(
                (profiles / "controller0.xml").read_text(encoding="utf-8"),
                (profiles / "CemuPad.xml").read_text(encoding="utf-8"))
            saved = (profiles / "controller0.xml.bak").read_text(encoding="utf-8")
            self.assertEqual(saved, "<old />")
            settings_text = settings.read_text(encoding="utf-8")
            self.assertIn('<DSUC host="127.0.0.1" port="26760"/>', settings_text)
            self.assertIsNotNone(ET.fromstring(settings_text))
            self.assertTrue(result["settings_updated"])
            self.assertIn("controller0.xml", result["written"])

    def test_install_is_idempotent_and_does_not_duplicate_backups(self):
        with tempfile.TemporaryDirectory() as tmp:
            cemu = Path(tmp)
            (cemu / "Cemu.exe").write_bytes(b"")
            (cemu / "controllerProfiles").mkdir()
            cemu_profiles.install(str(cemu))
            backups = sorted(p.name for p in (cemu / "controllerProfiles").glob("*.bak*"))
            second = cemu_profiles.install(str(cemu))
            self.assertEqual(second["written"], [])
            self.assertEqual(second["backups"], [])
            self.assertEqual(
                sorted(p.name for p in (cemu / "controllerProfiles").glob("*.bak*")),
                backups)

    def test_install_refuses_while_cemu_is_running(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(cemu_profiles.ProfileError):
                cemu_profiles.install(tmp, cemu_running=True)


if __name__ == "__main__":
    unittest.main()
