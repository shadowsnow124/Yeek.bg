"""How busy this PC is right now. Uses only Windows and the NVIDIA driver, so any thread may call it."""
import ctypes
import threading
import time
from ctypes import wintypes

GB = 2**30


class _MemoryStatus(ctypes.Structure):
    _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD)] + [
        (n, ctypes.c_ulonglong)
        for n in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile",
                  "ullTotalVirtual", "ullAvailVirtual", "ullAvailExtendedVirtual")
    ]


class _GpuLoad(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _GpuMemory(ctypes.Structure):
    _fields_ = [("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong), ("used", ctypes.c_ulonglong)]


def _ram() -> tuple[int, int] | None:
    """Free and total memory in bytes, or None when Windows doesn't say."""
    status = _MemoryStatus()
    status.dwLength = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    return status.ullAvailPhys, status.ullTotalPhys


def free_ram_gb() -> float:
    ram = _ram()
    return ram[0] / GB if ram else float("inf")


def _cpu_times() -> tuple[int, int]:
    """Idle and total processor time since Windows started, over all cores."""
    idle, kernel, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
    ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))
    idle, kernel, user = ((t.dwHighDateTime << 32) + t.dwLowDateTime for t in (idle, kernel, user))
    return idle, kernel + user  # Windows counts idle time as part of kernel time


class Monitor:
    def __init__(self, gpu_address: str | None = None):
        """gpu_address tells which NVIDIA card the models use, for PCs with more than one."""
        self._lock = threading.Lock()
        self._cpu, self._cpu_when = _cpu_times(), time.monotonic()
        self._address = gpu_address
        self._last = None
        self._when = 0.0
        self._nvml = None  # the NVIDIA driver's library: None before the first use, False when missing
        self._card = ctypes.c_void_p()

    def read(self) -> dict:
        """Loads in percent and memory in GB. "gpu" is None without an NVIDIA card."""
        with self._lock:
            # Two open pages share one reading, or the time between them is too short to measure.
            if self._last is None or time.monotonic() - self._when > 0.5:
                self._last, self._when = self._measure(), time.monotonic()
            return self._last

    def _measure(self) -> dict:
        if time.monotonic() - self._cpu_when > 3:  # too long ago to say how busy it is now
            self._cpu = _cpu_times()
            time.sleep(0.15)
        before, self._cpu, self._cpu_when = self._cpu, _cpu_times(), time.monotonic()
        idle, total = self._cpu[0] - before[0], self._cpu[1] - before[1]
        ram = _ram()
        return {
            "cpu": round(min(100, max(0, 100 * (1 - idle / total)))) if total > 0 else 0,
            "ram": {"used": round((ram[1] - ram[0]) / GB, 1), "total": round(ram[1] / GB, 1)} if ram else None,
            "gpu": self._gpu(),
        }

    def _find_card(self) -> bool:
        card = ctypes.byref(self._card)
        if self._address and not self._nvml.nvmlDeviceGetHandleByPciBusId_v2(self._address.encode(), card):
            return True
        return not self._nvml.nvmlDeviceGetHandleByIndex_v2(0, card)

    def _gpu(self) -> dict | None:
        if self._nvml is None:
            try:
                self._nvml = ctypes.WinDLL("nvml.dll")
                if self._nvml.nvmlInit_v2() or not self._find_card():
                    self._nvml = False
            except (OSError, AttributeError):
                self._nvml = False
        if not self._nvml:
            return None
        load, memory = _GpuLoad(), _GpuMemory()
        # Each call answers 0 when it worked.
        if (self._nvml.nvmlDeviceGetUtilizationRates(self._card, ctypes.byref(load))
                or self._nvml.nvmlDeviceGetMemoryInfo(self._card, ctypes.byref(memory))):
            return None
        return {"load": load.gpu, "used": round(memory.used / GB, 1), "total": round(memory.total / GB, 1)}
