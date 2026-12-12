import sys

import numpy as np

import camscan as cs


def floats(handle, addr, size):
    data = cs.read(handle, addr, size)
    if not data:
        return np.zeros(0, dtype=np.float64)
    return np.frombuffer(data, dtype=">f4", count=len(data) // 4).astype(np.float64)


def camera(handle, addr):
    m = floats(handle, addr, 48)
    if len(m) < 12:
        sys.exit("Could not read that offset. Run camfind.py again.")
    m = m.reshape(3, 4)
    rot, t = m[:, :3], m[:, 3]
    if not np.allclose(rot @ rot.T, np.eye(3), atol=1e-2):
        sys.exit("No view matrix there. Cemu was probably restarted: run camfind.py again.")
    return -rot.T @ t, -rot[2]


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: py camhunt.py 0x3a1cc7c4")
    handle, base, spans = cs.attach()
    matrix = base + int(sys.argv[1], 16)
    cs.countdown(8, "Click Cemu. Stand in the open and do not touch anything until this finishes.")
    eye, forward = camera(handle, matrix)
    print("camera position:", np.round(eye, 2), " facing:", np.round(forward, 3))

    hits = []
    with np.errstate(all="ignore"):
        for start, size in spans:
            for off in range(0, size, cs.CHUNK):
                a = floats(handle, start + off, min(cs.CHUNK, size - off))
                if len(a) < 3:
                    continue
                found = ((np.abs(a[:-2] - eye[0]) < 0.02)
                         & (np.abs(a[1:-1] - eye[1]) < 0.02)
                         & (np.abs(a[2:] - eye[2]) < 0.02))
                hits += [start + off + int(i) * 4 for i in np.nonzero(found)[0]]

    if not np.allclose(camera(handle, matrix)[0], eye, atol=0.02):
        print("WARNING: the camera moved during the scan. Run it again.")
    print(f"{len(hits)} copies of the camera position.")
    pairs = 0
    for hit in hits:
        a = floats(handle, hit - 128, 268)
        for i in range(len(a) - 2):
            v = a[i:i + 3] - eye
            d = np.linalg.norm(v)
            if np.isfinite(d) and 0.5 < d < 60 and v @ forward / d > 0.999:
                print(f"  position at {hit - base:#x}, look-at point {i * 4 - 128:+d} bytes away, "
                      f"distance {d:.2f}")
                pairs += 1
    print(f"{pairs} position + look-at pairs.")
    if not pairs:
        print("Copies:", " ".join(f"{h - base:#x}" for h in hits[:60]))


if __name__ == "__main__":
    main()