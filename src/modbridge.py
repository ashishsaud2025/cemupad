import ctypes
import os
import sys
import time
from ctypes import wintypes
from pathlib import Path

SHM_NAME = "Local\\BotwMousecamSharedMemory"
DLL_NAME = "botw-mousecam-rewrite.dll"
CEMU_EXES = ("cemu.exe", "cemu_release.exe")
ACCESS_DENIED = 5
CAMERA_BASE_RADIUS = 5.5
CAMERA_ZOOM_MIN = -3.0
CAMERA_ZOOM_MAX = 6.5

c = ctypes


class Layout(c.Structure):
    _fields_ = [
        ("dll_base", c.c_uint64),
        ("companion_pid", c.c_uint32),
        ("magnesis", c.c_bool),
        ("scroll_helper", c.c_bool),
        ("sens_x", c.c_float),
        ("sens_y", c.c_float),
        ("independent_sens", c.c_uint32),
        ("dpad_up", c.c_uint16),
        ("dpad_down", c.c_uint16),
        ("dpad_left", c.c_uint16),
        ("dpad_right", c.c_uint16),
        ("rstick_left", c.c_uint16),
        ("rstick_right", c.c_uint16),
        ("mouse_keys", c.c_uint16 * 5),
        ("cemu_hwnd", c.c_uint64),
        ("full_orbit", c.c_uint8),
        ("experimental", c.c_bool),
        ("magnesis_speed", c.c_uint8),
        ("fps_magnesis", c.c_bool),
        ("fps_eye_height", c.c_float),
        ("fps_forward", c.c_float),
        ("fps_side", c.c_float),
        ("magnesis_sens", c.c_float),
        ("magnesis_sens_y", c.c_float),
        ("independent_magnesis_sens", c.c_bool),
        ("pull_sens", c.c_float),
        ("scan_magnesis", c.c_bool),
        ("scan_shortcut", c.c_bool),
        ("scan_menu", c.c_bool),
        ("addr_camera", c.c_uint64),
        ("addr_shortcut", c.c_uint64),
        ("addr_menu", c.c_uint64),
        ("addr_magnesis", c.c_uint64),
        ("cam_pos", c.c_float * 3),
        ("cam_focus", c.c_float * 3),
        ("cam_fov", c.c_float),
        ("pivot", c.c_float * 3),
        ("magnesis_target", c.c_float * 3),
        ("shortcut_menu", c.c_int32),
        ("menu_state", c.c_uint8),
        ("scanning", c.c_bool),
        ("writers", c.c_uint32),
        ("magnesis_patched", c.c_bool),
        ("menu_ready", c.c_bool),
        ("shortcut_ready", c.c_bool),
        ("camera_active", c.c_bool),
        ("log", (c.c_char * 256) * 8),
        ("log_index", c.c_uint32),
        ("shutdown_done", c.c_bool),
        ("req_dump", c.c_bool),
        ("req_reset", c.c_bool),
        ("req_reset_keep_menu", c.c_bool),
        ("req_shutdown", c.c_bool),
        ("req_toggle", c.c_bool),
        ("camera_zoom", c.c_float),
    ]


SETTINGS = {
    "sens_x": ("sensitivity_x", 1.0),
    "sens_y": ("sensitivity_y", 1.0),
    "independent_sens": ("use_independent_sens", False),
    "full_orbit": ("full_orbit_camera", True),
    "magnesis": ("magnesis_enabled", True),
    "magnesis_speed": ("magnesis_speed_mode", 0),
    "magnesis_sens": ("magnesis_sensitivity", 1.0),
    "magnesis_sens_y": ("magnesis_sensitivity_y", 1.0),
    "independent_magnesis_sens": ("use_independent_magne_sens", False),
    "pull_sens": ("magnesis_pull_sensitivity", 1.0),
    "fps_magnesis": ("fps_magnesis", False),
    "fps_eye_height": ("fps_magne_eye_height", 0.5),
    "fps_forward": ("fps_magne_offset_forward", 0.0),
    "fps_side": ("fps_magne_offset_side", 0.0),
    "experimental": ("cemu_experimental", False),
    "camera_zoom": ("camera_zoom", 0.0),
}
DEFAULTS = {name: default for name, default in SETTINGS.values()}


class PROCESSENTRY32W(c.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", c.c_size_t),
        ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", c.c_long),
        ("dwFlags", wintypes.DWORD), ("szExeFile", c.c_wchar * 260),
    ]


class MODULEENTRY32W(c.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD), ("th32ModuleID", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD), ("GlblcntUsage", wintypes.DWORD),
        ("ProccntUsage", wintypes.DWORD), ("modBaseAddr", c.c_void_p),
        ("modBaseSize", wintypes.DWORD), ("hModule", c.c_void_p),
        ("szModule", c.c_wchar * 256), ("szExePath", c.c_wchar * 260),
    ]


if sys.platform == "win32":
    k32 = c.WinDLL("kernel32", use_last_error=True)
    shell32 = c.WinDLL("shell32")
    INVALID = c.c_void_p(-1).value
    P = c.c_void_p
    k32.OpenProcess.restype = P
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.CloseHandle.argtypes = [P]
    k32.VirtualAllocEx.restype = P
    k32.VirtualAllocEx.argtypes = [P, P, c.c_size_t, wintypes.DWORD, wintypes.DWORD]
    k32.VirtualFreeEx.argtypes = [P, P, c.c_size_t, wintypes.DWORD]
    k32.WriteProcessMemory.argtypes = [P, P, P, c.c_size_t, P]
    k32.CreateRemoteThread.restype = P
    k32.CreateRemoteThread.argtypes = [P, P, c.c_size_t, P, P, wintypes.DWORD, P]
    k32.WaitForSingleObject.argtypes = [P, wintypes.DWORD]
    k32.GetExitCodeThread.argtypes = [P, c.POINTER(wintypes.DWORD)]
    k32.GetModuleHandleW.restype = P
    k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    k32.GetProcAddress.restype = P
    k32.GetProcAddress.argtypes = [P, c.c_char_p]
    k32.CreateToolhelp32Snapshot.restype = P
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.Process32FirstW.argtypes = [P, c.POINTER(PROCESSENTRY32W)]
    k32.Process32NextW.argtypes = [P, c.POINTER(PROCESSENTRY32W)]
    k32.Module32FirstW.argtypes = [P, c.POINTER(MODULEENTRY32W)]
    k32.Module32NextW.argtypes = [P, c.POINTER(MODULEENTRY32W)]
    k32.CreateFileMappingW.restype = P
    k32.CreateFileMappingW.argtypes = [P, P, wintypes.DWORD, wintypes.DWORD,
                                       wintypes.DWORD, wintypes.LPCWSTR]
    k32.MapViewOfFile.restype = P
    k32.MapViewOfFile.argtypes = [P, wintypes.DWORD, wintypes.DWORD,
                                  wintypes.DWORD, c.c_size_t]
    k32.UnmapViewOfFile.argtypes = [P]
    shell32.ShellExecuteW.argtypes = [P, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                      wintypes.LPCWSTR, wintypes.LPCWSTR, c.c_int]


def snapshot(flags, pid=0):
    handle = k32.CreateToolhelp32Snapshot(flags, pid)
    return None if handle in (None, INVALID) else handle


def find_process(names):
    wanted = {n.lower() for n in names}
    snap = snapshot(0x2)
    if not snap:
        return 0
    entry = PROCESSENTRY32W()
    entry.dwSize = c.sizeof(entry)
    pid = 0
    more = k32.Process32FirstW(snap, c.byref(entry))
    while more:
        if entry.szExeFile.lower() in wanted:
            pid = entry.th32ProcessID
            break
        more = k32.Process32NextW(snap, c.byref(entry))
    k32.CloseHandle(snap)
    return pid


def module_base(pid, name):
    snap = snapshot(0x8 | 0x10, pid)
    if not snap:
        return 0
    entry = MODULEENTRY32W()
    entry.dwSize = c.sizeof(entry)
    base = 0
    more = k32.Module32FirstW(snap, c.byref(entry))
    while more:
        if entry.szModule.lower() == name.lower():
            base = entry.hModule or 0
            break
        more = k32.Module32NextW(snap, c.byref(entry))
    k32.CloseHandle(snap)
    return base


def remote_call(process, function, argument, wait_ms):
    thread = k32.CreateRemoteThread(process, None, 0, function, argument, 0, None)
    if not thread:
        return None
    k32.WaitForSingleObject(thread, wait_ms)
    code = wintypes.DWORD()
    k32.GetExitCodeThread(thread, c.byref(code))
    k32.CloseHandle(thread)
    return code.value


def kernel32_function(name):
    return k32.GetProcAddress(k32.GetModuleHandleW("kernel32.dll"), name)


def inject(pid, dll):
    access = 0x2 | 0x8 | 0x10 | 0x20 | 0x400
    process = k32.OpenProcess(access, False, pid)
    if not process:
        return False, c.get_last_error()
    data = c.create_unicode_buffer(str(dll))
    size = c.sizeof(data)
    remote = k32.VirtualAllocEx(process, None, size, 0x3000, 0x04)
    if not remote:
        error = c.get_last_error()
        k32.CloseHandle(process)
        return False, error
    ok, error = False, 0
    if k32.WriteProcessMemory(process, remote, c.addressof(data), size, None):
        code = remote_call(process, kernel32_function(b"LoadLibraryW"), remote, 5000)
        ok = bool(code)
    else:
        error = c.get_last_error()
    k32.VirtualFreeEx(process, remote, 0, 0x8000)
    k32.CloseHandle(process)
    return ok, error


def eject(pid):
    process = k32.OpenProcess(0x2 | 0x8 | 0x10 | 0x20 | 0x400, False, pid)
    if not process:
        return False
    free = kernel32_function(b"FreeLibrary")
    gone = False
    for _ in range(2):
        base = module_base(pid, DLL_NAME)
        if not base:
            gone = True
            break
        if not remote_call(process, free, base, 500):
            break
    k32.CloseHandle(process)
    return gone or not module_base(pid, DLL_NAME)


def is_admin():
    try:
        return bool(shell32.IsUserAnAdmin())
    except OSError:
        return False


def restart_as_admin():
    if getattr(sys, "frozen", False):
        target, args = sys.executable, ""
    else:
        target, args = sys.executable, f'"{Path(sys.argv[0]).resolve()}"'
    if shell32.ShellExecuteW(None, "runas", target, args, None, 1) > 32:
        os._exit(0)


def find_dll(root):
    # A frozen build unpacks datas next to the bootloader in sys._MEIPASS,
    # not next to the exe, so search there as well.
    roots = [Path(root)]
    bundled = getattr(sys, "_MEIPASS", None)
    if bundled:
        roots.append(Path(bundled))
    for base in roots:
        for path in (base / "mousecam" / DLL_NAME,
                     base / "third_party" / "botw-mousecam" / "bin" / "Release" / DLL_NAME):
            if path.exists():
                return path
    return None


class Bridge:
    def __init__(self, dll, cemu_name=None):
        self.dll = dll
        self.names = (cemu_name,) if cemu_name else CEMU_EXES
        self.pid = 0
        self.loaded = False
        self.settings = dict(DEFAULTS)
        self.handle = self.view = self.mem = None
        self.read = 0

    def open_memory(self):
        if self.mem is not None:
            return True
        size = c.sizeof(Layout)
        handle = k32.CreateFileMappingW(INVALID, None, 0x04, 0, size, SHM_NAME)
        if not handle:
            return False
        view = k32.MapViewOfFile(handle, 0xF001F, 0, 0, size)
        if not view:
            k32.CloseHandle(handle)
            return False
        self.handle, self.view = handle, view
        self.mem = Layout.from_address(view)
        self.read = 0
        self.push()
        return True

    def close_memory(self):
        if self.mem is None:
            return
        self.mem = None
        k32.UnmapViewOfFile(self.view)
        k32.CloseHandle(self.handle)
        self.handle = self.view = None

    def push(self):
        mem = self.mem
        if mem is None:
            return
        mem.companion_pid = os.getpid()
        mem.scroll_helper = False
        mem.scan_magnesis = mem.scan_shortcut = mem.scan_menu = True
        for field, (name, default) in SETTINGS.items():
            value = self.settings.get(name, default)
            if field == "magnesis_speed":
                value = max(0, min(2, int(value)))
            elif field in ("sens_x", "sens_y"):
                value = max(0.1, min(10.0, float(value)))
            elif field == "pull_sens":
                value = max(1.0, min(10.0, float(value)))
            elif field in ("magnesis_sens", "magnesis_sens_y"):
                value = max(0.01, min(2.0, float(value)))
            elif field == "camera_zoom":
                value = max(CAMERA_ZOOM_MIN, min(CAMERA_ZOOM_MAX, float(value)))
            elif field == "independent_sens":
                value = int(bool(value))
            setattr(mem, field, value)

    def refresh(self):
        pid = find_process(self.names)
        if pid != self.pid:
            self.pid = pid
            self.loaded = False
            self.close_memory()
        if pid and not self.loaded:
            self.loaded = bool(module_base(pid, DLL_NAME))
            if self.loaded:
                self.open_memory()
        return pid

    def inject(self):
        if not self.pid:
            return "Cemu is not running"
        if self.dll is None:
            return "botw-mousecam-rewrite.dll not found"
        if not self.open_memory():
            return "Could not create the shared memory"
        ok, error = inject(self.pid, Path(self.dll).resolve())
        if ok:
            self.loaded = True
            return None
        if error == ACCESS_DENIED:
            return "denied"
        return "Injection failed"

    def eject(self):
        if not self.pid:
            return False
        if self.mem is not None:
            self.mem.shutdown_done = False
            self.mem.req_shutdown = True
            for _ in range(25):
                if self.mem.shutdown_done:
                    break
                time.sleep(0.01)
        ok = eject(self.pid)
        if ok:
            self.loaded = False
            self.close_memory()
        return ok

    def request(self, name):
        if self.mem is not None:
            setattr(self.mem, name, True)

    def state(self):
        mem = self.mem
        ready = mem is not None and mem.dll_base != 0
        return {
            "cemu": bool(self.pid),
            "loaded": self.loaded,
            "ready": ready,
            "camera": ready and mem.addr_camera != 0,
            "menu": ready and mem.addr_menu != 0,
            "shortcut": ready and mem.addr_shortcut != 0,
            "magnesis": ready and mem.addr_magnesis != 0,
            "active": ready and bool(mem.camera_active),
            "scanning": ready and bool(mem.scanning),
        }

    def camera_active(self):
        mem = self.mem
        return mem is not None and mem.dll_base != 0 and bool(mem.camera_active)

    def messages(self):
        mem = self.mem
        if mem is None:
            return []
        write = mem.log_index
        if write < self.read:
            self.read = write
        if write - self.read > 8:
            self.read = write - 8
        lines = []
        while self.read < write:
            raw = bytes(mem.log[self.read % 8])
            lines.append(raw.split(b"\0", 1)[0].decode("utf-8", "replace"))
            self.read += 1
        return lines
