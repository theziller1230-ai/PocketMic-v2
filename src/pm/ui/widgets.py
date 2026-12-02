"""基础控件：卡片、胶囊按钮、状态灯、圆角绘制。

tkinter 没有圆角；只有窗口外轮廓用 Win32 region 裁圆角，内部卡片用 1px 边线，
符合"浅色白卡 + 小圆角、无阴影、无动画"的口径。
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional

from . import theme, win32


def draw_round_rect(canvas, x1, y1, x2, y2, r, **kwargs):
    points = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=12, **kwargs)


class Card(tk.Frame):
    """白底 1px 边线的分组卡片；子控件放进 `.inner`。"""

    def __init__(
        self,
        master,
        *,
        padding: int = theme.PAD,
        bg: str = theme.CARD,
        border: str = theme.BORDER,
        **kwargs,
    ) -> None:
        super().__init__(
            master,
            bg=bg,
            highlightbackground=border,
            highlightcolor=border,
            highlightthickness=1,
            bd=0,
            **kwargs,
        )
        pad_x, pad_y = padding if isinstance(padding, (tuple, list)) else (padding, padding)
        self.inner = tk.Frame(self, bg=bg)
        self.inner.pack(fill="both", expand=True, padx=pad_x, pady=max(0, pad_y - 2))


class Pill(tk.Label):
    """胶囊按钮 / 徽章。"""

    def __init__(
        self,
        master,
        text: str,
        *,
        command: Optional[Callable[[], None]] = None,
        bg: str = theme.ACCENT,
        fg: str = theme.ACCENT_TEXT,
        font=theme.FONT_BODY,
        padx: int = 12,
        pady: int = 5,
        border: Optional[str] = None,
        **kwargs,
    ) -> None:
        super().__init__(
            master, text=text, bg=bg, fg=fg, font=font,
            padx=padx, pady=pady, bd=0, **kwargs,
        )
        if border is not None:
            self.configure(
                highlightthickness=1, highlightbackground=border, highlightcolor=border
            )
        self._command = command
        if command is not None:
            self.configure(cursor="hand2")
            self.bind("<Button-1>", lambda _e: command())

    def set_text(self, text: str) -> None:
        self.configure(text=text)

    def set_style(self, *, bg: str, fg: str, border: Optional[str] = None) -> None:
        self.configure(bg=bg, fg=fg)
        if border is None:
            self.configure(highlightthickness=0)
        else:
            self.configure(
                highlightthickness=1, highlightbackground=border, highlightcolor=border
            )


class LampDot(tk.Canvas):
    """9px 状态灯。"""

    def __init__(
        self, master, *, outer_bg: Optional[str] = None, size: Optional[int] = None
    ) -> None:
        self._size = size or theme.LAMP_SIZE
        super().__init__(
            master,
            width=self._size,
            height=self._size,
            bg=outer_bg or master.cget("bg"),
            highlightthickness=0,
            bd=0,
        )
        self._dot = self.create_oval(
            0, 0, self._size - 1, self._size - 1, fill=theme.STATUS_IDLE, outline=""
        )

    def set_color(self, color: str) -> None:
        self.itemconfigure(self._dot, fill=color)


def label(
    master,
    text: str,
    *,
    font=theme.FONT_BODY,
    fg: str = theme.TEXT,
    bg: Optional[str] = None,
    **kwargs,
) -> tk.Label:
    return tk.Label(
        master, text=text, font=font, fg=fg, bg=bg or master.cget("bg"),
        anchor=kwargs.pop("anchor", "w"), **kwargs,
    )


def hline(master, *, bg: Optional[str] = None) -> tk.Frame:
    return tk.Frame(
        master, height=1, bg=bg or theme.DIVIDER, bd=0, highlightthickness=0
    )


def lamp_color(level: str) -> str:
    return {
        "ok": theme.STATUS_OK,
        "idle": theme.STATUS_IDLE,
        "fail": theme.STATUS_FAIL,
    }.get(level, theme.STATUS_IDLE)


class GlyphButton(tk.Canvas):
    """自绘的窗口按钮（– 最小化 / × 关闭），不用系统标题栏那种老式按钮。"""

    def __init__(self, master, kind: str, *, command=None, bg: str = theme.CARD,
                 size: int = 30) -> None:
        super().__init__(master, width=size, height=size, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._bg = bg
        self._kind = kind
        self._size = size
        self._command = command
        self._draw(False)
        self.bind("<Enter>", lambda _e: self._draw(True))
        self.bind("<Leave>", lambda _e: self._draw(False))
        self.bind("<Button-1>", lambda _e: command() if command else None)

    def _draw(self, hover: bool) -> None:
        self.delete("all")
        size = self._size
        if hover:
            draw_round_rect(self, 4, 4, size - 4, size - 4, 5,
                            fill=theme.BG if self._bg == theme.CARD else theme.DIVIDER,
                            outline="")
        mid = size / 2
        pad = 7
        if self._kind == "min":
            self.create_line(pad + 1, mid, size - pad - 1, mid,
                             fill=theme.TEXT, width=1.4, capstyle="round")
        else:
            self.create_line(pad + 1, pad + 1, size - pad - 1, size - pad - 1,
                             fill=theme.TEXT, width=1.4, capstyle="round")
            self.create_line(size - pad - 1, pad + 1, pad + 1, size - pad - 1,
                             fill=theme.TEXT, width=1.4, capstyle="round")


class FeatherMark(tk.Canvas):
    """小羽毛标（窗口标题栏用，和托盘图标同一造型）。"""

    def __init__(self, master, *, size: int = 18, color: str = theme.TEXT,
                 bg: str = theme.CARD) -> None:
        super().__init__(master, width=size, height=size, bg=bg,
                         highlightthickness=0, bd=0)
        s = size / 24.0
        # 叶片轮廓（与 build/make_icon.py 同一条曲线，只画描边）
        points = []
        for i in range(25):
            t = i / 24
            x = (1 - t) ** 2 * 4.4 + 2 * (1 - t) * t * 4.0 + t * t * 20.0
            y = (1 - t) ** 2 * 20.4 + 2 * (1 - t) * t * 9.0 + t * t * 4.0
            points.extend((x * s, y * s))
        self.create_line(*points, fill=color, width=max(1.0, 1.6 * s),
                         smooth=True, capstyle="round")
        self.create_line(2.2 * s, 22.2 * s, 18.6 * s, 5.8 * s,
                         fill=color, width=max(1.0, 1.4 * s), capstyle="round")


class ValueLine(tk.Frame):
    """只读值 + 「更改」文字链接（点开才弹列表，平时不占框）。"""

    def __init__(self, master, *, on_change=None, bg: Optional[str] = None,
                 display=None) -> None:
        super().__init__(master, bg=bg or master.cget("bg"))
        self._on_change = on_change
        self._display = display or (lambda value: value)
        self._values: list[str] = []
        self._current = ""
        self._popup = None
        self.value = tk.Label(self, text="—", font=theme.FONT_BODY, fg=theme.TEXT,
                              bg=self.cget("bg"), anchor="w")
        self.value.pack(side="left", fill="x", expand=True)
        self.link = tk.Label(self, text="更改", font=theme.FONT_SMALL, fg=theme.MUTED,
                             bg=self.cget("bg"), cursor="hand2")
        self.link.pack(side="right", padx=(8, 0))
        self.link.bind("<Button-1>", lambda _e: self._open())

    def set_values(self, values, current=None, *, display=None) -> None:
        self._values = list(values)
        if display is not None:
            self._display = display
        if current is not None:
            self._current = current
        self.value.configure(text=self._display(self._current))

    def set_text(self, text: str) -> None:
        self._current = text
        self.value.configure(text=self._display(text))

    def _open(self) -> None:
        if not self._values:
            return
        if self._popup is not None:
            self._close()
            return
        self.update_idletasks()
        width = max(320, min(460, self.value.winfo_width() + self.link.winfo_width() + 40))
        x = self.value.winfo_rootx()
        y = self.winfo_rooty() + self.winfo_height() + 4
        popup = tk.Toplevel(self)
        popup.overrideredirect(True)
        popup.configure(bg=theme.BORDER)
        popup.attributes("-topmost", True)
        body = tk.Frame(popup, bg=theme.CARD)
        body.pack(fill="both", expand=True, padx=1, pady=1)
        for value in self._values:
            row = tk.Label(body, text=self._display(value), font=theme.FONT_SMALL,
                           fg=theme.TEXT, bg=theme.CARD, anchor="w", padx=10, pady=6,
                           wraplength=width - 28)
            row.pack(fill="x")
            row.bind("<Enter>", lambda _e, r=row: r.configure(bg=theme.BG))
            row.bind("<Leave>", lambda _e, r=row: r.configure(bg=theme.CARD))
            row.bind("<Button-1>", lambda _e, v=value: self._choose(v))
        popup.update_idletasks()
        height = max(48, body.winfo_reqheight())
        # 弹层别超出屏幕底部
        _left, _top, _right, _bottom = win32.work_area()
        if y + height > _bottom - 4:
            y = max(_top + 4, self.winfo_rooty() - height - 4)
        popup.geometry(f"{width}x{height}+{x}+{y}")
        popup.focus_force()
        popup.after(350, lambda: popup.bind("<FocusOut>", lambda _e: self._close())
                    if popup.winfo_exists() else None)
        self._popup = popup

    def _choose(self, value: str) -> None:
        self._close()
        self.set_text(value)
        if self._on_change is not None:
            self._on_change(value)

    def _close(self) -> None:
        if self._popup is not None:
            self._popup.destroy()
            self._popup = None


class Link(tk.Label):
    """文字链接：无边框、次要色，悬停变深。"""

    def __init__(self, master, text: str, *, command=None, bg: Optional[str] = None,
                 fg: str = theme.MUTED) -> None:
        parent_bg = bg or master.cget("bg")
        super().__init__(master, text=text, font=theme.FONT_SMALL, fg=fg,
                         bg=parent_bg, cursor="hand2")
        self._fg = fg
        self.bind("<Enter>", lambda _e: self.configure(fg=theme.TEXT))
        self.bind("<Leave>", lambda _e: self.configure(fg=self._fg))
        if command is not None:
            self.bind("<Button-1>", lambda _e: command())
