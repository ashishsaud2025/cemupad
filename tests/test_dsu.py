import socket
import struct
import sys
import time
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import dsu


def client_packet(event, payload=b""):
    body = struct.pack("<I", event) + payload
    head = struct.pack("<4sHHII", b"DSUC", 1001, len(body), 0, 7)
    crc = zlib.crc32(head + body) & 0xFFFFFFFF
    return head[:8] + struct.pack("<I", crc) + head[12:] + body


def crc_ok(packet):
    clear = bytearray(packet)
    clear[8:12] = bytes(4)
    return zlib.crc32(bytes(clear)) & 0xFFFFFFFF == struct.unpack_from("<I", packet, 8)[0]


class PacketTest(unittest.TestCase):
    def test_sizes_match_the_protocol(self):
        data = dsu.build_packet(1, dsu.EV_DATA, dsu.pad_data(1, (0, -1, 0), (0, 0, 0), 5))
        version = dsu.build_packet(1, dsu.EV_VERSION, struct.pack("<HH", dsu.VERSION, 0))
        info = dsu.build_packet(1, dsu.EV_PORTS, dsu.pad_info() + b"\x01")
        self.assertEqual(len(data), 100)
        self.assertEqual(len(version), 24)
        self.assertEqual(len(info), 32)
        self.assertEqual(struct.unpack_from("<H", data, 6)[0], 84)
        self.assertTrue(crc_ok(data) and crc_ok(info) and crc_ok(version))

    def test_motion_lands_at_the_end(self):
        data = dsu.build_packet(1, dsu.EV_DATA, dsu.pad_data(1, (0.1, -0.9, 0.2), (3, 0, -4), 9))
        accel = struct.unpack_from("<3f", data, 76)
        gyro = struct.unpack_from("<3f", data, 88)
        self.assertAlmostEqual(accel[0], 0.1, places=5)
        self.assertAlmostEqual(gyro[2], -4.0, places=5)

    def test_parse_request_checks_crc(self):
        packet = client_packet(dsu.EV_DATA, b"\x00\x00" + bytes(6))
        self.assertEqual(dsu.parse_request(packet)[0], dsu.EV_DATA)
        broken = bytearray(packet)
        broken[-1] ^= 0xFF
        self.assertIsNone(dsu.parse_request(bytes(broken)))
        self.assertIsNone(dsu.parse_request(b"junk"))


class TiltTest(unittest.TestCase):
    def test_level_is_gravity_down(self):
        accel, gyro = dsu.Tilt().motion()
        self.assertEqual(accel, (-0.0, -1.0, 0.0))
        self.assertEqual(gyro, (0.0, 0.0, 0.0))

    def test_gravity_stays_unit_length_and_tilt_is_clamped(self):
        tilt = dsu.Tilt()
        tilt.move(500, -500, 0.01)
        self.assertEqual((tilt.pitch, tilt.roll), (60.0, -60.0))
        accel, _ = tilt.motion()
        self.assertAlmostEqual(sum(a * a for a in accel), 1.0, places=6)

    def test_rate_follows_movement(self):
        tilt = dsu.Tilt()
        tilt.move(0.0, 1.0, 0.01)
        self.assertAlmostEqual(tilt.motion()[1][2], 100.0, places=3)


class ServerTest(unittest.TestCase):
    def test_register_then_stream(self):
        server = dsu.DsuServer(log=lambda *_: None)
        if not server.start():
            self.skipTest("port in use")
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(2)
            sock.sendto(client_packet(dsu.EV_DATA, b"\x00\x00" + bytes(6)), ("127.0.0.1", dsu.PORT))
            packet = sock.recv(1024)
            self.assertEqual(len(packet), 100)
            self.assertEqual(packet[:4], b"DSUS")
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
