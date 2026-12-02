# PyInstaller spec for PocketMic（谷歌 Chromecast 遥控器 → Windows 语音输入）
#
# 布局：src/（launcher.py + pm 包）→ dist/PocketMic/{PocketMic.exe, 程序文件\}
# 不含 Qt：界面是 tkinter（pm/ui）。
#
# 构建：
#   python -m PyInstaller build\PocketMic.spec --noconfirm

import sys
from pathlib import Path

from PyInstaller.utils.win32 import versioninfo

ROOT = Path(SPECPATH).resolve().parent
SRC_ROOT = ROOT / "src"
APP_ICON_DIR = SRC_ROOT / "pm" / "assets" / "icons"
APP_ICON = APP_ICON_DIR / "pocketmic-dark.ico"
VERSION_FILE = SRC_ROOT / "pm" / "VERSION"
FRIDA_ASSET_DIR = SRC_ROOT / "pm" / "frida_assets"
DEVICE_PROFILES_DIR = ROOT / "device-profiles"

sys.path.insert(0, str(SRC_ROOT))
from pm import frida_hid_tap_runtime, product_identity  # noqa: E402

APP_VERSION = VERSION_FILE.read_text(encoding="ascii").strip()
FRIDA_GADGET_ARCHIVE = FRIDA_ASSET_DIR / frida_hid_tap_runtime.GADGET_ARCHIVE_NAME

if not VERSION_FILE.is_file():
    raise SystemExit(f"version file missing: {VERSION_FILE}")
if not FRIDA_GADGET_ARCHIVE.is_file():
    raise SystemExit(
        "Frida Gadget archive missing; copy frida-gadget-*.dll.xz into src/pm/frida_assets"
    )
if (
    frida_hid_tap_runtime.sha256_file(FRIDA_GADGET_ARCHIVE)
    != frida_hid_tap_runtime.GADGET_ARCHIVE_SHA256
):
    raise SystemExit("Frida Gadget archive SHA-256 mismatch")


def _version_resource(metadata):
    return versioninfo.VSVersionInfo(
        ffi=versioninfo.FixedFileInfo(
            filevers=metadata["fixed_file_version"],
            prodvers=metadata["fixed_file_version"],
            mask=0x3F,
            flags=0x2 if metadata["prerelease"] else 0x0,
            OS=0x40004,
            fileType=0x1,
            subtype=0x0,
            date=(0, 0),
        ),
        kids=[
            versioninfo.StringFileInfo(
                [
                    versioninfo.StringTable(
                        "080404B0",
                        [
                            versioninfo.StringStruct("FileDescription", metadata["file_description"]),
                            versioninfo.StringStruct("FileVersion", metadata["file_version"]),
                            versioninfo.StringStruct("InternalName", metadata["internal_name"]),
                            versioninfo.StringStruct("OriginalFilename", metadata["original_filename"]),
                            versioninfo.StringStruct("ProductName", metadata["product_name"]),
                            versioninfo.StringStruct("ProductVersion", metadata["product_version"]),
                        ],
                    )
                ]
            ),
            versioninfo.VarFileInfo([versioninfo.VarStruct("Translation", [2052, 1200])]),
        ],
    )


MAIN_VERSION_INFO = _version_resource(
    product_identity.windows_main_version_metadata(APP_VERSION)
)

datas = [
    (str(VERSION_FILE), "pm"),
    (str(FRIDA_GADGET_ARCHIVE), "pm/frida_assets"),
]
if APP_ICON_DIR.is_dir():
    datas.append((str(APP_ICON_DIR), "app_icons"))
if DEVICE_PROFILES_DIR.is_dir():
    # 只带当前设备的 profile；旧 RC003 档案不再随包发布。
    for profile_path in sorted(DEVICE_PROFILES_DIR.glob("*.json")):
        if "rc003" in profile_path.name.casefold():
            continue
        datas.append((str(profile_path), "device-profiles"))

hiddenimports = [
    "frida",
    "pefile",
    "uiautomation",
    "comtypes",
    "comtypes.client",
    "sounddevice",
    "numpy",
    "winrt.windows.devices.bluetooth",
    "winrt.windows.devices.bluetooth.genericattributeprofile",
    "winrt.windows.devices.enumeration",
    "winrt.windows.storage.streams",
    "winrt.windows.foundation",
    "winrt.windows.foundation.collections",
    "tkinter",
    "tkinter.ttk",
    "tkinter.font",
    "pm.ui.app",
    "pm.ui.window",
    "pm.ui.state",
    "pm.ui.theme",
    "pm.ui.widgets",
    "pm.ui.win32",
    "pm.ui.voice_source",
]

EXCLUDES = [
    "PySide6",
    "PyQt5",
    "PyQt6",
    "shiboken6",
    "matplotlib",
    "scipy",
    "pandas",
    "pytest",
]

a = Analysis(
    [str(SRC_ROOT / "launcher.py")],
    pathex=[str(SRC_ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=None,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=None)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PocketMic",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(APP_ICON),
    version=MAIN_VERSION_INFO,
    uac_admin=True,
    contents_directory="程序文件",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name="PocketMic",
)
