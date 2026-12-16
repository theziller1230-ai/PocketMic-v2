"""Compact tray popup: battery, four lamps and voice source.

Apple-minimal flat panel (320×220): created lazily on first tray click.
"""

from __future__ import annotations

import os
import time
import tkinter as tk
from typing import TYPE_CHECKING, Optional

from . import theme, win32
from .state import Snapshot
from .widgets import (
    FeatherMark, GlyphButton, LampDot, Link, RoundButton,
    badge_colors, draw_round_rect, label, lamp_color,
)

if TYPE_CHECKING:  # pragma: no cover
    from .app import Shell

PANEL_WIDTH = 320
PANEL_PAD = 14


class TrayPanel(tk.Toplevel):
    def __init__(self, shell: "Shell") -> None:
        super().__init__(shell.root)
        self.shell = shell
        self.withdraw()
        self.overrideredirect(True)
        self.configure(bg=theme.BORDER)
        self.attributes("-topmost", True)
        self._hiding = False
        self._watch_job = None
        self._ignore_until = 0.0
        self._got_focus = False
        self._source_pills: dict[str, RoundButton] = {}
        self._lamps: dict[str, tuple[LampDot, tk.Label]] = {}
        self._build()
        self.bind("<Escape>", lambda _e: self.hide())
        self.bind("<FocusIn>", self._on_focus_in)

    # -- construction ---------------------------------------------------
    def _build(self) -> None:
        outer = tk.Frame(self, bg=theme.BORDER)
        outer.pack(fill="both", expand=True)
        body = tk.Frame(outer, bg=theme.CARD)
        body.pack(fill="both", expand=True, padx=1, pady=1)
        inner = tk.Frame(body, bg=theme.CARD)
        inner.pack(fill="both", expand=True, padx=PANEL_PAD, pady=10)

        header = tk.Frame(inner, bg=theme.CARD)
        header.pack(fill="x")
        FeatherMark(header, size=18, bg=theme.CARD).pack(side="left", padx=(0, 6))
        label(header, "PocketMic", font=theme.FONT_TRAY_BRAND).pack(side="left")
        self.badge = RoundButton(
            header, "状态未知", bg=theme.BG, fg=theme.MUTED, border=theme.BORDER,
            font=theme.FONT_SMALL_BOLD, padx=8, pady=3, radius=12,
        )
        self.badge.pack(side="left", padx=(8, 0))
        GlyphButton(header, "refresh", command=self.shell.restart_service,
                    bg=theme.CARD, size=24).pack(side="right")

        # 2×2 lamps
        status = tk.Frame(inner, bg=theme.CARD)
        status.pack(fill="x", pady=(8, 0))
        status.grid_columnconfigure(0, weight=1, uniform="lamp")
        status.grid_columnconfigure(1, weight=1, uniform="lamp")
        for index, (key, name) in enumerate((
            ("bluetooth", "蓝牙"),
            ("voice", "语音链路"),
            ("keys", "按键服务"),
            ("doubao", "豆包注入"),
        )):
            cell = tk.Frame(status, bg=theme.CARD)
            cell.grid(row=index // 2, column=index % 2, sticky="ew",
                      padx=(0 if index % 2 == 0 else 12, 0), pady=2)
            label(cell, name, font=theme.FONT_SMALL, fg=theme.MUTED).pack(side="left")
            dot = LampDot(cell, outer_bg=theme.CARD, size=7)
            dot.pack(side="left", padx=(6, 5))
            state = label(cell, "—", font=theme.FONT_SMALL_BOLD)
            state.pack(side="left")
            self._lamps[key] = (dot, state)

        tk.Frame(inner, height=1, bg=theme.BORDER).pack(fill="x", pady=(8, 0))

        device = tk.Frame(inner, bg=theme.CARD)
        device.pack(fill="x", pady=(8, 0))
        self.device_name = label(device, "未选择遥控器", font=theme.FONT_SMALL_BOLD)
        self.device_name.pack(side="left")
        self.battery_bar = tk.Canvas(device, width=40, height=6, bg=theme.CARD,
                                     highlightthickness=0, bd=0)
        self.battery_bar.pack(side="right")
        self.battery_text = label(device, "", font=theme.FONT_SMALL, fg=theme.MUTED)
        self.battery_text.pack(side="right", padx=(0, 6))

        source = tk.Frame(inner, bg=theme.CARD)
        source.pack(fill="x", pady=(7, 0))
        self._source_host = tk.Frame(source, bg=theme.CARD)
        self._source_host.pack(side="left")
        self._rebuild_sources()

        footer = tk.Frame(inner, bg=theme.CARD)
        footer.pack(fill="x", pady=(8, 0))
        RoundButton(
            footer, "测试语音", command=self.shell.test_voice,
            bg=theme.ACCENT, fg=theme.ACCENT_TEXT, border=theme.ACCENT,
            font=theme.FONT_SMALL_BOLD, padx=10, pady=5, radius=6,
        ).pack(side="left")
        links = tk.Frame(footer, bg=theme.CARD)
        links.pack(side="right")
        Link(links, "退出", command=self.shell.quit, bg=theme.CARD,
             fg=theme.MUTED).pack(side="right")
        Link(links, "打开主窗口", command=self._open_main, bg=theme.CARD,
             fg=theme.ACCENT).pack(side="right", padx=(0, 12))

    def _rebuild_sources(self) -> None:
        for child in self._source_host.winfo_children():
            child.destroy()
        self._source_pills = {}
        track = tk.Frame(self._source_host, bg=theme.TRACK)
        track.pack(side="left")
        available = set(self.shell.available_voice_sources())
        for name in ("遥控器", "内置麦克风", "外接麦克风"):
            if name not in available:
                continue
            pill = RoundButton(
                track, name,
                command=lambda n=name: self._select_source(n),
                bg=theme.TRACK, fg=theme.TEXT, border=theme.TRACK,
                font=theme.FONT_SMALL, padx=9, pady=3, radius=6,
            )
            pill.pack(side="left", padx=1, pady=1)
            self._source_pills[name] = pill
        self._paint_sources()

    def _paint_sources(self) -> None:
        current = self.shell.voice_source
        for name, pill in self._source_pills.items():
            active = name == current
            pill.set_style(
                bg=theme.CARD if active else theme.TRACK,
                fg=theme.TEXT,
                border=theme.BORDER_STRONG if active else theme.TRACK,
                font=theme.FONT_SMALL_BOLD if active else theme.FONT_SMALL,
            )

    def _select_source(self, name: str) -> None:
        if name != self.shell.voice_source:
            self.shell.switch_voice_source(name)

    def _open_main(self) -> None:
        self.hide()
        self.shell.show_window()

    # -- rendering ------------------------------------------------------
    def render(self, snapshot: Snapshot, message: str = "") -> None:
        if not self.winfo_exists():
            return
        if message:
            self.badge.set_text(message[:10])
            self.badge.set_icon(None)
            self.badge.set_style(bg=theme.ACCENT, fg=theme.ACCENT_TEXT,
                                 border=theme.ACCENT)
        else:
            bg, fg, border = badge_colors(snapshot.summary_level)
            self.badge.set_text(snapshot.summary)
            self.badge.set_icon("check" if snapshot.summary_level == "ok" else None)
            self.badge.set_style(bg=bg, fg=fg, border=border)
        grace = time.time() < getattr(self.shell, "_doubao_grace_until", 0.0)
        for lamp in snapshot.lamps:
            pair = self._lamps.get(lamp.key)
            if pair is None:
                continue
            dot, state = pair
            if lamp.key == "doubao" and grace and lamp.level == "fail":
                dot.set_color(theme.STATUS_IDLE)
                state.configure(text="重挂中")
            else:
                dot.set_color(lamp_color(lamp.level))
                state.configure(text=lamp.text)
        self.device_name.configure(text=self._short_device(snapshot.device_name))
        bt_lamp = next((lamp for lamp in snapshot.lamps if lamp.key == "bluetooth"), None)
        connected = (
            snapshot.service_running
            and snapshot.status_known
            and not snapshot.stale
            and bool(snapshot.device_name)
            and bt_lamp is not None
            and bt_lamp.level == "ok"
        )
        self._draw_battery(snapshot.battery, connected=connected)
        self._paint_sources()

    @staticmethod
    def _short_device(name: str) -> str:
        text = (name or "未选择遥控器").split("·")[0].strip()
        for prefix in ("谷歌 ", "Google "):
            if text.startswith(prefix):
                text = text[len(prefix):]
                break
        if len(text) > 15:
            text = text[:14] + "…"
        return text

    def _draw_battery(self, level: Optional[int], *, connected: bool = False) -> None:
        self.battery_bar.delete("all")
        width = 40
        draw_round_rect(self.battery_bar, 0, 1, width, 6, 2.5,
                        fill=theme.DIVIDER, outline=theme.DIVIDER)
        if level is None:
            self.battery_text.configure(text="已连接" if connected else "未连接")
            return
        filled = max(2.0, (width - 2) * max(0, min(100, level)) / 100)
        draw_round_rect(self.battery_bar, 1, 2, 1 + filled, 5, 1.5,
                        fill=theme.STATUS_OK, outline=theme.STATUS_OK)
        self.battery_text.configure(text=f"{level}%")

    # -- window behaviour ----------------------------------------------
    def is_visible(self) -> bool:
        try:
            return bool(self.winfo_viewable())
        except tk.TclError:
            return False

    def show_near_tray(self, anchor=None) -> None:
        self._ignore_until = time.monotonic() + 0.5
        self._got_focus = False
        self._rebuild_sources()
        self.render(self.shell.snapshot, self.shell.message_text())
        self.deiconify()
        self.update_idletasks()
        width = min(340, max(PANEL_WIDTH, self.winfo_reqwidth()))
        height = max(220, self.winfo_reqheight())
        left, top, right, bottom = win32.work_area(self)
        if anchor and int(anchor[0]) > 0 and int(anchor[1]) > 0:
            ax, ay = int(anchor[0]), int(anchor[1])
            x = ax - width // 2
            y = ay - height - 10
            if y < top + 8:
                y = ay + 10
        else:
            x = right - width - 14
            y = bottom - height - 14
        x = max(left + 8, min(x, right - width - 8))
        y = max(top + 8, min(y, bottom - height - 8))
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.update()
        win32.round_corners(self, theme.MAIN_RADIUS)
        self.lift()
        try:
            self.focus_force()
        except tk.TclError:
            pass
        win32.topmost(self, True)
        self._schedule_watch()

    def _on_focus_in(self, _event=None) -> None:
        self._got_focus = True

    def suppress_watch(self, seconds: float = 1.0) -> None:
        """Ignore transient foreground changes caused by the tray click itself."""
        self._ignore_until = max(self._ignore_until, time.monotonic() + max(0.0, seconds))

    def _schedule_watch(self) -> None:
        self._cancel_watch()
        self._watch_job = self.after(250, self._watch_foreground)

    def _cancel_watch(self) -> None:
        job, self._watch_job = self._watch_job, None
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass

    def _watch_foreground(self) -> None:
        self._watch_job = None
        if not self.is_visible() or not self._got_focus:
            return
        if time.monotonic() < self._ignore_until:
            self._watch_job = self.after(250, self._watch_foreground)
            return
        foreground = int(win32.user32.GetForegroundWindow() or 0)
        if foreground:
            panel_hwnd = win32.root_hwnd(self)
            main = self.shell.window
            main_hwnd = win32.root_hwnd(main) if main is not None else 0
            if foreground == main_hwnd:
                self.hide()
                return
            if foreground != panel_hwnd:
                if win32.window_pid(foreground) != os.getpid():
                    self.hide()
                    return
        self._watch_job = self.after(250, self._watch_foreground)

    def hide(self) -> None:
        if self._hiding:
            return
        self._hiding = True
        self._cancel_watch()
        try:
            self.withdraw()
        finally:
            self._hiding = False
