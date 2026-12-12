import ctypes
import sys
import time
from ctypes import wintypes

import numpy as np

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
MEM_COMMIT = 0x1000
PAGE_GUARD, PAGE_NOACCESS = 0x100, 0x01
READABLE = 0xCE
CHUNK = 1 << 25
UNIT_TOL = 1e-4
MOVE_MIN = 0.01


class MBI(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p),
                ("AllocationProtect", wintypes.DWORD), ("PartitionId", wintypes.WORD),
                ("RegionSize", ctypes.c_size_t), ("State", wintypes.DWORD),
                ("Protect", wintypes.DWORD), ("Type", wintypes.DWORD)]


class PE32(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]


kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PE32)]
kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PE32)]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.VirtualQueryEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p,
                                    ctypes.POINTER(MBI), ctypes.c_size_t]
kernel32.VirtualQueryEx.restype = ctypes.c_size_t
kernel32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                       ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]


def find_pid(name="cemu.exe"):
    snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)
    entry = PE32()
    entry.dwSize = ctypes.sizeof(PE32)
    pid = None
    ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
    while ok:
        if entry.szExeFile.lower() == name:
            pid = entry.th32ProcessID
            break
        ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    kernel32.CloseHandle(snap)
    return pid


def regions(handle):
    addr, mbi = 0, MBI()
    while kernel32.VirtualQueryEx(handle, ctypes.c_void_p(addr),
                                  ctypes.byref(mbi), ctypes.sizeof(mbi)):
        base, size = mbi.BaseAddress or 0, mbi.RegionSize
        if (mbi.State == MEM_COMMIT and mbi.Protect & READABLE
                and not mbi.Protect & (PAGE_GUARD | PAGE_NOACCESS)):
            yield base, size, mbi.AllocationBase or 0
        addr = base + size
        if addr >= 0x7FFFFFFFFFFF:
            break


def read(handle, addr, size):
    buf = ctypes.create_string_buffer(size)
    got = ctypes.c_size_t()
    kernel32.ReadProcessMemory(handle, ctypes.c_void_p(addr), buf, size, ctypes.byref(got))
    return buf.raw[:got.value] if got.value else None


def unit_triples(data):
    n = len(data) // 4
    arr = np.frombuffer(data, dtype=">f4", count=n).astype(np.float32)
    a, b, c = arr[:-2], arr[1:-1], arr[2:]
    with np.errstate(all="ignore"):
        length = a * a + b * b + c * c
        biggest = np.maximum(np.maximum(np.abs(a), np.abs(b)), np.abs(c))
        mask = (np.abs(length - 1) < UNIT_TOL) & (biggest < 0.999)
    return np.nonzero(mask)[0]


def first_pass(handle, spans):
    chunks, found = [], []
    for base, size in spans:
        for off in range(0, size, CHUNK):
            start, length = base + off, min(CHUNK, size - off)
            data = read(handle, start, length)
            if not data:
                continue
            chunks.append((start, len(data)))
            idx = unit_triples(data)
            if len(idx):
                found.append(np.uint64(start) + idx.astype(np.uint64) * np.uint64(4))
    addrs = np.concatenate(found) if found else np.zeros(0, dtype=np.uint64)
    return chunks, np.sort(addrs)


def gather(handle, chunks, addrs):
    starts = np.array([c[0] for c in chunks], dtype=np.uint64)
    which = np.searchsorted(starts, addrs, side="right") - 1
    out = np.zeros((len(addrs), 3), dtype=np.float32)
    ok = np.zeros(len(addrs), dtype=bool)
    for ci in np.unique(which):
        sel = np.nonzero(which == ci)[0]
        start, size = chunks[ci]
        data = read(handle, start, size)
        if not data:
            continue
        arr = np.frombuffer(data, dtype=">f4", count=len(data) // 4)
        off = ((addrs[sel] - np.uint64(start)) // np.uint64(4)).astype(np.int64)
        good = off + 2 < len(arr)
        sel, off = sel[good], off[good]
        out[sel] = np.stack([arr[off], arr[off + 1], arr[off + 2]], axis=1)
        ok[sel] = True
    return out, ok


def narrow(handle, chunks, addrs, prev, moved):
    cur, ok = gather(handle, chunks, addrs)
    with np.errstate(all="ignore"):
        unit = np.abs((cur * cur).sum(axis=1) - 1) < 1e-3
        change = np.abs(cur - prev).max(axis=1)
    keep = ok & unit & ((change > MOVE_MIN) if moved else (change < 1e-6))
    return addrs[keep], cur[keep]


def countdown(seconds, message):
    print(message)
    for left in range(seconds, 0, -1):
        print(f"  reading in {left}...", end="\r")
        time.sleep(1)
    print(" " * 30, end="\r")


def dump(handle, addr, group_base):
    data = read(handle, int(addr) - 64, 140)
    if not data:
        print("  (could not read around that address)")
        return
    values = np.frombuffer(data, dtype=">f4", count=len(data) // 4)
    print(f"  {int(addr):#x}  offset in block {int(addr) - group_base:#010x}")
    for row in range(0, len(values), 4):
        start = int(addr) - 64 + row * 4 - group_base
        line = "  ".join(f"{v: .5f}" for v in values[row:row + 4])
        print(f"    {start:#010x}: {line}")


def track(handle, chunks, addrs, group_base, seconds=20):
    shown = addrs[:8]
    print("  ".join(f"[{i}]={int(a) - group_base:#x}" for i, a in enumerate(shown)))
    for _ in range(seconds * 2):
        cur, ok = gather(handle, chunks, shown)
        print("  ".join(f"[{i}] {v[0]:+.2f} {v[1]:+.2f} {v[2]:+.2f}" if o else f"[{i}] ----"
                        for i, (v, o) in enumerate(zip(cur, ok))))
        time.sleep(0.5)


def attach(pick=0):
    pid = find_pid()
    if pid is None:
        sys.exit("cemu.exe is not running.")
    handle = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    if not handle:
        sys.exit("Could not open Cemu. Try running this as administrator.")

    groups = {}
    for base, size, alloc in regions(handle):
        groups.setdefault(alloc, []).append((base, size))
    ranked = sorted(groups.items(), key=lambda g: -sum(s for _, s in g[1]))[:3]
    if not ranked:
        sys.exit("No readable memory found.")
    print("Largest memory blocks in Cemu:")
    for i, (alloc, spans) in enumerate(ranked):
        print(f"  [{i}] allocation {alloc:#x}, {sum(s for _, s in spans) >> 20} MB readable")
    group_base, spans = ranked[pick]
    return handle, group_base, spans


def main():
    handle, group_base, spans = attach(int(sys.argv[1]) if len(sys.argv) > 1 else 0)

    countdown(8, "\nGo to the game, stand still, do not touch the camera.")
    print("Scanning (this can take a minute)...")
    chunks, addrs = first_pass(handle, spans)
    prev, _ = gather(handle, chunks, addrs)
    print(f"{len(addrs)} candidate direction vectors.")

    while True:
        cmd = input("\n[m] camera moved  [s] held still  [u] looking straight up/down  [t] track live  [d] dump  [q] quit: ").strip().lower()
        if cmd == "q":
            break
        if cmd == "u":
            countdown(8, "Go to the game, look as far straight up (or down) as it allows, then hold still.")
            cur, ok = gather(handle, chunks, addrs)
            with np.errstate(all="ignore"):
                unit = np.abs((cur * cur).sum(axis=1) - 1) < 1e-3
                steep = np.abs(cur).max(axis=1) > 0.9
            keep = ok & unit & steep
            addrs, prev = addrs[keep], cur[keep]
            print(f"{len(addrs)} candidates left.")
        elif cmd in ("m", "s"):
            if cmd == "m":
                countdown(8, "Go to the game, turn the camera to a new direction, then stop.")
            else:
                countdown(5, "Hold completely still, do not touch the mouse or move Link.")
            addrs, prev = narrow(handle, chunks, addrs, prev, cmd == "m")
            print(f"{len(addrs)} candidates left.")
        elif cmd == "t":
            countdown(5, "Go to the game. When the lines start, look slowly all the way up, then all the way down, then turn in a full circle.")
            track(handle, chunks, addrs, group_base)
        elif cmd == "d":
            for addr in addrs[:20]:
                dump(handle, addr, group_base)
            if len(addrs) > 20:
                print(f"... and {len(addrs) - 20} more")
    kernel32.CloseHandle(handle)


if __name__ == "__main__":
    main()
