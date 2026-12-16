"""PocketMic 外壳：托盘常驻 + 主窗口（单击托盘即打开主窗口，没有小面板）。"""

from __future__ import annotations

import threading
import tkinter as tk
from typing import Callable, Optional

from .. import (
    bridge_launcher,
    config,
    resources,
    single_instance,
)
from . import theme, win32
from .state import Snapshot, read_snapshot

TRAY_TOOLTIP = "PocketMic 遥控器"
TICK_MS = 1000
_LAUNCH_OK = frozenset(
    {
        bridge_launcher.LaunchOutcome.STARTED,
        bridge_launcher.LaunchOutcome.ALREADY_RUNNING,
    }
)
_LAUNCH_FAILURE_TEXT = {
    bridge_launcher.LaunchOutcome.QUICK_EXIT: "遥控器服务启动后立即退出",
    bridge_launcher.LaunchOutcome.LAUNCH_FAILED: "遥控器服务启动失败",
    bridge_launcher.LaunchOutcome.STATUS_UNKNOWN: "遥控器服务状态未知",
}


def launch_error_text(result) -> str:
    if result is None:
        return ""
    if getattr(result, "outcome", None) in _LAUNCH_OK:
        return ""
    error = getattr(result, "error", None)
    if error:
        return str(error)
    return _LAUNCH_FAILURE_TEXT.get(getattr(result, "outcome", None), "遥控器服务启动异常")


class Shell:
    def __init__(
        self,
        *,
        start_bridge: bool = True,
        show_window: bool = True,
        on_quit: Optional[Callable[[], None]] = None,
    ) -> None:
        win32.enable_dpi_awareness()
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("PocketMic")
        self.on_quit = on_quit
        self.config_root = config.config_root()
        self.snapshot: Snapshot = read_snapshot(self.config_root)
        self._launch_error = ""
        self._message = ""
        self._message_until = 0.0
        self._quitting = False
        self._voice_source = self._initial_voice_source()
        self._endpoints: list = []
        self._endpoints_loaded = False
        self._endpoints_loading = False
        self._tray = None
        self._panel = None
        self._panel_anchor = (0, 0)
        self._pending_open = threading.Event()
        self._pending_panel = threading.Event()
        self._pending_quit = threading.Event()
        self._service_restarting = False
        self._low_battery_warned = False

        self.window = None
        try:
            icon = self._app_icon_path() or self._tray_icon_path()
            if icon:
                self.root.iconbitmap(default=icon)
        except Exception:  # noqa: BLE001 - 图标失败不影响启动
            pass
        self._start_tray()
        self.root.protocol("WM_DELETE_WINDOW", self.hide_window)
        self.root.report_callback_exception = self._report_tk_exception
        self.root.after(0, self._tick)
        if start_bridge:
            self._start_service()
        if show_window:
            self.root.after(0, self.show_window)

    # -- 托盘 -----------------------------------------------------------
    @staticmethod
    def _taskbar_uses_light_theme() -> bool:
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            ) as key:
                value, _kind = winreg.QueryValueEx(key, "SystemUsesLightTheme")
            return bool(int(value))
        except Exception:  # noqa: BLE001
            return False

    def _app_icon_path(self) -> Optional[str]:
        """彩色应用图标（窗口/任务栏）；托盘仍用单色羽毛。"""

        for candidate in resources._app_icon_directory_candidates():
            icon = candidate / "pocketmic.ico"
            if icon.is_file():
                return str(icon)
        return None

    def _tray_icon_path(self) -> Optional[str]:
        """托盘与窗口/任务栏使用同一应用图标（当前为深墨底白羽）。"""

        for candidate in resources._app_icon_directory_candidates():
            for name in ("pocketmic.ico", "pocketmic-ink.ico",
                         "pocketmic-white.ico", "pocketmic-dark.ico"):
                icon = candidate / name
                if icon.is_file():
                    return str(icon)
        return None

    def _start_tray(self) -> None:
        """托盘用后端已有的 BridgeTray（独立线程 + 原生菜单，1.0.110 上长期用过）。

        回调发生在托盘线程里，必须只置事件，由主线程的 tick 去动 Tk。
        """

        from .. import bridge_tray_windows

        self._tray = bridge_tray_windows.BridgeTray(
            on_open_settings=self._pending_open.set,
            on_primary_click=self._queue_panel,
            on_exit_requested=self._pending_quit.set,
            status_handler=lambda message: self._log_tray_event(f"tray: {message}"),
            tooltip=TRAY_TOOLTIP,
            show_icon=True,
            icon_path=self._tray_icon_path(),
        )
        started = self._tray.start()
        if started:
            self._log_tray_event(
                f"tray icon ready (hwnd={self._tray._hwnd}, icon={self._tray_icon_path()})"
            )
        else:
            self._launch_error = "托盘图标创建失败，已直接打开主窗口"
            self._log_tray_event(f"tray start failed: {self._tray.startup_error}")
            self.root.after(0, self.show_window)

    def _log_tray_event(self, name: str) -> None:
        try:
            import logging

            logging.getLogger("pm").info("tray event: %s", name)
        except Exception:  # noqa: BLE001
            pass

    def _report_tk_exception(self, exc_type, value, tb) -> None:
        try:
            import logging
            import traceback

            logging.getLogger("pm").error(
                "Tk callback failed: %s: %s\n%s",
                getattr(exc_type, "__name__", str(exc_type)),
                value,
                "".join(traceback.format_tb(tb)),
            )
        except Exception:  # noqa: BLE001
            pass

    def _ensure_main_window(self):
        if self.window is None:
            from .window import MainWindow

            self.window = MainWindow(self)
            try:
                icon = self._app_icon_path() or self._tray_icon_path()
                if icon:
                    self.window.iconbitmap(icon)
            except Exception:  # noqa: BLE001
                pass
        return self.window

    def show_window(self) -> None:
        try:
            window = self._ensure_main_window()
            window.show()
            self._log_tray_event(f"show_window -> visible={window.winfo_viewable()}")
        except Exception as exc:  # noqa: BLE001
            self._log_tray_event(f"show_window failed: {type(exc).__name__}: {exc}")

    def hide_window(self) -> None:
        if self.window is not None:
            self.window.hide()

    # -- 托盘小窗 -------------------------------------------------------
    def _queue_panel(self, x: int = 0, y: int = 0) -> None:
        self._panel_anchor = (int(x), int(y))
        if self._panel is not None:
            self._panel.suppress_watch(1.2)
        self._pending_panel.set()

    def show_tray_panel(self) -> None:
        self._log_tray_event("panel show requested")
        try:
            bridge_launcher.reconnect_in_process_bridge_now()
        except Exception:  # noqa: BLE001 - opening the panel must never fail
            pass
        if self._panel is None:
            from .tray_panel import TrayPanel

            self._panel = TrayPanel(self)
        self._panel.show_near_tray(self._panel_anchor)
        self._log_tray_event("panel shown")

    def hide_tray_panel(self) -> None:
        if self._panel is not None:
            self._panel.hide()

    def toggle_tray_panel(self) -> None:
        if self._panel is not None and self._panel.is_visible():
            self.hide_tray_panel()
        else:
            self.show_tray_panel()

    # -- 服务 -----------------------------------------------------------
    def _start_service(self) -> None:
        result = bridge_launcher.start_in_process_bridge(
            launch_voice_program_on_start=True
        )
        if isinstance(result, bridge_launcher.PendingBridgeLaunch):
            self._poll_launch(result)
        else:
            self._launch_error = launch_error_text(result)

    def _poll_launch(self, pending) -> None:
        def step() -> None:
            result = bridge_launcher.poll_bridge_launch(pending)
            if result is None:
                self.root.after(150, step)
                return
            self._launch_error = launch_error_text(result)
            self.refresh_now()

        self.root.after(150, step)

    def reconnect_now(self) -> None:
        bridge_launcher.reconnect_in_process_bridge_now()

    def restart_service(self) -> None:
        """重启进程内桥接服务：停掉再拉起，让 BLE 与豆包注入重新握手。

        托盘小面板右上角的 ↻ 走这里。停服务最多等 3 秒，不能卡住 Tk
        主循环，所以“停 + 起”整个放在后台线程，完成后回主线程刷新。
        """

        if self._service_restarting:
            return
        self._service_restarting = True
        self._log_tray_event("service restart requested")
        self.set_message("正在重启服务…", 15.0)
        self.refresh_now()

        def work():
            try:
                bridge_launcher.stop_in_process_bridge(
                    timeout=3.0, reason="ui_service_restart"
                )
            except Exception as exc:  # noqa: BLE001 - 停不下来也要尝试重新拉起
                self._log_tray_event(
                    f"service restart: stop failed: {type(exc).__name__}"
                )
            return bridge_launcher.start_in_process_bridge(
                launch_voice_program_on_start=True
            )

        def done(result) -> None:
            self._service_restarting = False
            if isinstance(result, bridge_launcher.PendingBridgeLaunch):
                self._poll_launch(result)
            else:
                self._launch_error = launch_error_text(result)
            self.set_message("服务已重启，正在重新连接…", 5.0)
            self.refresh_now()

        self._run_async(work, done, "重启服务")

    # -- 状态 -----------------------------------------------------------
    def _notify_switch_ready(self) -> None:
        """切换后等"豆包注入"回到就绪，再提示可以说话（否则用户只能猜）。"""

        name = getattr(self, "_switch_pending", "")
        if not name:
            return
        import time as _time

        if _time.time() - getattr(self, "_switch_pending_at", 0) > 15:
            self._switch_pending = ""
            return
        inject = next((l for l in self.snapshot.lamps if l.key == "doubao"), None)
        if inject is not None and inject.level == "ok":
            self._switch_pending = ""
            self.set_message(f"已切换到{name}，可以说话了", 6.0)

    def _tick(self) -> None:
        if self._quitting:
            return
        if self._pending_quit.is_set():
            self._pending_quit.clear()
            self.quit()
            return
        if self._pending_open.is_set():
            self._pending_open.clear()
            self.show_window()
        if self._pending_panel.is_set():
            self._pending_panel.clear()
            self.toggle_tray_panel()
        self._consume_show_request()
        self._refresh()
        try:
            self.root.after(TICK_MS, self._tick)
        except tk.TclError:
            pass

    def refresh_now(self) -> None:
        self._endpoints_loaded = False
        self._refresh()

    def _refresh(self) -> None:
        self.ensure_endpoints()
        try:
            self.snapshot = read_snapshot(self.config_root)
        except Exception as exc:  # noqa: BLE001 - 状态读失败不能把外壳带崩
            self.set_message(f"读取状态失败：{type(exc).__name__}", 5.0)
            return
        self._notify_switch_ready()
        self._refresh_tray_presence()
        if self.window is not None:
            self.window.render(self.snapshot, self.message_text())
        if self._panel is not None and self._panel.is_visible():
            self._panel.render(self.snapshot, self.message_text())

    def _refresh_tray_presence(self) -> None:
        """托盘悬停提示与低电量提醒；复用现有快照，不新增定时器或线程。"""

        snapshot = self.snapshot
        tray = self._tray
        if tray is not None:
            parts = ["PocketMic 遥控器", snapshot.summary]
            if snapshot.battery is not None:
                parts.append(f"电量 {snapshot.battery}%")
            try:
                tray.set_tooltip(" · ".join(parts))
            except Exception:  # noqa: BLE001
                pass
        battery = snapshot.battery
        if battery is not None and battery <= 20:
            if not self._low_battery_warned:
                self._low_battery_warned = True
                if tray is not None:
                    try:
                        tray.notify(
                            "PocketMic 电量低",
                            f"遥控器剩余电量 {battery}%，请及时充电。",
                        )
                    except Exception:  # noqa: BLE001
                        pass
        elif battery is None or battery > 25:
            self._low_battery_warned = False

    def _consume_show_request(self) -> None:
        """另一个实例（用户再次双击 exe）写了"显示窗口"请求 → 弹出主窗口。"""

        try:
            path = self.config_root / "pocketmic-show.request"
            if path.is_file():
                path.unlink()
                self.show_window()
        except OSError:
            pass

    def read_settings(self):
        return config.load_window_settings(self.config_root)

    def _save(self, **changes):
        """写回当前设备的配置。

        合并视图（load_window_settings）已把设备记录投影到顶层；把改动写进顶层字段后，
        `save_config_and_load` 会再把它落到 `remote_settings.records[<当前设备>]`。
        直接改 records 反而会被顶层（空值）覆盖 —— 这里必须用合并视图。
        """

        settings = config.load_window_settings(self.config_root)[0]
        document = dict(settings)
        document.update(changes)
        return config.save_config_and_load(config.config_path(self.config_root), document)

    def current_endpoint_display(self) -> str:
        from .. import audio_output, settings_ui

        settings = config.load_window_settings(self.config_root)[0]
        name = str(settings.get("output_endpoint_name") or "")
        host_api = str(settings.get("output_endpoint_host_api") or "")
        if not name:
            return ""
        return settings_ui._endpoint_display(
            audio_output.AudioEndpoint(name=name, host_api=host_api)
        )

    def set_endpoint(self, display: str) -> None:
        from .. import settings_ui, windows_diagnostics

        if not display:
            return
        try:
            parsed = settings_ui._parse_endpoint_display(display)
            if isinstance(parsed, tuple):
                name, host_api = parsed
            else:  # 兼容返回 AudioEndpoint 的版本
                name, host_api = parsed.name, parsed.host_api
        except Exception as exc:  # noqa: BLE001
            self.set_message(f"端点解析失败：{exc}", 6.0)
            return

        def work():
            windows_diagnostics.preflight_output_endpoint_isolated(name, host_api)
            self._save(
                output_endpoint_name=name,
                output_endpoint_host_api=host_api,
            )
            return display

        def done(result) -> None:
            if isinstance(result, Exception):
                self.set_message(f"端点不可用：{result}", 8.0)
            else:
                bridge_launcher.reload_in_process_bridge_settings()
                self.set_message("输出端点已保存", 4.0)
            self.refresh_now()

        self._run_async(work, done, "保存输出端点")

    def recording_limit_options(self) -> list[str]:
        from .. import chromecast_voice

        return [f"{seconds} 秒" for seconds in chromecast_voice.LIMITS]

    def current_recording_limit(self) -> str:
        settings = config.load_window_settings(self.config_root)[0]
        seconds = settings.get("remote_recording_limit_seconds", 120)
        return f"{int(seconds)} 秒"

    def set_recording_limit(self, text: str) -> None:
        try:
            seconds = int(str(text).split()[0])
        except (ValueError, IndexError):
            return

        def work():
            self._save(remote_recording_limit_seconds=seconds)
            return seconds

        def done(result) -> None:
            if isinstance(result, Exception):
                self.set_message(f"保存失败：{result}", 8.0)
            else:
                bridge_launcher.reload_in_process_bridge_settings()
                self.set_message("录音时限已保存", 4.0)
            self.refresh_now()

        self._run_async(work, done, "保存录音时限")

    # -- 端点枚举 -------------------------------------------------------
    @property
    def endpoints(self):
        return self._endpoints

    def ensure_endpoints(self) -> None:
        if self._endpoints_loaded or self._endpoints_loading:
            return
        from .. import audio_output

        self._endpoints_loading = True

        def work():
            return audio_output.enumerate_output_endpoints()

        def done(result) -> None:
            self._endpoints_loading = False
            if isinstance(result, Exception):
                self.set_message(f"枚举音频端点失败：{result}", 6.0)
            else:
                self._endpoints = list(result)
                self._endpoints_loaded = True

        self._run_async(work, done, "枚举音频端点")

    # -- 语音来源 -------------------------------------------------------
    def _initial_voice_source(self) -> str:
        try:
            from .. import voice_source

            current = voice_source.current_microphone_id()
            detected = voice_source.source_for_endpoint(current)
            if detected:
                return detected
        except Exception:  # noqa: BLE001
            pass
        return "遥控器"

    def available_voice_sources(self) -> list[str]:
        try:
            from .. import voice_source

            return voice_source.available_sources()
        except Exception:  # noqa: BLE001
            return ["遥控器"]

    @property
    def voice_source(self) -> str:
        return self._voice_source

    def switch_voice_source(self, name: str) -> None:
        previous = self._voice_source
        # 先乐观更新界面：胶囊立刻切过去并给出"切换中"提示，
        # 不要等后台线程跑完才变（否则看起来像卡住）。
        self._voice_source = name
        import time as _time

        # 豆包要重启 + Frida 重挂，这段窗口期注入灯必然短暂失败；
        # 显示灰色"重挂中"而不是闪一下红灯。
        self._doubao_grace_until = _time.time() + 8.0
        try:
            bridge_launcher.gate_in_process_voice_switch(2.0)
        except Exception:  # noqa: BLE001
            pass
        self.set_message(f"正在切换到{name}…（约 1 秒，切换完再按）", 12.0)
        self._notify_switch_ready()
        if self.window is not None:
            self.window.render(self.snapshot, self.message_text())
        if self._panel is not None:
            self._panel.render(self.snapshot, self.message_text())
        from .. import voice_source

        source = {
            "遥控器": "remote",
            "内置麦克风": "builtin",
            "外接麦克风": "external",
        }.get(name, "remote")

        def work():
            return voice_source.switch_to(source)

        def done(result) -> None:
            import time as _time

            if isinstance(result, Exception):
                self._voice_source = previous
                self.set_message(f"切换语音来源失败：{result}", 10.0)
            else:
                # 不重启服务（那要 3-8 秒且会让遥控器掉线）；只让桥接清掉残留的
                # 语音会话状态，这样切换后的第一次按键就是干净的一次新录音。
                try:
                    bridge_launcher.reset_in_process_voice_session()
                except Exception:  # noqa: BLE001
                    pass
                self._switch_pending = name
                self._switch_pending_at = _time.time()
                self.set_message(f"已切换到{name}，等待豆包重挂…", 15.0)
                self._switch_pending = name
                self._switch_pending_at = _time.time()
                self.set_message(f"已切换到{name}，等待豆包重挂…", 15.0)
            self.refresh_now()

        self._run_async(work, done, "切换语音来源")

    # -- 测试语音 -------------------------------------------------------
    def test_voice(self) -> None:
        from .. import windows_diagnostics

        settings = config.load_window_settings(self.config_root)[0]
        name = str(settings.get("output_endpoint_name") or "")
        host_api = str(settings.get("output_endpoint_host_api") or "")

        def work():
            return windows_diagnostics.check_vb_cable_loopback_isolated(name, host_api)

        def done(result) -> None:
            if isinstance(result, Exception):
                self.set_message(f"测试失败：{result}", 10.0)
            else:
                ok = str(getattr(result.status, "value", result.status)) == "pass"
                self.set_message(
                    "语音通道正常" if ok else f"语音通道：{result.detail}", 10.0
                )
            self.refresh_now()

        self._run_async(work, done, "测试语音")

    # -- 后台任务 -------------------------------------------------------
    def _run_async(
        self, work: Callable[[], object], done: Callable[[object], None], label: str = ""
    ) -> None:

        def runner() -> None:
            try:
                result = work()
            except Exception as exc:  # noqa: BLE001 - 状态行显示，不静默
                result = exc

            def finish() -> None:
                        done(result)

            try:
                self.root.after(0, finish)
            except tk.TclError:
                pass

        threading.Thread(target=runner, daemon=True, name=f"pocketmic-{label or 'task'}").start()

    def set_message(self, text: str, seconds: float = 4.0) -> None:
        import time

        self._message = text
        self._message_until = time.time() + seconds

    def message_text(self) -> str:
        import time

        if self._launch_error:
            return self._launch_error
        if self._message and time.time() <= self._message_until:
            return self._message
        self._message = ""
        return ""

    def open_logs(self) -> None:
        """打开日志目录并选中 app.log —— 出问题第一件事就是看它。"""

        import subprocess
        from .. import config

        log_dir = config.config_root() / "logs"
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        target = log_dir / "app.log"
        try:
            if target.is_file():
                subprocess.Popen(["explorer", f"/select,{target}"])
            else:
                subprocess.Popen(["explorer", str(log_dir)])
            self.set_message("已打开日志目录", 4.0)
        except Exception as exc:  # noqa: BLE001
            self.set_message(f"打开日志失败：{exc}", 8.0)

    # -- 退出 -----------------------------------------------------------
    def quit(self) -> None:
        """退出：先停服务，再销毁窗口，最后强杀本进程。

        后端 bridge worker 是**非 daemon 线程**，它要是卡在一次 BLE 收尾上，
        仅靠 root.destroy() 进程会一直留在后台 —— 用户看到的就是"点了退出没反应"。
        所以收尾必须有界，并且最后用 os._exit 兜底。
        """

        if self._quitting:
            return
        self._quitting = True
        self._log_tray_event("quit requested")
        if self._tray is not None:
            try:
                self._tray.stop()
            except Exception:  # noqa: BLE001
                pass
        try:
            bridge_launcher.stop_in_process_bridge(timeout=3.0, reason="application_exit")
        except Exception as exc:  # noqa: BLE001
            self._log_tray_event(f"quit: bridge stop failed: {type(exc).__name__}")
        try:
            self.root.destroy()
        except Exception:  # noqa: BLE001
            pass
        if self.on_quit is not None:
            try:
                self.on_quit()
            except Exception:  # noqa: BLE001
                pass
        self._log_tray_event("quit: hard exit")
        import os

        os._exit(0)


def _install_crash_log() -> None:
    """把未捕获异常写进 %LOCALAPPDATA%\\RemoteMic\\RC003\\logs\\pocketmic-crash.log。"""

    import faulthandler
    import sys
    import traceback

    try:
        log_dir = config.config_root() / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        stream = open(log_dir / "pocketmic-crash.log", "a", encoding="utf-8", buffering=1)
    except Exception:  # noqa: BLE001
        return

    try:
        faulthandler.enable(file=stream)
    except Exception:  # noqa: BLE001
        pass

    previous = sys.excepthook

    def hook(exc_type, exc, tb):  # noqa: ANN001
        try:
            traceback.print_exception(exc_type, exc, tb, file=stream)
            stream.flush()
        finally:
            previous(exc_type, exc, tb)

    sys.excepthook = hook


def run(*, start_bridge: bool = True, show_window: bool = True) -> int:
    _install_crash_log()
    try:
        Shell(start_bridge=start_bridge, show_window=show_window).root.mainloop()
    except BaseException:
        import traceback

        try:
            log_dir = config.config_root() / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            with open(log_dir / "pocketmic-crash.log", "a", encoding="utf-8") as stream:
                traceback.print_exc(file=stream)
        except Exception:  # noqa: BLE001
            pass
        raise
    return 0
