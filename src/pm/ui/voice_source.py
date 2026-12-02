"""语音来源切换：让豆包输入法在「遥控器（VB-CABLE）」和「内置麦克风」之间换麦。

原理：
1. 豆包的麦克风选择存在 ``%APPDATA%\\DoubaoIme\\conf\\config.json`` 的
   ``voice.selectedMicrophoneId``，值是 Windows MMDevice 录音端点 ID
   （``{0.0.1.00000000}.{GUID}``）。
2. 豆包不会在线重读；先结束 ``ImeService.exe``（watchdog 约 1.5s 重拉），
   在它重启前把新端点 ID 写进配置，重启后即按新麦工作。
3. 进程重启后 Frida 钩子需要重新挂载，桥接进程会自己重试。
"""

from __future__ import annotations

import json
import os
import subprocess
import time
import winreg
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

AUTO_DETECT_ID = "ime_auto_detect_microphone_id"
IME_SERVICE_NAME = "ImeService.exe"

_CAPTURE_ROOT = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Capture"
_PROPERTY_FRIENDLY_NAME = "{a45c254e-df1c-4efd-8020-67d146a850e0},2"
_DEVICE_STATE_ACTIVE = 0x00000001


class VoiceSourceError(RuntimeError):
    """切换失败（找不到端点 / 豆包配置被占用 / 超时）。"""


@dataclass(frozen=True)
class CaptureEndpoint:
    endpoint_id: str
    name: str
    active: bool


def _doubao_config_path() -> Path:
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    return base / "DoubaoIme" / "conf" / "config.json"


def doubao_installed() -> bool:
    return _doubao_config_path().is_file()


def list_capture_endpoints() -> list[CaptureEndpoint]:
    endpoints: list[CaptureEndpoint] = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _CAPTURE_ROOT) as root:
            index = 0
            while True:
                try:
                    guid = winreg.EnumKey(root, index)
                except OSError:
                    break
                index += 1
                try:
                    with winreg.OpenKey(root, guid) as device:
                        state, _ = winreg.QueryValueEx(device, "DeviceState")
                except OSError:
                    continue
                name = ""
                try:
                    with winreg.OpenKey(root, guid + r"\Properties") as props:
                        name = str(winreg.QueryValueEx(props, _PROPERTY_FRIENDLY_NAME)[0])
                except OSError:
                    name = ""
                endpoints.append(
                    CaptureEndpoint(
                        endpoint_id=f"{{0.0.1.00000000}}.{guid}",
                        name=name,
                        active=bool(int(state) & _DEVICE_STATE_ACTIVE),
                    )
                )
    except OSError as exc:
        raise VoiceSourceError(f"枚举录音端点失败：{exc}") from exc
    return endpoints


def _microphone_candidates(endpoints: list[CaptureEndpoint]) -> list[CaptureEndpoint]:
    """Active, non-virtual recording endpoints (built-in or external)."""

    return [
        endpoint
        for endpoint in endpoints
        if endpoint.active
        and "cable output" not in endpoint.name.casefold()
        and "立体声混音" not in endpoint.name
    ]


def _pick(endpoints: list[CaptureEndpoint], target: str) -> CaptureEndpoint:
    active = [endpoint for endpoint in endpoints if endpoint.active]
    if target == "remote":
        for endpoint in active:
            if "cable output" in endpoint.name.casefold():
                return endpoint
        raise VoiceSourceError("没有找到 CABLE Output 录音端点（VB-CABLE 未安装？）")

    candidates = _microphone_candidates(endpoints)
    if not candidates:
        raise VoiceSourceError("没有找到可用的麦克风")
    preferred = [
        endpoint
        for endpoint in candidates
        if "麦克风" in endpoint.name or "microphone" in endpoint.name.casefold()
    ]
    builtin = (preferred or candidates)[0]
    if target == "builtin":
        return builtin
    if target == "external":
        rest = [
            endpoint
            for endpoint in candidates
            if endpoint.endpoint_id != builtin.endpoint_id
        ]
        if not rest:
            raise VoiceSourceError("没有检测到额外的外接麦克风")
        return rest[0]
    raise VoiceSourceError(f"未知的语音来源：{target}")


def source_for_endpoint(endpoint_id: str) -> str | None:
    """Map the saved MMDevice id back to the UI label, if recognized."""

    try:
        endpoints = list_capture_endpoints()
    except VoiceSourceError:
        return None
    for target, label in (
        ("remote", "遥控器"),
        ("builtin", "内置麦克风"),
        ("external", "外接麦克风"),
    ):
        try:
            if _pick(endpoints, target).endpoint_id == endpoint_id:
                return label
        except VoiceSourceError:
            continue
    return None


def available_sources() -> list[str]:
    """Labels that can be selected on this machine, in display order."""

    try:
        endpoints = list_capture_endpoints()
    except VoiceSourceError:
        return ["遥控器"]
    result = []
    for target, label in (
        ("remote", "遥控器"),
        ("builtin", "内置麦克风"),
        ("external", "外接麦克风"),
    ):
        try:
            _pick(endpoints, target)
        except VoiceSourceError:
            continue
        result.append(label)
    return result or ["遥控器"]


def _read_document(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8") as handle:
            document = json.load(handle)
    except FileNotFoundError as exc:
        raise VoiceSourceError("没有找到豆包配置文件，先确认豆包输入法已安装") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise VoiceSourceError(f"读取豆包配置失败：{exc}") from exc
    if not isinstance(document, dict):
        raise VoiceSourceError("豆包配置格式无法识别")
    return document


def _write_document(path: Path, document: dict) -> None:
    temporary = path.with_suffix(".pocketmic.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    os.replace(temporary, path)


def current_microphone_id() -> str:
    document = _read_document(_doubao_config_path())
    voice = document.get("voice") or {}
    value = voice.get("selectedMicrophoneId")
    return value if isinstance(value, str) else ""


IME_WATCHDOG_CANDIDATES = (
    Path(r"C:\Program Files\DoubaoIME\bootstrap\ImeWatchdog.exe"),
    Path(r"C:\Program Files (x86)\DoubaoIME\bootstrap\ImeWatchdog.exe"),
)


def _tasklist_has_ime() -> bool:
    result = subprocess.run(
        ["tasklist", "/FI", f"IMAGENAME eq {IME_SERVICE_NAME}"],
        capture_output=True,
        text=True,
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return IME_SERVICE_NAME.casefold() in (result.stdout or "").casefold()


def _stop_ime_service(timeout: float = 2.0) -> bool:
    """结束 ImeService.exe，并等它真的退出（不等 watchdog）。"""

    result = subprocess.run(
        ["taskkill", "/F", "/IM", IME_SERVICE_NAME],
        capture_output=True,
        text=True,
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode != 0:
        return False
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not _tasklist_has_ime():
            return True
        time.sleep(0.05)
    return not _tasklist_has_ime()


def _ime_executable() -> Path | None:
    """按豆包自己记录的 VersionDir 找 ImeService.exe（不猜最新目录）。"""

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


def _start_ime_service(timeout: float = 2.5, *, wait: bool = True) -> bool:
    """自己把 IME 拉起来。

    watchdog 的轮询间隔约 1.5s；直接启动 ImeService 能把这 1.5s 省掉，
    失败再退回启动 watchdog（它会照常把服务拉起来）。
    """

    if _tasklist_has_ime():
        return True
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    executable = _ime_executable()
    if executable is not None:
        try:
            subprocess.Popen([str(executable)], creationflags=flags)
        except OSError:
            executable = None
    if executable is None:
        for candidate in IME_WATCHDOG_CANDIDATES:
            if candidate.is_file():
                try:
                    subprocess.Popen([str(candidate)], creationflags=flags)
                except OSError:
                    continue
                break
    if not wait:
        return True
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _tasklist_has_ime():
            return True
        time.sleep(0.05)
    return _tasklist_has_ime()


def switch_to(target: str) -> CaptureEndpoint:
    """把豆包麦克风切到 remote / builtin / external。"""

    if target not in ("remote", "builtin", "external"):
        raise VoiceSourceError(f"未知的语音来源：{target}")

    started = time.time()
    endpoint = _pick(list_capture_endpoints(), target)
    path = _doubao_config_path()
    document = _read_document(path)

    # 上一轮可能刚把 IME 拉起来（还没完全 ready）。此时不试图 kill，
    # 直接写配置再拉起即可，否则 taskkill 会失败 → 用户看到"切换不了"。
    if _tasklist_has_ime():
        if not _stop_ime_service():
            raise VoiceSourceError("结束 ImeService.exe 失败，麦克风可能未生效")
    killed_at = time.time()

    document.setdefault("voice", {})["selectedMicrophoneId"] = endpoint.endpoint_id
    _write_document(path, document)

    # 配置写进去就算生效（IME 启动时读取）；立刻返回，不等进程起来。
    # 等 IME 重启完再返回会让界面白等 2 秒，而用户其实已经可以继续操作。
    _start_ime_service(wait=False)
    elapsed = time.time() - started
    _log_switch(
        f"voice source switch: target={target} kill={killed_at - started:.2f}s "
        f"total={elapsed:.2f}s"
    )

    try:
        applied = current_microphone_id() == endpoint.endpoint_id
    except VoiceSourceError:
        applied = False
    if not applied:
        raise VoiceSourceError("豆包没有接受新的麦克风设置（可能被自身回写覆盖）")
    return endpoint


def _log_switch(message: str) -> None:
    try:
        import logging

        logging.getLogger("pm").info(message)
    except Exception:  # noqa: BLE001
        pass
