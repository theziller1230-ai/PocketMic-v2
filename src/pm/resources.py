"""Locate bundled device profiles and tray/app icons.

Frozen one-dir builds expose bundled data under ``sys._MEIPASS`` (the contents
directory ``程序文件``); source checkouts fall back to the repository root.
"""

from __future__ import annotations

import sys
import importlib.machinery
from pathlib import Path
from typing import Iterator, Optional

_DEVICE_PROFILES_DIRECTORY = "device-profiles"
_APP_ICON_DIRECTORY = "app_icons"
_APP_ICON_FILENAMES = {
    "off": "remote-mic-unavailable.svg",
    "waiting": "remote-mic-unavailable.svg",
    "connected": "remote-mic-connected.svg",
}


def _source_resource_root() -> Path:
    """源码运行时的资源根（device-profiles / Resources 所在目录）。

    原仓库是 apps/windows/rc003/src/pm/ 五层深；PocketMic 打平成 src/pm/。
    这里不再数层数，直接向上找带 device-profiles（或 build/PocketMic.spec）的目录。
    """

    module_path = Path(__file__).resolve()
    if any(str(module_path).endswith(s) for s in importlib.machinery.EXTENSION_SUFFIXES):
        return module_path.parents[2]
    for parent in module_path.parents:
        if (parent / "device-profiles").is_dir():
            return parent
        if (parent / "build" / "PocketMic.spec").is_file():
            return parent
    return module_path.parents[min(2, len(module_path.parents) - 1)]








def _device_profile_directory_candidates() -> Iterator[Path]:
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        yield Path(frozen_root) / _DEVICE_PROFILES_DIRECTORY
        return
    # Source checkout: apps/windows/rc003/src/pm/resources.py -> repo root.
    yield _source_resource_root() / _DEVICE_PROFILES_DIRECTORY


def find_device_profiles_directory() -> Optional[Path]:
    """Returns only a real shared-catalog directory; never a CWD fallback."""

    for candidate in _device_profile_directory_candidates():
        if candidate.is_dir():
            return candidate
    return None


def _app_icon_directory_candidates() -> Iterator[Path]:
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        yield Path(frozen_root) / _APP_ICON_DIRECTORY
        return
    yield Path(__file__).resolve().parent / "assets" / "icons"


def find_app_icon(state: str = "waiting") -> Optional[Path]:
    filename = _APP_ICON_FILENAMES.get(str(state), _APP_ICON_FILENAMES["waiting"])
    for directory in _app_icon_directory_candidates():
        candidate = directory / filename
        if candidate.is_file():
            return candidate
    return None
