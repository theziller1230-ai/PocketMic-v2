"""主窗口：Apple 极简平面版（720×560），只改界面，不改业务逻辑。"""

from __future__ import annotations

import json
import tkinter as tk
from typing import TYPE_CHECKING, Optional

from .. import config, key_mapping, remote_layout, settings_ui
from . import theme, win32
from .state import Snapshot
from .widgets import (
    Card, FeatherMark, GlyphButton, IconLink, LampDot, Link, RoundButton,
    Toggle, ValueLine, badge_colors, draw_round_rect, hline, label, lamp_color,
)

if TYPE_CHECKING:  # pragma: no cover
    from .app import Shell

NAV_PAGES = (("status", "状态"), ("keys", "按键映射"))


class NavItem(tk.Frame):
    """左侧导航：图标 + 文字；选中时白底细边，无阴影。"""

    def __init__(self, master, text: str, icon: str, command) -> None:
        super().__init__(master, bg=theme.BG)
        self._canvas = tk.Canvas(self, bg=theme.BG, highlightthickness=0, bd=0,
                                 height=34)
        self._canvas.pack(fill="x")
        self._text = text
        self._icon = icon
        self._active = False
        self._hover = False
        self._canvas.configure(cursor="hand2")
        self._canvas.bind("<Button-1>", lambda _e: command())
        self._canvas.bind("<Enter>", lambda _e: self._set_hover(True))
        self._canvas.bind("<Leave>", lambda _e: self._set_hover(False))
        self._canvas.bind("<Configure>", lambda _e: self._redraw())

    def set_active(self, active: bool) -> None:
        if active != self._active:
            self._active = active
            self._redraw()

    def _set_hover(self, hover: bool) -> None:
        if hover != self._hover:
            self._hover = hover
            self._redraw()

    def _draw_icon(self, x: float, y: float, size: float, color: str) -> None:
        width = 1.2
        if self._icon == "status":
            for cx, cy in ((4, 4), (12, 4), (4, 12), (12, 12)):
                self._canvas.create_oval(
                    x + cx - 1.6, y + cy - 1.6,
                    x + cx + 1.6, y + cy + 1.6,
                    fill=color, outline="",
                )
        elif self._icon == "keys":
            self._canvas.create_rectangle(
                x + 4.5, y + 2.5, x + 11.5, y + 13.5,
                outline=color, width=width,
            )
            self._canvas.create_oval(
                x + 7.0, y + 5.0, x + 9.0, y + 7.0,
                fill=color, outline="",
            )
            self._canvas.create_line(
                x + 8, y + 9, x + 8, y + 11.5,
                fill=color, width=width, capstyle="round",
            )

    def _redraw(self) -> None:
        canvas = self._canvas
        width = max(2, canvas.winfo_width())
        height = max(2, canvas.winfo_height())
        canvas.delete("all")
        if self._active:
            draw_round_rect(canvas, 0.5, 0.5, width - 0.5, height - 0.5, 8,
                            fill=theme.CARD, outline=theme.BORDER)
        elif self._hover:
            draw_round_rect(canvas, 0.5, 0.5, width - 0.5, height - 0.5, 8,
                            fill=theme.DIVIDER, outline=theme.DIVIDER)
        icon_size = 16.0
        icon_color = theme.ACCENT if self._active else theme.MUTED
        self._draw_icon(8.0, (height - icon_size) / 2, icon_size, icon_color)
        canvas.create_text(
            30, height / 2, text=self._text, anchor="w",
            font=theme.FONT_SMALL_BOLD if self._active else theme.FONT_SMALL,
            fill=theme.TEXT if self._active else theme.MUTED,
        )


class MainWindow(tk.Toplevel):
    def __init__(self, shell: "Shell") -> None:
        super().__init__(shell.root)
        self.shell = shell
        self.withdraw()
        self.title("PocketMic 遥控器")
        self.overrideredirect(True)
        self.configure(bg=theme.BORDER)
        self.geometry(f"{theme.MAIN_WIDTH}x{theme.MAIN_HEIGHT}")
        self.minsize(theme.MAIN_WIDTH, theme.MAIN_HEIGHT)
        saved_page = self._read_ui_state().get("main_page")
        self.page = saved_page if saved_page in ("status", "keys") else "status"
        self._region_job = None
        self._build()
        self.protocol("WM_DELETE_WINDOW", self.hide)
        self.bind("<Escape>", lambda _e: self.hide())
        self.bind("<Configure>", lambda _e: self._schedule_region())

    def _start_drag(self, event) -> None:
        self._drag_origin = (event.x_root - self.winfo_rootx(),
                             event.y_root - self.winfo_rooty())

    def _drag(self, event) -> None:
        if not hasattr(self, "_drag_origin"):
            return
        offset_x, offset_y = self._drag_origin
        self.geometry(f"+{event.x_root - offset_x}+{event.y_root - offset_y}")

    def _schedule_region(self) -> None:
        if self._region_job is not None:
            try:
                self.after_cancel(self._region_job)
            except tk.TclError:
                pass
        self._region_job = self.after(30, self._apply_region)

    def _apply_region(self) -> None:
        self._region_job = None
        win32.round_corners(self, theme.MAIN_RADIUS)

    # -- 轻量偏好：位置 / 页面 / 开机自启 ---------------------------------
    def _read_ui_state(self) -> dict:
        try:
            data = json.loads(config.config_root().joinpath("ui_state.json")
                              .read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:  # noqa: BLE001
            return {}

    def _write_ui_state(self, **updates) -> None:
        try:
            state = self._read_ui_state()
            state.update(updates)
            path = config.config_root() / "ui_state.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
            tmp.replace(path)
        except Exception:  # noqa: BLE001
            pass

    def _place_window(self) -> None:
        state = self._read_ui_state()
        left, top, right, bottom = win32.work_area(self)
        x, y = state.get("main_x"), state.get("main_y")
        if not isinstance(x, int) or not isinstance(y, int):
            x = left + max(0, (right - left - theme.MAIN_WIDTH) // 2)
            y = top + max(0, (bottom - top - theme.MAIN_HEIGHT) // 2)
        x = max(left, min(x, max(left, right - theme.MAIN_WIDTH)))
        y = max(top, min(y, max(top, bottom - theme.MAIN_HEIGHT)))
        self.geometry(f"{theme.MAIN_WIDTH}x{theme.MAIN_HEIGHT}+{x}+{y}")

    @staticmethod
    def _read_autostart() -> bool:
        try:
            from .. import startup_windows
            return startup_windows.read_startup_state().enabled
        except Exception:  # noqa: BLE001
            return False

    def _sync_autostart(self) -> None:
        if hasattr(self, "autostart_toggle"):
            self.autostart_toggle.set_value(self._read_autostart())

    def _toggle_autostart(self, enabled: bool) -> None:
        try:
            from .. import startup_windows
            state = startup_windows.set_startup_enabled(bool(enabled))
        except Exception as exc:  # noqa: BLE001
            self.shell.set_message(f"开机自启设置失败：{exc}", 6.0)
            self.autostart_toggle.set_value(self._read_autostart())
            self.render(self.shell.snapshot, self.shell.message_text())
            return
        if state.error:
            self.shell.set_message(f"开机自启设置失败：{state.error}", 6.0)
        else:
            self.shell.set_message("已开启开机自启" if state.enabled else "已关闭开机自启", 4.0)
        self.autostart_toggle.set_value(state.enabled)
        self.render(self.shell.snapshot, self.shell.message_text())

    def _copy_diagnostics(self) -> None:
        import time as _time
        from .. import __version__

        snapshot = self.shell.snapshot
        lines = [
            f"PocketMic {__version__} 诊断信息",
            f"时间：{_time.strftime('%Y-%m-%d %H:%M:%S')}",
            f"总状态：{snapshot.summary} ({snapshot.summary_level})",
        ]
        for lamp in snapshot.lamps:
            lines.append(f"{lamp.label}：{lamp.text} ({lamp.level})")
        lines.append(f"设备：{snapshot.device_name or '未选择'}")
        lines.append(f"电量：{snapshot.battery}%" if snapshot.battery is not None else "电量：未知")
        lines.append(f"语音来源：{self.shell.voice_source}")
        endpoint = self.shell.current_endpoint_display()
        lines.append(f"输出端点：{endpoint or '未设置'}")
        lines.append(f"录音时限：{self.shell.current_recording_limit()}")
        if snapshot.detail:
            lines.append(f"原始状态：{snapshot.detail}")
        message = self.shell.message_text()
        if message:
            lines.append(f"提示：{message}")
        try:
            self.clipboard_clear()
            self.clipboard_append("\n".join(lines))
            self.update_idletasks()
            self.shell.set_message("诊断信息已复制", 4.0)
        except Exception as exc:  # noqa: BLE001
            self.shell.set_message(f"复制失败：{exc}", 6.0)
        self.render(self.shell.snapshot, self.shell.message_text())

    # -- 布局 -----------------------------------------------------------
    def _build(self) -> None:
        shell = tk.Frame(self, bg=theme.BORDER)
        shell.pack(fill="both", expand=True)
        inner = tk.Frame(shell, bg=theme.BG)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        titlebar = tk.Frame(inner, bg=theme.BG, height=40)
        titlebar.pack(side="top", fill="x")
        titlebar.pack_propagate(False)
        brand = tk.Frame(titlebar, bg=theme.BG)
        brand.pack(side="left", padx=(14, 0))
        FeatherMark(brand, size=20, bg=theme.BG).pack(side="left")
        brand_text = label(brand, "PocketMic", font=theme.FONT_BRAND, bg=theme.BG)
        brand_text.pack(side="left", padx=(7, 0))
        controls = tk.Frame(titlebar, bg=theme.BG)
        controls.pack(side="right", padx=(0, 6))
        GlyphButton(controls, "close", command=self.hide,
                    bg=theme.BG, size=28).pack(side="right")
        GlyphButton(controls, "min", command=self.hide,
                    bg=theme.BG, size=28).pack(side="right", padx=(0, 2))
        for widget in (titlebar, brand, brand_text):
            widget.bind("<Button-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._drag)

        body = tk.Frame(inner, bg=theme.BG)
        body.pack(side="top", fill="both", expand=True)

        rail = tk.Frame(body, bg=theme.BG, width=theme.RAIL_WIDTH)
        rail.pack(side="left", fill="y")
        rail.pack_propagate(False)

        rail_status = tk.Frame(rail, bg=theme.BG)
        rail_status.pack(side="bottom", fill="x", padx=10, pady=(0, 14))
        hline(rail_status, bg=theme.BORDER).pack(fill="x", pady=(0, 9))
        bt_line = tk.Frame(rail_status, bg=theme.BG)
        bt_line.pack(fill="x")
        self.rail_dot = LampDot(bt_line, outer_bg=theme.BG, size=7)
        self.rail_dot.pack(side="left", padx=(0, 5))
        self.rail_state = label(bt_line, "蓝牙未连接", font=theme.FONT_SMALL,
                                fg=theme.TEXT)
        self.rail_state.pack(side="left")
        voice_line = tk.Frame(rail_status, bg=theme.BG)
        voice_line.pack(fill="x", pady=(6, 0))
        self.rail_voice_dot = LampDot(voice_line, outer_bg=theme.BG, size=7)
        self.rail_voice_dot.pack(side="left", padx=(0, 5))
        self.rail_voice = label(voice_line, "语音未启动", font=theme.FONT_SMALL,
                                fg=theme.MUTED)
        self.rail_voice.pack(side="left")

        rail_body = tk.Frame(rail, bg=theme.BG)
        rail_body.pack(side="top", fill="both", expand=True, padx=10, pady=(4, 0))
        self.nav: dict[str, NavItem] = {}
        for key, text, icon in (("status", "状态", "status"),
                                ("keys", "按键映射", "keys")):
            item = NavItem(rail_body, text, icon, lambda k=key: self.show_page(k))
            item.pack(fill="x", pady=2)
            self.nav[key] = item

        self.content = tk.Frame(body, bg=theme.BG)
        self.content.pack(side="left", fill="both", expand=True, padx=(0, 24))

        self.status_page = self._build_status_page()
        self.keys_page = self._build_keys_page()
        self.show_page(self.page)

    def _build_status_page(self) -> tk.Frame:
        page = tk.Frame(self.content, bg=theme.BG)

        page_foot = tk.Frame(page, bg=theme.BG)
        page_foot.pack(side="bottom", fill="x", pady=(0, 16))
        self.autostart_toggle = Toggle(
            page_foot, text="开机自启", value=self._read_autostart(),
            command=self._toggle_autostart, bg=theme.BG,
        )
        self.autostart_toggle.pack(side="left")
        Link(page_foot, "退出程序", command=self.shell.quit, bg=theme.BG).pack(
            side="right"
        )
        Link(page_foot, "查看日志", command=self.shell.open_logs, bg=theme.BG).pack(
            side="right", padx=(0, 18)
        )
        Link(page_foot, "复制诊断", command=self._copy_diagnostics,
             bg=theme.BG).pack(side="right", padx=(0, 18))

        body = tk.Frame(page, bg=theme.BG)
        body.pack(side="top", fill="x")

        # ---- 顶部：标题、副标题、状态徽章
        header = tk.Frame(body, bg=theme.BG)
        header.pack(fill="x", pady=(2, 12))
        left = tk.Frame(header, bg=theme.BG)
        left.pack(side="left", fill="x", expand=True)
        label(left, "运行状态", font=theme.FONT_TITLE).pack(anchor="w")
        label(left, "谷歌 Chromecast 遥控器 → Windows 语音输入",
              font=theme.FONT_SMALL, fg=theme.MUTED).pack(anchor="w", pady=(2, 0))
        self.badge = RoundButton(
            header, "未启动", bg=theme.BG, fg=theme.MUTED, border=theme.BORDER,
            font=theme.FONT_SMALL_BOLD, padx=10, pady=4, radius=13,
        )
        self.badge.pack(side="right", anchor="n", pady=(3, 0))

        # ---- 四灯：一张白卡，四列，竖向细分隔线
        self.lamp_card = Card(body, padding=(4, 11))
        self.lamp_card.pack(fill="x", pady=(0, 12))
        lamp_row = self.lamp_card.inner
        self._lamps: dict[str, tuple] = {}
        for index, (key, name) in enumerate(
            (("bluetooth", "蓝牙"), ("voice", "语音链路"),
             ("keys", "按键服务"), ("doubao", "豆包注入"))
        ):
            lamp_row.grid_columnconfigure(index * 2, weight=1, uniform="lamp")
            lamp_row.grid_columnconfigure(index * 2 + 1, weight=0)
            if index:
                separator = tk.Frame(lamp_row, bg=theme.BORDER, width=1, height=34)
                separator.grid(row=0, column=index * 2 - 1, sticky="ns", pady=2)
                separator.grid_propagate(False)
            cell = tk.Frame(lamp_row, bg=theme.CARD)
            cell.grid(row=0, column=index * 2, sticky="ew", padx=(12, 12))
            label(cell, name, font=theme.FONT_SMALL, fg=theme.MUTED).pack(anchor="w")
            value_row = tk.Frame(cell, bg=theme.CARD)
            value_row.pack(anchor="w", pady=(4, 0))
            dot = LampDot(value_row, outer_bg=theme.CARD, size=7)
            dot.pack(side="left", padx=(0, 6))
            state = label(value_row, "—", font=theme.FONT_BODY_BOLD)
            state.pack(side="left")
            self._lamps[key] = (dot, state)

        # ---- 故障行：只在真的存在故障时出现
        self.fault_wrap = tk.Frame(body, bg=theme.BG)
        self.fault_line = label(self.fault_wrap, "", font=theme.FONT_SMALL,
                                fg=theme.MUTED, anchor="w", justify="left",
                                wraplength=540)
        self.fault_line.pack(anchor="w")

        # ---- 设备卡
        device = Card(body, padding=(16, 12))
        device.pack(fill="x", pady=(0, 12))
        dev_head = tk.Frame(device.inner, bg=theme.CARD)
        dev_head.pack(fill="x")
        label(dev_head, "设备", font=theme.FONT_SECTION).pack(side="left")
        IconLink(dev_head, "重新连接", command=self.shell.reconnect_now,
                 bg=theme.CARD).pack(side="right")
        dev_row = tk.Frame(device.inner, bg=theme.CARD)
        dev_row.pack(fill="x", pady=(8, 0))
        self.device_name = label(dev_row, "未选择遥控器", font=theme.FONT_BODY_BOLD)
        self.device_name.pack(side="left")
        self.battery_bar = tk.Canvas(dev_row, width=54, height=8, bg=theme.CARD,
                                     highlightthickness=0, bd=0)
        self.battery_bar.pack(side="right")
        self.battery_text = label(dev_row, "", font=theme.FONT_SMALL, fg=theme.MUTED)
        self.battery_text.pack(side="right", padx=(0, 8))

        # ---- 语音设置卡
        voice = Card(body, padding=(16, 12))
        voice.pack(fill="x", pady=(0, 10))
        voice_head = tk.Frame(voice.inner, bg=theme.CARD)
        voice_head.pack(fill="x")
        label(voice_head, "语音设置", font=theme.FONT_SECTION).pack(side="left")
        self._source_track = tk.Frame(voice_head, bg=theme.TRACK)
        self._source_track.pack(side="right")
        self.source_pills: list[tuple[str, RoundButton]] = []
        available = set(self.shell.available_voice_sources())
        for name in ("遥控器", "内置麦克风", "外接麦克风"):
            if name not in available:
                continue
            pill = RoundButton(
                self._source_track, name,
                command=lambda n=name: self.shell.switch_voice_source(n),
                bg=theme.TRACK, fg=theme.TEXT, border=theme.TRACK,
                font=theme.FONT_SMALL, padx=9, pady=3, radius=6,
            )
            pill.pack(side="left", padx=1, pady=1)
            self.source_pills.append((name, pill))

        ep_row = tk.Frame(voice.inner, bg=theme.CARD)
        ep_row.pack(fill="x", pady=(10, 0))
        ep_label = tk.Frame(ep_row, bg=theme.CARD, width=60, height=32)
        ep_label.pack(side="left")
        ep_label.pack_propagate(False)
        label(ep_label, "输出端点", font=theme.FONT_SMALL, fg=theme.MUTED).pack(
            side="left"
        )
        self.endpoint = ValueLine(ep_row, on_change=self.shell.set_endpoint,
                                  bg=theme.CARD)
        self.endpoint.pack(side="left", fill="x", expand=True)
        current = self.shell.current_endpoint_display()
        if current:
            self.endpoint.set_text(current)

        lim_row = tk.Frame(voice.inner, bg=theme.CARD)
        lim_row.pack(fill="x", pady=(8, 0))
        lim_label = tk.Frame(lim_row, bg=theme.CARD, width=60, height=32)
        lim_label.pack(side="left")
        lim_label.pack_propagate(False)
        label(lim_label, "录音时限", font=theme.FONT_SMALL, fg=theme.MUTED).pack(
            side="left"
        )
        lim_box = tk.Frame(lim_row, bg=theme.CARD, width=132, height=32)
        lim_box.pack(side="left")
        lim_box.pack_propagate(False)
        self.limit = ValueLine(lim_box, on_change=self.shell.set_recording_limit,
                               bg=theme.CARD)
        self.limit.pack(fill="both", expand=True)

        status_row = tk.Frame(voice.inner, bg=theme.CARD)
        status_row.pack(fill="x", pady=(12, 0))
        RoundButton(
            status_row, "测试语音输入", command=self.shell.test_voice,
            bg=theme.ACCENT, fg=theme.ACCENT_TEXT, border=theme.ACCENT,
            font=theme.FONT_BODY_BOLD, padx=14, pady=6, radius=6,
        ).pack(side="left")
        self.voice_dot = LampDot(status_row, outer_bg=theme.CARD, size=7)
        self.voice_dot.pack(side="left", padx=(14, 6))
        self.voice_status = label(status_row, "语音状态：未测试",
                                  font=theme.FONT_SMALL, fg=theme.MUTED)
        self.voice_status.pack(side="left")
        return page

    def _build_keys_page(self) -> tk.Frame:
        page = tk.Frame(self.content, bg=theme.BG)
        header = tk.Frame(page, bg=theme.BG)
        header.pack(fill="x", pady=(2, 12))
        label(header, "按键映射", font=theme.FONT_TITLE).pack(side="left")
        label(header, "只读 · 当前配置", font=theme.FONT_SMALL, fg=theme.MUTED).pack(
            side="right"
        )
        card = Card(page, padding=(16, 12))
        card.pack(fill="both", expand=True)
        self.keys_body = card.inner
        return page

    # -- 页面切换 -------------------------------------------------------
    def show_page(self, key: str) -> None:
        self.page = key
        for nav_key, item in self.nav.items():
            item.set_active(nav_key == key)
        self.status_page.pack_forget()
        self.keys_page.pack_forget()
        (self.status_page if key == "status" else self.keys_page).pack(
            fill="both", expand=True
        )
        if key == "keys":
            self._render_keys()

    def _render_keys(self) -> None:
        for child in self.keys_body.winfo_children():
            child.destroy()
        for row_index in range(200):
            self.keys_body.grid_rowconfigure(row_index, weight=0, uniform="")
        self.keys_body.grid_columnconfigure(0, weight=1, uniform="")
        self.keys_body.grid_columnconfigure(1, weight=0, uniform="")

        _settings, bindings, _issues = self.shell.read_settings()
        try:
            order = remote_layout.button_order()
            names = remote_layout.display_names()
        except Exception:  # noqa: BLE001
            order, names = (), {}

        if not order:
            label(self.keys_body, "没有可显示的按键映射", font=theme.FONT_BODY,
                  fg=theme.MUTED).grid(row=0, column=0, sticky="w")
            return

        # 两列表头：左边物理按键，右边当前映射。表头与数据之间一条细线。
        label(self.keys_body, "遥控器按键", font=theme.FONT_SMALL,
              fg=theme.MUTED).grid(row=0, column=0, sticky="w", padx=(4, 0))
        label(self.keys_body, "映射动作", font=theme.FONT_SMALL,
              fg=theme.MUTED, anchor="e").grid(row=0, column=1, sticky="e", padx=(0, 4))
        hline(self.keys_body, bg=theme.BORDER).grid(
            row=1, column=0, columnspan=2, sticky="ew", pady=(8, 2), padx=(4, 4)
        )

        # 每条映射占一个加权行：卡片有剩余高度时，行距会均分到各行，
        # 而不是全部堆在最后一行下面。
        for index, button_id in enumerate(order):
            row = 2 + index * 2
            self.keys_body.grid_rowconfigure(row, weight=1, uniform="key-row")
            label(self.keys_body, names.get(button_id, button_id),
                  font=theme.FONT_BODY_BOLD).grid(
                      row=row, column=0, sticky="w", padx=(4, 12), pady=2
                  )
            action = key_mapping.button_action_for(
                bindings, button_id, key_mapping.ButtonTrigger.SINGLE_CLICK
            )
            label(self.keys_body, settings_ui._action_to_display(action),
                  font=theme.FONT_BODY, anchor="e").grid(
                      row=row, column=1, sticky="e", padx=(12, 4), pady=2
                  )
            if index < len(order) - 1:
                hline(self.keys_body, bg=theme.BORDER).grid(
                    row=row + 1, column=0, columnspan=2, sticky="ew",
                    padx=(4, 4)
                )

    # -- 显示 -----------------------------------------------------------
    def show(self) -> None:
        """显示窗口：透明建好 → 裁圆角 → 画完第一帧 → 再恢复不透明。"""

        self.attributes("-alpha", 0.0)
        self._place_window()
        self.deiconify()
        self.update_idletasks()
        win32.round_corners(self, theme.MAIN_RADIUS)
        self.update()
        self.attributes("-alpha", 1.0)
        self.lift()
        win32.foreground(self)
        win32.topmost(self, True)
        self.after(150, lambda: win32.topmost(self, False))
        self.render(self.shell.snapshot, self.shell.message_text())
        self.show_page(self.page)
        self._sync_autostart()

    def hide(self) -> None:
        try:
            if self.winfo_viewable():
                self._write_ui_state(
                    main_x=self.winfo_rootx(),
                    main_y=self.winfo_rooty(),
                    main_page=self.page,
                )
        except Exception:  # noqa: BLE001
            pass
        self.withdraw()
        self.shell._log_tray_event("window hidden to tray")

    # -- 渲染 -----------------------------------------------------------
    def render(self, snapshot: Snapshot, message: str = "") -> None:
        bg, fg, border = badge_colors(snapshot.summary_level)
        self.badge.set_text(snapshot.summary)
        self.badge.set_icon("check" if snapshot.summary_level == "ok" else None)
        self.badge.set_style(bg=bg, fg=fg, border=border)

        import time as _time

        grace = _time.time() < getattr(self.shell, "_doubao_grace_until", 0.0)
        for lamp in snapshot.lamps:
            dot, state = self._lamps[lamp.key]
            if lamp.key == "doubao" and grace and lamp.level == "fail":
                dot.set_color(theme.STATUS_IDLE)
                state.configure(text="重挂中")
            else:
                dot.set_color(lamp_color(lamp.level))
                state.configure(text=lamp.text)

        if snapshot.fault_count:
            self.fault_line.configure(
                text=f"故障：{snapshot.fault_count} 项  ·  {snapshot.detail}"
            )
            if not self.fault_wrap.winfo_manager():
                self.fault_wrap.pack(fill="x", padx=(2, 0), pady=(0, 10),
                                     after=self.lamp_card)
        elif self.fault_wrap.winfo_manager():
            self.fault_wrap.pack_forget()

        bluetooth = next((lamp for lamp in snapshot.lamps if lamp.key == "bluetooth"), None)
        bt_text = bluetooth.text if bluetooth else "未连接"
        if bt_text == "状态未知":
            bt_text = "未知"
        bt_ok = snapshot.status_known and not snapshot.stale
        self.rail_dot.set_color(
            lamp_color(bluetooth.level) if bt_ok and bluetooth else theme.STATUS_IDLE
        )
        self.rail_state.configure(text=f"蓝牙{bt_text}")

        voice_lamp = next((lamp for lamp in snapshot.lamps if lamp.key == "voice"), None)
        voice_text = voice_lamp.text if voice_lamp else "未启动"
        if voice_text == "状态未知":
            voice_text = "未知"
        self.rail_voice_dot.set_color(
            lamp_color(voice_lamp.level) if voice_lamp else theme.STATUS_IDLE
        )
        self.rail_voice.configure(text=f"语音{voice_text}")

        self.device_name.configure(text=snapshot.device_name or "未选择遥控器")
        bt_connected = bool(
            bluetooth
            and bluetooth.level == "ok"
            and snapshot.status_known
            and not snapshot.stale
        )
        self._draw_battery(
            snapshot.battery,
            connected=bt_connected and bool(snapshot.device_name),
        )

        for name, pill in self.source_pills:
            active = name == self.shell.voice_source
            pill.set_style(
                bg=theme.CARD if active else theme.TRACK,
                fg=theme.TEXT,
                border=theme.BORDER_STRONG if active else theme.TRACK,
                font=theme.FONT_SMALL_BOLD if active else theme.FONT_SMALL,
            )

        self._fill_endpoints()
        self._fill_limits()

        voice = next((lamp for lamp in snapshot.lamps if lamp.key == "voice"), None)
        level = voice.level if voice else "idle"
        self.voice_dot.set_color(lamp_color(level))
        state_text = voice.text if voice else "未测试"
        self.voice_status.configure(
            text=message or f"语音状态：{state_text}"
        )

    def _draw_battery(self, level: Optional[int], *, connected: bool = False) -> None:
        self.battery_bar.delete("all")
        width = 54
        draw_round_rect(self.battery_bar, 0, 1, width, 7, 3,
                        fill=theme.DIVIDER, outline=theme.DIVIDER)
        if level is None:
            self.battery_text.configure(text="已连接" if connected else "未连接")
            return
        filled = max(2.0, (width - 2) * max(0, min(100, level)) / 100)
        draw_round_rect(self.battery_bar, 1, 2, 1 + filled, 6, 2,
                        fill=theme.STATUS_OK, outline=theme.STATUS_OK)
        self.battery_text.configure(text=f"{level}%")

    def _fill_endpoints(self) -> None:
        endpoints = self.shell.endpoints
        if not endpoints:
            return
        values = [settings_ui._endpoint_display(e) for e in endpoints]
        self.endpoint.set_values(values, self.shell.current_endpoint_display())

    def _fill_limits(self) -> None:
        self.limit.set_values(
            self.shell.recording_limit_options(), self.shell.current_recording_limit()
        )
