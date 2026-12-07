"""Compact tray popup: battery, four lamps and voice source.

This is a glanceable strip, not a miniature main window. It is created lazily
on the first tray click; a user who never opens the full window pays only for
this small Toplevel.
"""

from __future__ import annotations

import os
import time
import tkinter as tk
from typing import TYPE_CHECKING, Optional

from . import theme, win32
from .state import Snapshot
from .widgets import FeatherMark, Link, Pill, draw_round_rect, label, lamp_color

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
        self._source_pills: dict[str, Pill] = {}
        self._lamps: dict[str, tuple[tk.Label, tk.Label]] = {}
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
        inner.pack(fill="both", expand=True, padx=PANEL_PAD, pady=11)

        header = tk.Frame(inner, bg=theme.CARD)
        header.pack(fill="x")
        FeatherMark(header, size=16, bg=theme.CARD).pack(side="left", padx=(0, 6))
        label(header, "PocketMic", font=theme.FONT_BRAND).pack(side="left")
        self.badge = Pill(header, "状态未知", bg=theme.STATUS_IDLE, fg="#FFFFFF",
                          font=(theme.FONT_FAMILY, -11), padx=6, pady=1)
        self.badge.pack(side="left", padx=(8, 0))
        Link(header, "↻", command=self.shell.restart_service).pack(side="right")

        self._divider(inner, (9, 7))

        # 2×2 灯，而不是四行：一行一个太像主窗口的缩小版。
        status = tk.Frame(inner, bg=theme.CARD)
        status.pack(fill="x")
        status.grid_columnconfigure(0, weight=1, uniform="lamp")
        status.grid_columnconfigure(1, weight=1, uniform="lamp")
        for index, (key, name) in enumerate((
            ("bluetooth", "蓝牙"),
            ("voice", "语音"),
            ("keys", "按键"),
            ("doubao", "豆包"),
        )):
            cell = tk.Frame(status, bg=theme.CARD)
            cell.grid(row=index // 2, column=index % 2, sticky="ew",
                      padx=(0 if index % 2 == 0 else 9, 0), pady=2)
            dot = label(cell, "◆", font=(theme.FONT_FAMILY, -14), fg=theme.STATUS_IDLE)
            dot.pack(side="left", padx=(1, 7))
            label(cell, name, font=(theme.FONT_FAMILY, -11), fg=theme.MUTED).pack(side="left")
            state = label(cell, "—", font=(theme.FONT_FAMILY, -11), anchor="e")
            state.pack(side="right")
            self._lamps[key] = (dot, state)

        self._divider(inner, (9, 7))

        device = tk.Frame(inner, bg=theme.CARD)
        device.pack(fill="x")
        self.device_name = label(device, "未选择遥控器",
                                 font=(theme.FONT_FAMILY, -12, "bold"))
        self.device_name.pack(side="left")
        self.battery_text = label(device, "", font=(theme.FONT_FAMILY, -11),
                                  fg=theme.MUTED)
        self.battery_text.pack(side="right")
        self.battery_bar = tk.Canvas(device, width=34, height=6, bg=theme.CARD,
                                     highlightthickness=0, bd=0)
        self.battery_bar.pack(side="right", padx=(0, 5))

        source = tk.Frame(inner, bg=theme.CARD)
        source.pack(fill="x", pady=(7, 0))
        self._source_host = tk.Frame(source, bg=theme.CARD)
        self._source_host.pack(side="left")
        self._rebuild_sources()

        footer = tk.Frame(inner, bg=theme.CARD)
        footer.pack(fill="x", pady=(9, 0))
        Link(footer, "主窗口", command=self._open_main).pack(side="left")
        Link(footer, "退出", command=self.shell.quit).pack(side="right")

    @staticmethod
    def _divider(parent, pady) -> None:
        line = tk.Frame(parent, height=1, bg=theme.DIVIDER, bd=0, highlightthickness=0)
        line.pack(fill="x", pady=pady)

    def _rebuild_sources(self) -> None:
        for child in self._source_host.winfo_children():
            child.destroy()
        self._source_pills = {}
        available = set(self.shell.available_voice_sources())
        for name in ("遥控器", "内置麦克风", "外接麦克风"):
            if name not in available:
                continue
            pill = Pill(self._source_host, name, bg=theme.CARD, fg=theme.TEXT,
                        border=theme.BORDER, font=(theme.FONT_FAMILY, -11),
                        padx=7, pady=2,
                        command=lambda n=name: self._select_source(n))
            pill.pack(side="left", padx=(0, 4))
            self._source_pills[name] = pill
        self._paint_sources()

    def _paint_sources(self) -> None:
        current = self.shell.voice_source
        for name, pill in self._source_pills.items():
            active = name == current
            pill.configure(
                bg=theme.ACCENT if active else theme.CARD,
                fg=theme.ACCENT_TEXT if active else theme.TEXT,
                highlightthickness=0 if active else 1,
                highlightbackground=theme.BORDER,
                highlightcolor=theme.BORDER,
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
        level_color = {
            "ok": theme.STATUS_OK,
            "idle": theme.STATUS_IDLE,
            "fail": theme.STATUS_FAIL,
        }.get(snapshot.summary_level, theme.STATUS_IDLE)
        if message:
            self.badge.configure(text=message[:10], bg=theme.ACCENT)
        else:
            self.badge.configure(text=snapshot.summary, bg=level_color)
        for lamp in snapshot.lamps:
            pair = self._lamps.get(lamp.key)
            if pair is None:
                continue
            dot, state = pair
            dot.configure(fg=lamp_color(lamp.level))
            state.configure(text=lamp.text)
        self.device_name.configure(text=self._short_device(snapshot.device_name))
        self._draw_battery(snapshot.battery)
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

    def _draw_battery(self, level: Optional[int]) -> None:
        self.battery_bar.delete("all")
        width = 32
        draw_round_rect(self.battery_bar, 0, 1, width, 5, 2,
                        fill=theme.DIVIDER, outline=theme.DIVIDER)
        if level is None:
            self.battery_text.configure(text="电量未知")
            return
        filled = max(2.0, (width - 2) * max(0, min(100, level)) / 100)
        draw_round_rect(self.battery_bar, 1, 2, 1 + filled, 4, 1,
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
        width = min(360, max(PANEL_WIDTH, self.winfo_reqwidth()))
        height = max(180, self.winfo_reqheight())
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
