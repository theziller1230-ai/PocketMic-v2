"""把后端状态文件翻译成界面要的四盏灯 / 徽章 / 设备与电量。

规则：
- 设备没连 = 四灯全灰待命（不是故障）；红灯只留给"设备连着但服务真失败"。
- 电量来自状态文件的 battery_level（后端 GATT 读取）；读不到就显示"电量未知"。
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

from .. import bridge_runtime_status, config, remote_selection

OK = "ok"
IDLE = "idle"
FAIL = "fail"

VOICE_OK_STATES = frozenset(
    {"active", "mic_confirmed", "receiving_audio", "finishing", "success"}
)
VOICE_AUDIO_FAILURES = frozenset(
    {"output_open_failed", "audio_empty", "audio_write_failed"}
)
VOICE_HOST_FAILURES = frozenset(
    {"host_start_failed", "host_unconfirmed", "host_stop_failed"}
)

STALE_AFTER_SECONDS = 20.0

LAMP_LABELS = (
    ("bluetooth", "蓝牙"),
    ("voice", "语音链路"),
    ("keys", "按键服务"),
    ("doubao", "豆包注入"),
)


@dataclass(frozen=True)
class Lamp:
    key: str
    label: str
    level: str
    text: str


@dataclass(frozen=True)
class Snapshot:
    service_running: bool
    status_known: bool
    stale: bool
    lamps: tuple[Lamp, ...]
    fault_count: int
    summary: str
    summary_level: str
    device_name: str
    battery: Optional[int]
    voice_active: bool
    profile: str
    detail: str = ""

    @property
    def battery_text(self) -> str:
        if self.battery is not None:
            return f"{self.battery}%"
        return "电量未知" if self.device_name else ""


def _lamp(key: str, label: str, level: str, text: str) -> Lamp:
    return Lamp(key=key, label=label, level=level, text=text)


def _all_idle(reason: str) -> tuple[Lamp, ...]:
    return tuple(_lamp(key, label, IDLE, reason) for key, label in LAMP_LABELS)


def _disconnected_idle() -> tuple[Lamp, ...]:
    texts = {"bluetooth": "未连接", "voice": "待命", "keys": "未连接", "doubao": "待命"}
    return tuple(_lamp(key, label, IDLE, texts[key]) for key, label in LAMP_LABELS)


def classify(
    *,
    service_running: bool,
    status: Optional[bridge_runtime_status.BridgeRuntimeStatus],
    profile: str,
    now: Optional[float] = None,
) -> tuple[tuple[Lamp, ...], bool]:
    if not service_running:
        return _all_idle("未启动"), False
    if status is None:
        return _all_idle("状态未知"), False

    current = time.time() if now is None else now
    stale = (current - status.updated_at) > STALE_AFTER_SECONDS

    connected = status.state is bridge_runtime_status.BridgeConnectionState.CONNECTED
    if not connected:
        return _disconnected_idle(), stale

    keys_ok = bridge_runtime_status.button_receiver_usable(
        profile,
        raw_input_state=status.raw_input_state,
        hid_tap_state=status.hid_tap_state,
        voice_key_physicalizer_state=status.voice_key_physicalizer_state,
    )
    voice_state = status.voice_runtime_state
    if voice_state in VOICE_OK_STATES:
        voice_lamp = _lamp("voice", "语音链路", OK, "已就绪")
    elif voice_state in VOICE_AUDIO_FAILURES:
        voice_lamp = _lamp("voice", "语音链路", FAIL, "故障")
    else:
        voice_lamp = _lamp("voice", "语音链路", IDLE, "待测试")

    if voice_state in VOICE_HOST_FAILURES:
        doubao_lamp = _lamp("doubao", "豆包注入", FAIL, "故障")
    elif voice_state in VOICE_OK_STATES:
        doubao_lamp = _lamp("doubao", "豆包注入", OK, "已就绪")
    else:
        doubao_lamp = _lamp("doubao", "豆包注入", IDLE, "待命")

    lamps = (
        _lamp("bluetooth", "蓝牙", OK, "已连接"),
        voice_lamp,
        _lamp("keys", "按键服务", OK if keys_ok else FAIL,
              "运行中" if keys_ok else "故障"),
        doubao_lamp,
    )
    return lamps, stale


def read_snapshot(
    config_root=None,
    *,
    service_running: Optional[bool] = None,
    now: Optional[float] = None,
) -> Snapshot:
    root = config_root if config_root is not None else config.config_root()
    if service_running is None:
        from .. import single_instance

        service_running = single_instance.bridge_instance_running()

    status = bridge_runtime_status.read_status(root) if service_running else None
    settings, _bindings, _issues = config.load_window_settings(root)
    profile = remote_selection.active_profile(settings) or remote_selection.CHROMECAST_PROFILE

    lamps, stale = classify(
        service_running=service_running, status=status, profile=profile, now=now
    )
    fault_count = sum(1 for lamp in lamps if lamp.level == FAIL)
    if not service_running:
        summary, summary_level = "未启动", IDLE
    elif status is None:
        summary, summary_level = "状态未知", IDLE
    elif fault_count:
        summary, summary_level = f"{fault_count} 项故障", FAIL
    elif status is not None and status.state is not bridge_runtime_status.BridgeConnectionState.CONNECTED:
        summary, summary_level = "未连接", IDLE
    elif any(lamp.level == IDLE for lamp in lamps):
        summary, summary_level = "部分未就绪", IDLE
    elif stale:
        summary, summary_level = "状态更新滞后", IDLE
    else:
        summary, summary_level = "全部正常", OK

    device_name = ""
    key = remote_selection.active_key(settings)
    if key:
        device_name = remote_selection.label(key, profile=profile)

    battery = None
    voice_active = False
    detail = ""
    if status is not None:
        battery = status.battery_level
        voice_active = status.voice_active
        detail = (
            f"连接 {status.state.value} · 按键 {status.raw_input_state}/{status.hid_tap_state}"
            f" · 注入 {status.voice_key_physicalizer_state}"
            f" · 语音 {status.voice_runtime_state}"
        )

    return Snapshot(
        service_running=service_running,
        status_known=status is not None,
        stale=stale,
        lamps=lamps,
        fault_count=fault_count,
        summary=summary,
        summary_level=summary_level,
        device_name=device_name,
        battery=battery,
        voice_active=voice_active,
        profile=profile,
        detail=detail,
    )
