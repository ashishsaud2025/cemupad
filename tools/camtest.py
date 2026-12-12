import ctypes
import sys
import time
from ctypes import wintypes

import numpy as np

import camhunt as ch
import camscan as cs

ANGLE = np.radians(30)
SECONDS = 1.5


def writer():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.WriteProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                     ctypes.c_size_t, ctypes.c_void_p]
    handle = k.OpenProcess(0x0008 | 0x0020, False, cs.find_pid())
    if not handle:
        sys.exit("Could not open Cemu for writing. Try running as administrator.")

    def write(addr, values):
        data = np.asarray(values, dtype=">f4").tobytes()
        k.WriteProcessMemory(handle, ctypes.c_void_p(addr), data, len(data), None)

    return write


def find_pairs(handle, spans, eye, forward):
    hits, pairs = [], {}
    with np.errstate(all="ignore"):
        for start, size in spans:
            for off in range(0, size, cs.CHUNK):
                a = ch.floats(handle, start + off, min(cs.CHUNK, size - off))
                if len(a) < 3:
                    continue
                found = ((np.abs(a[:-2] - eye[0]) < 0.02)
                         & (np.abs(a[1:-1] - eye[1]) < 0.02)
                         & (np.abs(a[2:] - eye[2]) < 0.02))
                hits += [start + off + int(i) * 4 for i in np.nonzero(found)[0]]
    for hit in hits:
        a = ch.floats(handle, hit + 12, 12)
        if len(a) == 3:
            v = a - eye
            d = np.linalg.norm(v)
            if np.isfinite(d) and 0.5 < d < 60 and v @ forward / d > 0.999:
                pairs[hit] = a
    return pairs


def try_write(handle, write, matrix, addrs, pairs, eye, forward):
    c, s = np.cos(ANGLE), np.sin(ANGLE)
    turn = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    old = {a: ch.floats(handle, a, 12) for a in addrs}
    live = [a for a in addrs if len(old[a]) == 3 and np.allclose(old[a], eye, atol=0.05)]
    best = 0.0
    end = time.monotonic() + SECONDS
    try:
        while live and time.monotonic() < end:
            for a in live:
                write(a, pairs[a] + turn @ (eye - pairs[a]))
            now = ch.camera(handle, matrix)[1]
            angle = np.degrees(np.arccos(np.clip(now @ forward, -1, 1)))
            best = max(best, float(angle))
            time.sleep(0.001)
    finally:
        for a in live:
            write(a, old[a])
    time.sleep(1.0)
    return best


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: py camtest.py 0x3a1cc7c4")
    handle, base, spans = cs.attach()
    matrix = base + int(sys.argv[1], 16)
    write = writer()
    cs.countdown(8, "SAVE THE GAME FIRST. Then click Cemu, stand in the open and do not touch anything.")
    eye, forward = ch.camera(handle, matrix)
    pairs = find_pairs(handle, spans, eye, forward)
    print(f"{len(pairs)} position + look-at pairs to test.")

    everything = try_write(handle, write, matrix, list(pairs), pairs, eye, forward)
    print(f"writing all of them: view turned {everything:.1f} degrees")
    if everything < 5:
        print("The view did not follow. These are not the source values.")
        return
    for addr in pairs:
        eye, forward = ch.camera(handle, matrix)
        angle = try_write(handle, write, matrix, [addr], pairs, eye, forward)
        print(f"  {addr - base:#x}: {angle:.1f} degrees" + ("   <-- moves the camera" if angle > 5 else ""))


if __name__ == "__main__":
    main()