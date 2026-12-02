"""PocketMic V2 - Google Chromecast voice remote Windows client.

See README.md for installation, permissions and known real-device limits.
"""

from pathlib import Path

__all__ = ["__version__"]

__version__ = Path(__file__).with_name("VERSION").read_text(encoding="ascii").strip()
if not __version__:
    raise RuntimeError("PocketMic VERSION file is empty")
