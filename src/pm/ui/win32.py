"""只保留界面真正用到的 Win32 调用（DPI、圆角、置顶、工作区）。

托盘交给后端的 bridge_tray_windows，这里不再有 NOTIFYICONDATA 之类的东西。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SPI_GETWORKAREA = 0x0030
HWND_TOPMOST = -1
PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-5)

gdi32.CreateRoundRectRgn.argtypes = (
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
)
gdi32.CreateRoundRectRgn.restype = wt.HANDLE
gdi32.DeleteObject.argtypes = (wt.HANDLE,)
user32.SetWindowRgn.argtypes = (wt.HWND, wt.HANDLE, wt.BOOL)
user32.SetWindowPos.argtypes = (
    wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT,
)
user32.SystemParametersInfoW.argtypes = (
    wt.UINT, wt.UINT, ctypes.c_void_p, wt.UINT,
)


def enable_dpi_awareness() -> None:
    try:
        user32.SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)
    except Exception:  # noqa: BLE001
        try:
            ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
        except Exception:  # noqa: BLE001
            pass


def root_hwnd(tk_window) -> int:
    """Tk 的 winfo_id() 是客户区子窗口，wm_frame() 才是能加 region 的顶层窗口。"""

    try:
        frame = tk_window.wm_frame()
        if frame and str(frame) not in ("0x0", "0"):
            return int(str(frame), 16)
    except Exception:  # noqa: BLE001
        pass
    return int(tk_window.winfo_id())


def round_corners(tk_window, radius: int) -> None:
    hwnd = root_hwnd(tk_window)
    width, height = tk_window.winfo_width(), tk_window.winfo_height()
    if not hwnd or width <= 1 or height <= 1:
        return
    region = gdi32.CreateRoundRectRgn(0, 0, width + 1, height + 1, radius * 2, radius * 2)
    if region:
        user32.SetWindowRgn(hwnd, region, True)


def work_area(tk_window=None) -> tuple[int, int, int, int]:
    rect = wt.RECT()
    if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
        return rect.left, rect.top, rect.right, rect.bottom
    return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def topmost(tk_window, on: bool = True) -> None:
    hwnd = root_hwnd(tk_window)
    if hwnd:
        user32.SetWindowPos(
            hwnd, HWND_TOPMOST if on else 0, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
        )


def foreground(tk_window) -> None:
    hwnd = root_hwnd(tk_window)
    if hwnd:
        user32.SetForegroundWindow(hwnd)


def window_pid(hwnd: int) -> int:
    """Process id that owns one top-level window (0 when unavailable)."""

    try:
        user32.GetWindowThreadProcessId.argtypes = (
            wt.HWND,
            ctypes.POINTER(wt.DWORD),
        )
        user32.GetWindowThreadProcessId.restype = wt.DWORD
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(wt.HWND(int(hwnd)), ctypes.byref(pid))
        return int(pid.value)
    except Exception:
        return 0
