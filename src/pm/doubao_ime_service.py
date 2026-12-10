"""ImeService.exe lifecycle: kill, start, restart.

Doubao reads its microphone selection only when ``ImeService.exe`` starts, so
both the UI's voice-source switch and the bridge's capture recovery must stop
and restart that process.  The control lives here (not in the tkinter shell)
so the bridge can recover a wedged engine without importing UI code.
"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

IME_SERVICE_NAME = "ImeService.exe"

IME_WATCHDOG_CANDIDATES = (
    Path(r"C:\Program Files\DoubaoIME\bootstrap\ImeWatchdog.exe"),
    Path(r"C:\Program Files (x86)\DoubaoIME\bootstrap\ImeWatchdog.exe"),
)

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def ime_running() -> bool:
    result = subprocess.run(
        ["tasklist", "/FI", f"IMAGENAME eq {IME_SERVICE_NAME}"],
        capture_output=True,
        text=True,
        errors="replace",
        creationflags=_CREATE_NO_WINDOW,
    )
    return IME_SERVICE_NAME.casefold() in (result.stdout or "").casefold()


def stop_ime_service(timeout: float = 2.0) -> bool:
    """End ImeService.exe and wait for it to really exit (not for the watchdog)."""

    result = subprocess.run(
        ["taskkill", "/F", "/IM", IME_SERVICE_NAME],
        capture_output=True,
        text=True,
        errors="replace",
        creationflags=_CREATE_NO_WINDOW,
    )
    if result.returncode != 0:
        return False
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not ime_running():
            return True
        time.sleep(0.05)
    return not ime_running()


def _ime_executable() -> Path | None:
    """Find ImeService.exe through Doubao's own VersionDir (never guess)."""

    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\DoubaoIme") as key:
            value, _kind = winreg.QueryValueEx(key, "VersionDir")
    except (OSError, ImportError):
        return None
    if not isinstance(value, str) or not value:
        return None
    candidate = Path(value) / IME_SERVICE_NAME
    return candidate if candidate.is_file() else None


def start_ime_service(timeout: float = 2.5, *, wait: bool = True) -> bool:
    """Start ImeService.exe, falling back to the watchdog.

    The watchdog polls roughly every 1.5 s; starting the executable directly
    saves that delay when Doubao's registry entry is readable.
    """

    if ime_running():
        return True
    executable = _ime_executable()
    if executable is not None:
        try:
            subprocess.Popen([str(executable)], creationflags=_CREATE_NO_WINDOW)
        except OSError:
            executable = None
    if executable is None:
        for candidate in IME_WATCHDOG_CANDIDATES:
            if candidate.is_file():
                try:
                    subprocess.Popen([str(candidate)], creationflags=_CREATE_NO_WINDOW)
                except OSError:
                    continue
                break
    if not wait:
        return True
    deadline = time.time() + timeout
    while time.time() < deadline:
        if ime_running():
            return True
        time.sleep(0.05)
    return ime_running()


def restart_ime_service(timeout: float = 2.5) -> bool:
    """Stop and start ImeService.exe without touching Doubao's settings."""

    if ime_running() and not stop_ime_service():
        return False
    return start_ime_service(timeout=timeout)
