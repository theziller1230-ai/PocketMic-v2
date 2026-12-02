"""Pure layout data for the Google Chromecast remote.

Button ids, display strings, hotspot coordinates and the report-code tables
shared with the receiver. No Tk/Qt import, so this module stays importable
from a plain ``--dry-run`` smoke check without any GUI toolkit installed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple


@dataclass(frozen=True)
class ButtonHotspot:
    """One clickable region on a remote image, as a fraction (0..1) of its
    own width/height so the same values apply at any display size.
    """

    button_id: str
    x: float
    y: float
    width: float
    height: float
    is_voice: bool = False


CHROMECAST_HOTSPOTS = (
    ButtonHotspot("up", .50, .060, .22, .045),
    ButtonHotspot("left", .20, .152, .17, .065),
    ButtonHotspot("ok", .50, .152, .28, .095),
    ButtonHotspot("right", .81, .152, .17, .065),
    ButtonHotspot("down", .50, .250, .22, .045),
    ButtonHotspot("back", .26, .355, .28, .090),
    ButtonHotspot("mic", .73, .355, .28, .090, is_voice=True),
    ButtonHotspot("home", .26, .483, .28, .090),
    ButtonHotspot("volume_mute", .73, .483, .28, .090),
    ButtonHotspot("youtube", .26, .612, .28, .090),
    ButtonHotspot("netflix", .73, .612, .28, .090),
    ButtonHotspot("power", .26, .733, .16, .052),
    ButtonHotspot("input_source", .73, .733, .16, .052),
    # Side rocker: the front photo shows only its right edge.
    ButtonHotspot("volume_up", .98, .208, .04, .035),
    ButtonHotspot("volume_down", .98, .252, .04, .035),
)

CHROMECAST_DISPLAY_NAMES: Dict[str, str] = {
    "power": "电源键",
    "up": "上键",
    "left": "左键",
    "ok": "确定键",
    "right": "右键",
    "down": "下键",
    "back": "返回键",
    "volume_up": "音量 + 键",
    "home": "主页键",
    "volume_down": "音量 − 键",
    "mic": "语音 / Assistant",
    "volume_mute": "静音键",
    "youtube": "YouTube",
    "netflix": "Netflix",
    "input_source": "输入源",
}

# Eight-byte GATT button reports.
CHROMECAST_REPORT_CODES = {
    "power": 0x01, "up": 0x03, "down": 0x04, "left": 0x05, "right": 0x06,
    "ok": 0x07, "volume_mute": 0x08, "home": 0x0A, "back": 0x0B,
    "volume_up": 0x0C, "volume_down": 0x0D, "youtube": 0x0E,
    "netflix": 0x0F, "input_source": 0x11,
}

# Consumer Control usages seen in the two-byte GATT reports. Semantic button
# names stay shared with the eight-byte mapping above.
CHROMECAST_CONSUMER_USAGES = {
    "power": 0x019E, "input_source": 0x0189,
    "up": 0x0042, "down": 0x0043, "left": 0x0044, "right": 0x0045,
    "ok": 0x0041, "back": 0x0224, "home": 0x0223,
    "volume_up": 0x00E9, "volume_down": 0x00EA, "volume_mute": 0x00E2,
    "youtube": 0x0077, "netflix": 0x0078,
}


def button_order() -> Tuple[str, ...]:
    return tuple(item.button_id for item in CHROMECAST_HOTSPOTS)


def display_names() -> Dict[str, str]:
    return dict(CHROMECAST_DISPLAY_NAMES)


def default_actions() -> dict:
    from . import key_mapping
    defaults = key_mapping.default_button_actions()
    return {
        button: defaults.get(button, key_mapping.ButtonAction(key_mapping.ActionKind.DISABLED))
        for button in button_order()
    }


def hotspot_for(button_id: str) -> Optional[ButtonHotspot]:
    return next((item for item in CHROMECAST_HOTSPOTS if item.button_id == button_id), None)
