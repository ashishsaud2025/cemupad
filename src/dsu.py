"""Minimal DSU (Cemuhook) motion server.

Cemu reads motion (gyro and accelerometer) from DSU servers over UDP, and the
virtual Xbox 360 pad has no motion sensors. This serves one pad on slot 0 whose
motion comes from set_motion().

Packet layout: 16 byte header (magic, version 1001, payload length, CRC32 with
the CRC field zeroed, server id), then a u32 event type and the data.
"""
import math
import socket
import struct
import threading
import time
import zlib

PORT = 26760
VERSION = 1001
EV_VERSION, EV_PORTS, EV_DATA = 0x100000, 0x100001, 0x100002
CLIENT_TIMEOUT = 5.0
SEND_HZ = 120

# Resting level, gravity is on -Y (the DualShock layout Cemuhook uses).
LEVEL_ACCEL = (0.0, -1.0, 0.0)


def build_packet(server_id, event, payload):
    body = struct.pack("<I", event) + payload
    head = struct.pack("<4sHHII", b"DSUS", VERSION, len(body), 0, server_id)
    crc = zlib.crc32(head + body) & 0xFFFFFFFF
    return head[:8] + struct.pack("<I", crc) + head[12:] + body


def pad_info(connected=True):
    # slot, state (2 = connected), model (2 = full gyro), connection (2 = bluetooth),
    # mac, battery (5 = full)
    return struct.pack("<BBBB6sB", 0, 2 if connected else 0, 2, 2,
                       b"\x00\x00\x00\x00\x00\x01", 5)


def pad_data(counter, accel, gyro, timestamp_us):
    """The 80 byte pad data block: no buttons, sticks centred, motion as given."""
    out = pad_info()
    out += struct.pack("<BI", 1, counter)            # active, packet number
    out += struct.pack("<BBBB", 0, 0, 0, 0)          # buttons x2, home, touch click
    out += bytes([128, 128, 128, 128])               # sticks
    out += bytes(12)                                 # analog dpad and face buttons
    out += bytes(12)                                 # two touch points
    out += struct.pack("<Q", timestamp_us)
    out += struct.pack("<3f", *accel)
    out += struct.pack("<3f", *gyro)                 # pitch, yaw, roll in deg/s
    return out


def parse_request(data):
    """Return (event, body) for a valid client packet, else None."""
    if len(data) < 20 or data[:4] != b"DSUC":
        return None
    version, length, crc = struct.unpack_from("<HHI", data, 4)
    if version > VERSION or length < 4 or len(data) < 16 + length:
        return None
    packet = bytearray(data[:16 + length])
    packet[8:12] = bytes(4)
    if zlib.crc32(bytes(packet)) & 0xFFFFFFFF != crc:
        return None
    event = struct.unpack_from("<I", packet, 16)[0]
    return event, bytes(packet[20:])


class Tilt:
    """A virtual pad held in two hands: mouse movement tips it, it stays tipped."""
    MAX = 60.0

    def __init__(self):
        self.pitch = self.roll = 0.0
        self.rate_pitch = self.rate_roll = 0.0

    def reset(self):
        self.pitch = self.roll = self.rate_pitch = self.rate_roll = 0.0

    def move(self, d_pitch, d_roll, dt):
        pitch = max(-self.MAX, min(self.MAX, self.pitch + d_pitch))
        roll = max(-self.MAX, min(self.MAX, self.roll + d_roll))
        dt = max(dt, 1e-3)
        self.rate_pitch = (pitch - self.pitch) / dt
        self.rate_roll = (roll - self.roll) / dt
        self.pitch, self.roll = pitch, roll

    def motion(self):
        """(accel in g, gyro in deg/s) for the current tilt."""
        sr, cr = math.sin(math.radians(self.roll)), math.cos(math.radians(self.roll))
        sp, cp = math.sin(math.radians(self.pitch)), math.cos(math.radians(self.pitch))
        # world gravity (0, -1, 0) rotated into the tipped pad's frame: unit length
        return (-sr, -cr * cp, cr * sp), (self.rate_pitch, 0.0, self.rate_roll)


class DsuServer:
    def __init__(self, log=print):
        self.log = log
        self.sock = None
        self.running = False
        self.clients = {}
        self.lock = threading.Lock()
        self.accel, self.gyro = LEVEL_ACCEL, (0.0, 0.0, 0.0)
        self.server_id = int(time.time()) & 0xFFFFFFFF
        self.counter = 0
        self.start_time = time.monotonic()
        self.seen_requests = set()

    def set_motion(self, accel, gyro):
        self.accel, self.gyro = tuple(accel), tuple(gyro)

    def start(self):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.bind(("127.0.0.1", PORT))
            sock.settimeout(0.05)
        except OSError as error:
            self.log(f"Gyro server could not use UDP port {PORT}: {error}")
            return False
        self.sock, self.running = sock, True
        threading.Thread(target=self.listen, daemon=True).start()
        threading.Thread(target=self.stream, daemon=True).start()
        self.log(f"DSU gyro server listening on UDP {PORT}")
        return True

    def client_count(self):
        with self.lock:
            return len(self.clients)

    def stop(self):
        self.running = False
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass

    def listen(self):
        while self.running:
            try:
                data, addr = self.sock.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError:
                return
            request = parse_request(data)
            if request is None:
                continue
            event, body = request
            key = (addr, event)
            if key not in self.seen_requests:
                self.seen_requests.add(key)
                names = {EV_VERSION: "version", EV_PORTS: "ports", EV_DATA: "data"}
                self.log(f"DSU request from {addr[0]}:{addr[1]}: "
                         f"{names.get(event, hex(event))}")
            if event == EV_VERSION:
                # uint16 version + 2 bytes padding, matching Cemu's 24-byte VersionResponse.
                self.send(addr, EV_VERSION, struct.pack("<HH", VERSION, 0))
            elif event == EV_PORTS:
                count = struct.unpack_from("<i", body)[0] if len(body) >= 4 else 0
                for slot in body[4:4 + max(0, count)]:
                    if slot == 0:
                        # PadInfo (11 bytes) + is_active, matching Cemu's 32-byte PortInfo.
                        self.send(addr, EV_PORTS, pad_info() + b"\x01")
            elif event == EV_DATA:
                with self.lock:
                    new = addr not in self.clients
                    self.clients[addr] = time.monotonic()
                if new:
                    self.log(f"DSU client connected: {addr[0]}:{addr[1]}")

    def stream(self):
        step = 1.0 / SEND_HZ
        while self.running:
            now = time.monotonic()
            dropped = []
            with self.lock:
                dropped = [a for a, t in self.clients.items()
                           if now - t >= CLIENT_TIMEOUT]
                for a in dropped:
                    del self.clients[a]
                targets = list(self.clients)
            for addr in dropped:
                self.log(f"DSU client disconnected: {addr[0]}:{addr[1]}")
            if targets:
                self.counter = (self.counter + 1) & 0xFFFFFFFF
                stamp = int((now - self.start_time) * 1_000_000)
                payload = pad_data(self.counter, self.accel, self.gyro, stamp)
                for addr in targets:
                    self.send(addr, EV_DATA, payload)
            time.sleep(step)

    def send(self, addr, event, payload):
        try:
            self.sock.sendto(build_packet(self.server_id, event, payload), addr)
        except OSError:
            pass
