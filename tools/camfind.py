import sys
import time

import numpy as np
import vgamepad as vg

import camscan as cs

YAW_MIN = 0.05
PITCH_MIN = 0.05
SETTLE = 1.5
HOLD = 2.0
SAMPLE = 0.1
STILL_TOL = 5e-3
MAX_MISSES = 3
SHOW = 20

MOVES = [
    ("yaw", 1.0, 0.0, 0.7),
    ("yaw", -1.0, 0.0, 1.4),
    ("yaw", 1.0, 0.0, 0.7),
    ("pitch", 0.0, 1.0, 0.6),
    ("pitch", 0.0, -1.0, 1.2),
    ("pitch", 0.0, 1.0, 0.6),
]

SWEEP = [
    (0.0, 0.0, 1.0), (0.0, 1.0, 0.6), (0.0, 0.0, 1.0), (0.0, -1.0, 1.2),
    (0.0, 0.0, 1.0), (1.0, 0.0, 1.0), (0.0, 0.0, 1.0), (-1.0, 0.0, 1.0),
    (0.0, 0.0, 1.0), (0.0, 1.0, 0.6), (0.0, 0.0, 1.0),
]


def stick(pad, x, y):
    pad.right_joystick_float(x, y)
    pad.update()


def hold(pad, x, y, seconds):
    stick(pad, x, y)
    time.sleep(seconds)
    stick(pad, 0.0, 0.0)


def check(handle, chunks, addrs, prev, need):
    cur, ok = cs.gather(handle, chunks, addrs)
    with np.errstate(all="ignore"):
        unit = np.abs((cur * cur).sum(axis=1) - 1) < 1e-3
        diff = np.abs(cur - prev)
    if need == "still":
        hit = diff.max(axis=1) < STILL_TOL
    elif need == "yaw":
        hit = np.maximum(diff[:, 0], diff[:, 2]) > YAW_MIN
    else:
        hit = diff[:, 1] > PITCH_MIN
    return ok & unit & hit, cur


def sweep(handle, chunks, addrs, pad):
    rows = []
    for x, y, seconds in SWEEP:
        stick(pad, x, y)
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            cur, ok = cs.gather(handle, chunks, addrs)
            rows.append(np.where(ok[:, None], cur, np.nan))
            time.sleep(SAMPLE)
    stick(pad, 0.0, 0.0)
    return np.stack(rows)


def report(series, addrs, group_base):
    results = []
    for i, addr in enumerate(addrs):
        v = series[:, i, :]
        if np.isnan(v).any():
            continue
        pitch_range = float(np.ptp(v[:, 1]))
        xz = v[:, [0, 2]]
        path = float(np.linalg.norm(np.diff(xz, axis=0), axis=1).sum())
        results.append((pitch_range, path, int(addr) - group_base, v[0], v[:, 1].min(), v[:, 1].max()))
    results.sort(key=lambda r: -r[0])
    print("\nResults, best first. The camera should have a large pitch range AND a large turn path.")
    print(f"  {'offset':>12} {'pitch range':>12} {'turn path':>10}   y min..max")
    for pitch_range, path, off, _, lo, hi in results:
        print(f"  {off:#12x} {pitch_range:12.3f} {path:10.3f}   {lo:+.2f}..{hi:+.2f}")


def main():
    handle, group_base, spans = cs.attach(int(sys.argv[1]) if len(sys.argv) > 1 else 0)
    pad = vg.VX360Gamepad()
    try:
        cs.countdown(10, "\nClick the Cemu window now. Link must stand still with no menu open, camera level.")
        print("Scanning (this can take a minute, do not touch anything)...")
        chunks, addrs = cs.first_pass(handle, spans)
        prev, _ = cs.gather(handle, chunks, addrs)
        print(f"{len(addrs)} candidate direction vectors.")

        misses = np.zeros(len(addrs), dtype=np.int16)
        for round_no in range(2):
            for kind, x, y, seconds in MOVES:
                if not len(addrs):
                    break
                hold(pad, x, y, seconds)
                time.sleep(SETTLE)
                moved, after = check(handle, chunks, addrs, prev, kind)
                time.sleep(HOLD)
                still, prev = check(handle, chunks, addrs, after, "still")
                misses += (~moved).astype(np.int16) + (~still).astype(np.int16)
                failed_move, failed_still = int((~moved).sum()), int((~still).sum())
                keep = misses <= MAX_MISSES
                addrs, prev, misses = addrs[keep], prev[keep], misses[keep]
                print(f"round {round_no + 1} {kind} {x:+.0f},{y:+.0f}: {len(addrs)} left "
                      f"(did not move: {failed_move}, did not hold still: {failed_still})")

        if not len(addrs):
            print("\nNothing left. The camera is probably not stored as a plain direction vector.")
            return
        order = np.argsort(misses, kind="stable")[:SHOW]
        for i in order:
            print(f"  offset {int(addrs[i]) - group_base:#x}: {int(misses[i])} missed checks")
        addrs = np.sort(addrs[order])
        print(f"\n{len(addrs)} left. Recording a sweep...")
        series = sweep(handle, chunks, addrs, pad)
        report(series, addrs, group_base)
        for addr in addrs[:10]:
            cs.dump(handle, addr, group_base)
    finally:
        stick(pad, 0.0, 0.0)


if __name__ == "__main__":
    main()