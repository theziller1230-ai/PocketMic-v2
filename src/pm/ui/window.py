"""主窗口：照 `main-window-sidebar.png` 的效果图重排（只动界面，不动逻辑）。"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING, Optional

from .. import key_mapping, remote_layout, settings_ui
from . import theme, win32
from .state import Snapshot
from .widgets import (
    Card, FeatherMark, GlyphButton, LampDot, Link, Pill, ValueLine,
    draw_round_rect, hline, label, lamp_color,
)

if TYPE_CHECKING:  # pragma: no cover
    from .app import Shell

NAV_PAGES = (("status", "状态"), ("keys", "按键映射"))

RAIL_WIDTH = 122
CONTENT_PAD = 22
CARD_PAD = 18


class BrandBar(tk.Frame):
    """左侧的品牌行：一根细竖线 + 名称（效果图里的 `| VCVR`）。"""

    def __init__(self, master, text: str, *, font=theme.FONT_TITLE, bg=theme.BG) -> None:
        super().__init__(master, bg=bg)
        bar = tk.Frame(self, bg=theme.TEXT, width=2, height=18)
        bar.pack(side="left", padx=(0, 8))
        bar.pack_propagate(False)
        label(self, text, font=font, bg=bg).pack(side="left")


class LampCell(tk.Frame):
    """一盏灯：圆环图标 + 两行文字（名称在上、状态在下）。"""

    def __init__(self, master, name: str) -> None:
        super().__init__(master, bg=theme.CARD)
        self._canvas = tk.Canvas(self, width=20, height=20, bg=theme.CARD,
                                 highlightthickness=0, bd=0)
        self._canvas.pack(side="left", padx=(0, 8))
        self._ring = self._canvas.create_oval(1, 1, 19, 19, outline=theme.STATUS_IDLE, width=2)
        self._dot = self._canvas.create_oval(7, 7, 13, 13, fill=theme.STATUS_IDLE, outline="")
        text = tk.Frame(self, bg=theme.CARD)
        text.pack(side="left")
        self._name = label(text, name, font=theme.FONT_SMALL, fg=theme.MUTED)
        self._name.pack(anchor="w")
        self._state = label(text, "—", font=theme.FONT_BODY_BOLD)
        self._state.pack(anchor="w")

    def set(self, level: str, text: str) -> None:
        color = lamp_color(level)
        self._canvas.itemconfigure(self._ring, outline=color)
        self._canvas.itemconfigure(self._dot, fill=color)
        self._state.configure(text=text)


class NavItem(tk.Frame):
    def __init__(self, master, text: str, command) -> None:
        super().__init__(master, bg=theme.BG)
        self._canvas = tk.Canvas(self, bg=theme.BG, highlightthickness=0, bd=0, height=34)
        self._canvas.pack(fill="x")
        self._text = self._canvas.create_text(
            10, 17, text=text, anchor="w", font=theme.FONT_BODY, fill=theme.TEXT
        )
        self._chevron = self._canvas.create_text(
            84, 17, text="›", anchor="e", font=theme.FONT_BODY, fill=theme.MUTED
        )
        self._active = False
        self._canvas.configure(cursor="hand2")
        self._canvas.bind("<Button-1>", lambda _e: command())
        self._canvas.bind("<Configure>", lambda _e: self._redraw())

    def set_active(self, active: bool) -> None:
        self._active = active
        self._redraw()

    def _redraw(self) -> None:
        width = max(2, self._canvas.winfo_width())
        height = max(2, self._canvas.winfo_height())
        self._canvas.delete("bg")
        if self._active:
            draw_round_rect(self._canvas, 0.5, 0.5, width - 0.5, height - 0.5, 8,
                            fill=theme.CARD, outline=theme.CARD, tags="bg")
            self._canvas.tag_lower("bg")
            self._canvas.itemconfigure(self._chevron, fill=theme.TEXT)
        else:
            self._canvas.itemconfigure(self._chevron, fill=theme.MUTED)
        self._canvas.itemconfigure(self._text, fill=theme.TEXT)
        self._canvas.coords(self._chevron, width - 10, height / 2)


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
        self.page = "status"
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

    # -- 布局 -----------------------------------------------------------
    def _build(self) -> None:
        shell = tk.Frame(self, bg=theme.BORDER)
        shell.pack(fill="both", expand=True)
        inner = tk.Frame(shell, bg=theme.BG)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        titlebar = tk.Frame(inner, bg=theme.CARD, height=40)
        titlebar.pack(side="top", fill="x")
        titlebar.pack_propagate(False)
        titlebar_left = tk.Frame(titlebar, bg=theme.CARD)
        titlebar_left.pack(side="left", padx=(14, 0))
        FeatherMark(titlebar_left, size=16, bg=theme.CARD).pack(side="left")
        title_label = label(titlebar_left, "PocketMic 遥控器", font=theme.FONT_BODY_BOLD,
                            bg=theme.CARD)
        title_label.pack(side="left", padx=(8, 0))
        title_buttons = tk.Frame(titlebar, bg=theme.CARD)
        title_buttons.pack(side="right", padx=(0, 6))
        GlyphButton(title_buttons, "close", command=self.hide,
                    bg=theme.CARD).pack(side="right")
        GlyphButton(title_buttons, "min", command=self.hide,
                    bg=theme.CARD).pack(side="right", padx=(0, 2))
        hline(inner).pack(side="top", fill="x")

        footer_bar = tk.Frame(inner, bg=theme.BG)
        footer_bar.pack(side="bottom", fill="x", padx=(CONTENT_PAD, CONTENT_PAD), pady=(0, 10))
        self.rail_dot = LampDot(footer_bar, outer_bg=theme.BG, size=7)
        self.rail_dot.pack(side="left", padx=(0, 6))
        self.rail_state = label(footer_bar, "蓝牙 未连接", font=theme.FONT_SMALL, fg=theme.MUTED)
        self.rail_state.pack(side="left")
        self.rail_voice = label(footer_bar, "· 语音服务 未启动", font=theme.FONT_SMALL,
                                fg=theme.MUTED)
        self.rail_voice.pack(side="left")
        Link(footer_bar, "退出程序", command=self.shell.quit).pack(side="right")
        Link(footer_bar, "查看日志", command=self.shell.open_logs).pack(side="right", padx=(0, 18))

        body = tk.Frame(inner, bg=theme.BG)
        body.pack(side="top", fill="both", expand=True)

        for widget in (titlebar, titlebar_left, title_label):
            widget.bind("<Button-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._drag)

        rail = tk.Frame(body, bg=theme.BG, width=RAIL_WIDTH)
        rail.pack(side="left", fill="y")
        rail.pack_propagate(False)

        rail_body = tk.Frame(rail, bg=theme.BG)
        rail_body.pack(side="top", fill="both", expand=True, padx=12, pady=(18, 0))
        BrandBar(rail_body, "PocketMic", font=theme.FONT_BODY_BOLD).pack(anchor="w")
        label(rail_body, "遥控器控制台", font=theme.FONT_SMALL, fg=theme.MUTED).pack(
            anchor="w", pady=(2, 18)
        )
        self.nav: dict[str, NavItem] = {}
        for key, text in NAV_PAGES:
            item = NavItem(rail_body, text, lambda k=key: self.show_page(k))
            item.pack(fill="x", pady=1)
            self.nav[key] = item
        # 让导航项里的 chevron 对齐到栏宽
        for item in self.nav.values():
            item.pack_configure(fill="x")

        self.content = tk.Frame(body, bg=theme.BG)
        self.content.pack(side="left", fill="both", expand=True,
                          padx=(0, CONTENT_PAD), pady=(14, 6))

        self.status_page = self._build_status_page()
        self.keys_page = self._build_keys_page()
        self.show_page("status")

    def _build_status_page(self) -> tk.Frame:
        page = tk.Frame(self.content, bg=theme.BG)

        body = tk.Frame(page, bg=theme.BG)
        body.pack(side="top", fill="x")

        # ---- 顶部：kicker / 品牌 / 副标题 + 徽章
        header = tk.Frame(body, bg=theme.BG)
        header.pack(fill="x")
        left = tk.Frame(header, bg=theme.BG)
        left.pack(side="left", fill="x", expand=True)

        title_row = tk.Frame(left, bg=theme.BG)
        title_row.pack(anchor="w")
        BrandBar(title_row, "PocketMic", font=theme.FONT_TITLE).pack(anchor="w")
        label(left, "谷歌 Chromecast 遥控器 → Windows 语音输入",
              font=theme.FONT_SMALL, fg=theme.MUTED).pack(anchor="w", pady=(3, 0))
        self.badge = Pill(header, "未启动", bg=theme.STATUS_IDLE, fg="#FFFFFF",
                          font=theme.FONT_SMALL, padx=14, pady=5)
        self.badge.pack(side="right", anchor="n")

        # ---- 四灯（白卡内一行：实心点 + 名称 + 状态，无分隔线）
        lamp_card = Card(body, padding=(CARD_PAD, 16))
        lamp_card.pack(fill="x", pady=(16, 0))
        lamp_row = lamp_card.inner
        self._lamps: dict[str, tuple] = {}
        for index, (key, name) in enumerate(
            (("bluetooth", "蓝牙"), ("voice", "语音链路"),
             ("keys", "按键服务"), ("doubao", "豆包注入"))
        ):
            cell = tk.Frame(lamp_row, bg=theme.CARD)
            cell.grid(row=0, column=index, sticky="w", padx=(0, 22))
            dot = LampDot(cell, size=7)
            dot.pack(side="left", padx=(0, 7))
            label(cell, name, font=theme.FONT_SMALL, fg=theme.MUTED).pack(side="left")
            state = label(cell, "—", font=theme.FONT_BODY_BOLD)
            state.pack(side="left", padx=(7, 0))
            self._lamps[key] = (dot, state)

        # ---- 故障行 + 原始状态
        fault_wrap = tk.Frame(body, bg=theme.BG)
        fault_wrap.pack(fill="x", pady=(10, 0), padx=(2, 0))
        self.fault_line = label(fault_wrap, "故障：无", font=theme.FONT_SMALL,
                                fg=theme.MUTED)
        self.fault_line.pack(side="left")
        self.state_line = label(body, "", font=theme.FONT_SMALL, fg=theme.MUTED)
        self.state_line.pack(anchor="w", padx=(2, 0), pady=(3, 0))

        # ---- 设备：标题行放"状态 + 重新连接"，下一行是名字 + 电量
        device = Card(body, padding=(CARD_PAD, 16))
        device.pack(fill="x", pady=(16, 0))
        dev_head = tk.Frame(device.inner, bg=theme.CARD)
        dev_head.pack(fill="x")
        label(dev_head, "设备", font=theme.FONT_SECTION).pack(side="left")
        Link(dev_head, "重新连接", command=self.shell.reconnect_now).pack(side="right")
        self.device_hint = label(dev_head, "", font=theme.FONT_SMALL, fg=theme.MUTED)
        self.device_hint.pack(side="right", padx=(0, 14))

        dev_row = tk.Frame(device.inner, bg=theme.CARD)
        dev_row.pack(fill="x", pady=(8, 0))
        self.device_name = label(dev_row, "未选择遥控器", font=theme.FONT_BODY_BOLD)
        self.device_name.pack(side="left")
        self.battery_text = label(dev_row, "", font=theme.FONT_SMALL, fg=theme.MUTED)
        self.battery_text.pack(side="right", padx=(8, 0))
        self.battery_bar = tk.Canvas(dev_row, width=54, height=8, bg=theme.CARD,
                                     highlightthickness=0, bd=0)
        self.battery_bar.pack(side="right")

        # ---- 语音设置
        voice = Card(body, padding=(CARD_PAD, 16))
        voice.pack(fill="x", pady=(16, 0))
        voice_head = tk.Frame(voice.inner, bg=theme.CARD)
        voice_head.pack(fill="x")
        label(voice_head, "语音设置", font=theme.FONT_SECTION).pack(side="left")

        source_row = tk.Frame(voice_head, bg=theme.CARD)
        source_row.pack(side="right")
        self.source_pills: list[Pill] = []
        available = set(self.shell.available_voice_sources())
        for name in ("遥控器", "内置麦克风", "外接麦克风"):
            if name not in available:
                continue
            pill = Pill(source_row, name, bg=theme.CARD, fg=theme.TEXT,
                        border=theme.BORDER, font=theme.FONT_SMALL, padx=12, pady=3,
                        command=lambda n=name: self.shell.switch_voice_source(n))
            pill.pack(side="left", padx=(0, 6))
            self.source_pills.append(pill)

        ep_row = tk.Frame(voice.inner, bg=theme.CARD)
        ep_row.pack(fill="x", pady=(14, 0))
        label(ep_row, "输出端点", font=theme.FONT_SMALL, fg=theme.MUTED).pack(side="left")
        self.endpoint = ValueLine(ep_row, on_change=self.shell.set_endpoint,
                                  bg=theme.CARD)
        current = self.shell.current_endpoint_display()
        if current:
            self.endpoint.set_text(current)
        self.endpoint.pack(side="left", fill="x", expand=True, padx=(16, 0))

        lim_row = tk.Frame(voice.inner, bg=theme.CARD)
        lim_row.pack(fill="x", pady=(10, 0))
        label(lim_row, "录音时限", font=theme.FONT_SMALL, fg=theme.MUTED).pack(side="left")
        self.limit = ValueLine(lim_row, on_change=self.shell.set_recording_limit,
                               bg=theme.CARD)
        self.limit.pack(side="left", fill="x", expand=True, padx=(16, 0))

        status_row = tk.Frame(voice.inner, bg=theme.CARD)
        status_row.pack(fill="x", pady=(18, 0))
        Pill(status_row, "测试语音输入", bg=theme.ACCENT, fg=theme.ACCENT_TEXT,
             font=theme.FONT_BODY_BOLD, padx=20, pady=7,
             command=self.shell.test_voice).pack(side="left")
        self.voice_dot = LampDot(status_row, outer_bg=theme.CARD, size=7)
        self.voice_dot.pack(side="left", padx=(18, 7))
        self.voice_status = label(status_row, "语音状态：未测试", font=theme.FONT_SMALL,
                                  fg=theme.MUTED)
        self.voice_status.pack(side="left")
        return page

    def _build_keys_page(self) -> tk.Frame:
        page = tk.Frame(self.content, bg=theme.BG)
        header = tk.Frame(page, bg=theme.BG)
        header.pack(fill="x")
        BrandBar(header, "按键映射", font=theme.FONT_TITLE).pack(side="left")
        label(header, "只读", font=theme.FONT_SMALL, fg=theme.MUTED).pack(side="right")
        card = Card(page, padding=(CARD_PAD, 14))
        card.pack(fill="both", expand=True, pady=(14, 0))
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
        hline(self.keys_body).grid(row=1, column=0, columnspan=2, sticky="ew",
                                   pady=(8, 2), padx=(4, 4))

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
                hline(self.keys_body).grid(
                    row=row + 1, column=0, columnspan=2, sticky="ew",
                    padx=(4, 4)
                )

    # -- 显示 -----------------------------------------------------------
    def show(self) -> None:
        """显示窗口：透明建好 → 裁圆角 → 画完第一帧 → 再恢复不透明。

        直接 deiconify 会先露出一块未绘制的黑面再刷白，用户看到"黑一下白一下"。
        """

        self.attributes("-alpha", 0.0)
        self.deiconify()
        self.update_idletasks()
        self.geometry(f"{theme.MAIN_WIDTH}x{theme.MAIN_HEIGHT}")
        win32.round_corners(self, theme.MAIN_RADIUS)
        self.update()
        self.attributes("-alpha", 1.0)
        self.lift()
        win32.foreground(self)
        win32.topmost(self, True)
        self.after(150, lambda: win32.topmost(self, False))
        self.render(self.shell.snapshot, self.shell.message_text())
        self.show_page(self.page)

    def hide(self) -> None:
        self.withdraw()
        self.shell._log_tray_event("window hidden to tray")

    # -- 渲染 -----------------------------------------------------------
    def render(self, snapshot: Snapshot, message: str = "") -> None:
        badge_color = {
            "ok": theme.STATUS_OK, "idle": theme.STATUS_IDLE, "fail": theme.STATUS_FAIL,
        }.get(snapshot.summary_level, theme.STATUS_IDLE)
        self.badge.set_text(
            f"✓ {snapshot.summary}" if snapshot.summary_level == "ok" else snapshot.summary
        )
        self.badge.set_style(bg=badge_color, fg="#FFFFFF")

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

        self.fault_line.configure(
            text="故障：无" if not snapshot.fault_count else f"故障：{snapshot.fault_count} 项"
        )
        self.state_line.configure(text=snapshot.detail)
        bluetooth = next((lamp for lamp in snapshot.lamps if lamp.key == "bluetooth"), None)
        self.rail_dot.set_color(
            theme.STATUS_OK if snapshot.status_known and not snapshot.stale
            else theme.STATUS_IDLE
        )
        self.rail_state.configure(text=f"蓝牙 {bluetooth.text if bluetooth else '未连接'}")
        voice_lamp = next((lamp for lamp in snapshot.lamps if lamp.key == "voice"), None)
        self.rail_voice.configure(text=f"语音服务 {voice_lamp.text if voice_lamp else '未启动'}")

        self.device_name.configure(text=snapshot.device_name or "未选择遥控器")
        running = snapshot.service_running and snapshot.status_known and not snapshot.stale
        self.device_hint.configure(
            text=("已连接" if running else
                  ("未启动" if not snapshot.service_running else "状态更新滞后"))
        )
        self._draw_battery(snapshot.battery)

        for pill in self.source_pills:
            active = pill.cget("text") == self.shell.voice_source
            pill.set_style(
                bg=theme.ACCENT if active else theme.CARD,
                fg=theme.ACCENT_TEXT if active else theme.TEXT,
                border=None if active else theme.BORDER,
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

    def _draw_battery(self, level: Optional[int]) -> None:
        self.battery_bar.delete("all")
        width = 54
        draw_round_rect(self.battery_bar, 0, 1, width, 7, 3,
                        fill=theme.DIVIDER, outline=theme.DIVIDER)
        if level is None:
            self.battery_text.configure(
                text="电量未知" if self.shell.snapshot.device_name else ""
            )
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
