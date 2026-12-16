"""基础控件：卡片、圆角按钮、状态灯、字段与自绘图标。

tkinter 没有原生圆角；只有按钮/胶囊/徽章和窗口外轮廓自绘圆角，
卡片仍是 1px 直边白卡，符合"平面、无阴影、无动画、低内存"的口径。
"""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from typing import Callable, Optional

from . import theme, win32


def badge_colors(level: str) -> tuple[str, str, str]:
    """状态徽章配色：底色、文字色、边线色。"""
    if level == "ok":
        return theme.BADGE_OK_BG, theme.BADGE_OK_FG, theme.BADGE_OK_BORDER
    if level == "fail":
        return theme.BADGE_FAIL_BG, theme.BADGE_FAIL_FG, theme.BADGE_FAIL_BORDER
    return theme.BG, theme.MUTED, theme.BORDER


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


class RoundButton(tk.Canvas):
    """自绘圆角按钮 / 胶囊 / 徽章；无阴影、无动画，只做即时状态色。"""

    _ICON_SIZES = {"check": 12}
    _ICON_GAP = 5

    def __init__(
        self,
        master,
        text: str,
        *,
        command: Optional[Callable[[], None]] = None,
        bg: str = theme.ACCENT,
        fg: str = theme.ACCENT_TEXT,
        border: Optional[str] = None,
        font=theme.FONT_BODY,
        padx: int = 12,
        pady: int = 5,
        radius: int = 13,
        icon: Optional[str] = None,
        **kwargs,
    ) -> None:
        self._text = text
        self._command = command
        self._bg = bg
        self._fg = fg
        self._border = border or bg
        self._font = font
        self._padx = padx
        self._pady = pady
        self._radius = radius
        self._icon = icon
        self._hover = False
        super().__init__(
            master, bg=master.cget("bg"), highlightthickness=0, bd=0,
            cursor="hand2" if command is not None else "", **kwargs
        )
        if command is not None:
            self.bind("<Enter>", lambda _e: self._set_hover(True))
            self.bind("<Leave>", lambda _e: self._set_hover(False))
            self.bind("<Button-1>", lambda _e: command())
        self._resize()

    def set_text(self, text: str) -> None:
        if text != self._text:
            self._text = text
            self._resize()

    def set_icon(self, icon: Optional[str]) -> None:
        if icon != self._icon:
            self._icon = icon
            self._resize()

    def set_style(
        self, *, bg: str, fg: str, border: Optional[str] = None, font=None
    ) -> None:
        next_border = border or bg
        next_font = font or self._font
        if (
            bg == self._bg
            and fg == self._fg
            and next_border == self._border
            and next_font == self._font
        ):
            return
        self._bg = bg
        self._fg = fg
        self._border = next_border
        self._font = next_font
        self._resize()

    def _measure(self) -> tuple[int, int]:
        font = tkfont.Font(root=self, font=self._font)
        text_width = font.measure(self._text)
        icon_size = self._ICON_SIZES.get(self._icon or "", 0)
        content = text_width + icon_size + (self._ICON_GAP if icon_size else 0)
        width = content + 2 * self._padx + 2
        height = font.metrics("linespace") + 2 * self._pady + 2
        return max(20, width), max(20, height)

    def _resize(self) -> None:
        width, height = self._measure()
        self.configure(width=width, height=height)
        self._draw()

    def _set_hover(self, hover: bool) -> None:
        if hover == self._hover:
            return
        self._hover = hover
        self._draw()

    def _draw_icon(self, kind: str, x: float, y: float, size: int, color: str) -> None:
        s = size / 24.0
        width = max(1.3, 1.9 * s)
        if kind == "check":
            self.create_line(
                x + 5 * s, y + 12.5 * s, x + 9.2 * s, y + 16.7 * s,
                x + 19 * s, y + 7 * s, fill=color, width=width,
                capstyle="round", joinstyle="round",
            )

    def _draw(self) -> None:
        self.delete("all")
        width = int(self.cget("width"))
        height = int(self.cget("height"))
        bg, border, fg = self._bg, self._border, self._fg
        if self._hover and self._command is not None:
            if bg == theme.ACCENT:
                bg = theme.ACCENT_HOVER
            elif bg == theme.CARD:
                bg = "#FBFBFC"
                border = theme.BORDER_STRONG
            elif bg == theme.TRACK:
                bg = "#F1F1F3"
        r = min(self._radius, width / 2, height / 2)
        draw_round_rect(self, 0.5, 0.5, width - 0.5, height - 0.5, r,
                        fill=bg, outline=border)
        font = tkfont.Font(root=self, font=self._font)
        text_width = font.measure(self._text)
        icon_size = self._ICON_SIZES.get(self._icon or "", 0)
        content = text_width + icon_size + (self._ICON_GAP if icon_size else 0)
        x = (width - content) / 2
        if icon_size:
            self._draw_icon(self._icon, x, (height - icon_size) / 2, icon_size, fg)
            x += icon_size + self._ICON_GAP
        self.create_text(x, height / 2, text=self._text, font=self._font,
                         fill=fg, anchor="w")


class Toggle(tk.Frame):
    """极简开关：30×18 圆角轨道 + 白色滑块；无动画。"""

    def __init__(self, master, *, text: str = "", value: bool = False,
                 command=None, bg: Optional[str] = None) -> None:
        parent_bg = bg or master.cget("bg")
        super().__init__(master, bg=parent_bg)
        self._value = bool(value)
        self._command = command
        self._canvas = tk.Canvas(self, width=30, height=18, bg=parent_bg,
                                 highlightthickness=0, bd=0, cursor="hand2")
        self._canvas.pack(side="left")
        self._label = None
        if text:
            self._label = label(self, text, font=theme.FONT_SMALL, fg=theme.MUTED,
                                bg=parent_bg)
            self._label.configure(cursor="hand2")
            self._label.pack(side="left", padx=(7, 0))
            self._label.bind("<Button-1>", self._click)
        self._canvas.bind("<Button-1>", self._click)
        self._draw()

    def set_value(self, value: bool) -> None:
        value = bool(value)
        if value != self._value:
            self._value = value
            self._draw()

    def _click(self, _event=None) -> None:
        if self._command is not None:
            self._command(not self._value)

    def _draw(self) -> None:
        canvas = self._canvas
        canvas.delete("all")
        color = theme.ACCENT if self._value else theme.BORDER_STRONG
        draw_round_rect(canvas, 1, 1, 29, 17, 8, fill=color, outline=color)
        cx = 22 if self._value else 8
        canvas.create_oval(cx - 6, 3, cx + 6, 15, fill=theme.CARD, outline="")


class LampDot(tk.Canvas):
    """状态灯；默认 7px，始终与文字并排出现。"""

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
    """自绘窗口/刷新图标按钮：最小化、关闭、刷新。"""

    def __init__(self, master, kind: str, *, command=None, bg: str = theme.CARD,
                 size: int = 28) -> None:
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
        ink = theme.MUTED
        if hover:
            if self._kind == "close":
                draw_round_rect(self, 4, 3, size - 4, size - 3, 5,
                                fill=theme.STATUS_FAIL, outline="")
                ink = "#FFFFFF"
            else:
                draw_round_rect(self, 3, 3, size - 3, size - 3, 5,
                                fill=theme.BG if self._bg == theme.CARD else theme.DIVIDER,
                                outline="")
                ink = theme.TEXT
        s = size / 24.0
        width = max(1.2, 1.8 * s)
        if self._kind == "min":
            self.create_line(5 * s, 12 * s, 19 * s, 12 * s,
                             fill=ink, width=width, capstyle="round")
        elif self._kind == "close":
            self.create_line(6 * s, 6 * s, 18 * s, 18 * s,
                             fill=ink, width=width, capstyle="round")
            self.create_line(18 * s, 6 * s, 6 * s, 18 * s,
                             fill=ink, width=width, capstyle="round")
        elif self._kind == "refresh":
            self.create_arc(5 * s, 5 * s, 19 * s, 19 * s, start=45, extent=270,
                            style="arc", outline=ink, width=width)
            self.create_line(19.5 * s, 4 * s, 19.5 * s, 9.5 * s,
                             fill=ink, width=width, capstyle="round")
            self.create_line(19.5 * s, 9.5 * s, 14 * s, 9.5 * s,
                             fill=ink, width=width, capstyle="round")


class FeatherMark(tk.Canvas):
    """PocketMic 应用图标标记：深墨圆角底 + 白羽，与 pocketmic.ico 一致。"""

    @staticmethod
    def _quad(p0, p1, p2, steps=18):
        out = []
        for index in range(steps + 1):
            t = index / steps
            out.append((
                (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1],
            ))
        return out

    def __init__(self, master, *, size: int = 20, color: str = "#FFFFFF",
                 bg: str = theme.CARD) -> None:
        super().__init__(master, width=size, height=size, bg=bg,
                         highlightthickness=0, bd=0)
        tile = theme.TEXT
        draw_round_rect(self, 0.5, 0.5, size - 0.5, size - 0.5,
                        max(2.0, size * 0.2237), fill=tile, outline=tile)
        gs = size * 0.64 / 24.0
        offset = (size - 24.0 * gs) / 2.0
        base, tip = (4.2, 19.8), (19.8, 4.2)
        left = self._quad(base, (4.0, 9.4), tip)
        right = self._quad(tip, (14.2, 20.0), base)
        points = left + right[1:-1]
        flat = []
        for point in points:
            flat.extend((offset + point[0] * gs, offset + point[1] * gs))
        self.create_polygon(*flat, fill=color, outline="", smooth=False)
        # Two transparent barb cuts, revealing the ink tile beneath.
        self.create_line(
            offset + 10.4 * gs, offset + 13.6 * gs,
            offset + 13.9 * gs, offset + 15.1 * gs,
            fill=tile, width=max(1.0, 1.15 * gs), capstyle="round",
        )
        self.create_line(
            offset + 14.3 * gs, offset + 9.7 * gs,
            offset + 17.0 * gs, offset + 10.8 * gs,
            fill=tile, width=max(1.0, 1.05 * gs), capstyle="round",
        )
        self.create_line(
            offset + 4.2 * gs, offset + 19.8 * gs,
            offset + 2.6 * gs, offset + 21.4 * gs,
            fill=color, width=max(1.0, 1.6 * gs), capstyle="round",
        )


class ValueLine(tk.Frame):
    """只读值 + 自绘下拉箭头，点开才弹列表；平时呈一个 32px 的边框字段。"""

    def __init__(self, master, *, on_change=None, bg: Optional[str] = None,
                 display=None) -> None:
        super().__init__(
            master,
            bg=bg or master.cget("bg"),
            highlightbackground=theme.BORDER,
            highlightcolor=theme.BORDER,
            highlightthickness=1,
            bd=0,
            height=32,
            cursor="hand2",
        )
        self.pack_propagate(False)
        self._on_change = on_change
        self._display = display or (lambda value: value)
        self._values: list[str] = []
        self._current = ""
        self._popup = None
        self.value = tk.Label(
            self, text="—", font=theme.FONT_BODY, fg=theme.TEXT,
            bg=self.cget("bg"), anchor="w", cursor="hand2"
        )
        self.value.pack(side="left", fill="both", expand=True, padx=(10, 0))
        self.chev = tk.Canvas(
            self, width=12, height=12, bg=self.cget("bg"),
            highlightthickness=0, bd=0, cursor="hand2"
        )
        self.chev.pack(side="right", padx=(4, 9))
        self.chev.create_line(2, 4, 6, 8, 10, 4, fill=theme.MUTED, width=1.5,
                              capstyle="round", joinstyle="round")
        for widget in (self, self.value, self.chev):
            widget.bind("<Button-1>", lambda _e: self._open())
            widget.bind("<Enter>", lambda _e: self._border(True))
            widget.bind("<Leave>", lambda _e: self._border(False))

    def _border(self, hover: bool) -> None:
        color = theme.BORDER_STRONG if hover else theme.BORDER
        self.configure(highlightbackground=color, highlightcolor=color)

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
        width = max(280, min(460, max(self.winfo_width(), 280)))
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self.winfo_height() + 4
        popup = tk.Toplevel(self)
        popup.overrideredirect(True)
        popup.configure(bg=theme.BORDER)
        popup.attributes("-topmost", True)
        body = tk.Frame(popup, bg=theme.CARD)
        body.pack(fill="both", expand=True, padx=1, pady=1)
        for value in self._values:
            row = tk.Label(body, text=self._display(value), font=theme.FONT_BODY,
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
    """文字链接：无边框，悬停变色。"""

    def __init__(self, master, text: str, *, command=None, bg: Optional[str] = None,
                 fg: str = theme.MUTED) -> None:
        parent_bg = bg or master.cget("bg")
        super().__init__(master, text=text, font=theme.FONT_SMALL, fg=fg,
                         bg=parent_bg, cursor="hand2")
        self._fg = fg
        self._hover_fg = theme.ACCENT_HOVER if fg == theme.ACCENT else theme.TEXT
        self.bind("<Enter>", lambda _e: self.configure(fg=self._hover_fg))
        self.bind("<Leave>", lambda _e: self.configure(fg=self._fg))
        if command is not None:
            self.bind("<Button-1>", lambda _e: command())


class IconLink(tk.Canvas):
    """带线性刷新图标的文字链接，用于「重新连接」。"""

    def __init__(self, master, text: str, *, command=None, bg: Optional[str] = None,
                 fg: str = theme.ACCENT) -> None:
        parent_bg = bg or master.cget("bg")
        self._text = text
        self._fg = fg
        self._hover_fg = theme.ACCENT_HOVER if fg == theme.ACCENT else theme.TEXT
        self._command = command
        font = tkfont.Font(root=master, font=theme.FONT_SMALL)
        self._height = max(18, font.metrics("linespace"))
        self._text_width = font.measure(text)
        self._icon = 12
        width = self._icon + 4 + self._text_width + 2
        super().__init__(master, width=width, height=self._height, bg=parent_bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self.bind("<Enter>", lambda _e: self._draw(self._hover_fg))
        self.bind("<Leave>", lambda _e: self._draw(self._fg))
        if command is not None:
            self.bind("<Button-1>", lambda _e: command())
        self._draw(fg)

    def _draw(self, color: str) -> None:
        self.delete("all")
        h = self._height / 2
        top = h - 6
        s = 12 / 24.0
        self.create_arc(4 * s, top + 4 * s, 20 * s, top + 20 * s,
                        start=45, extent=270, style="arc", outline=color,
                        width=1.5)
        self.create_line(20 * s, top + 4 * s, 20 * s, top + 9.5 * s,
                         fill=color, width=1.5, capstyle="round")
        self.create_line(20 * s, top + 9.5 * s, 14.5 * s, top + 9.5 * s,
                         fill=color, width=1.5, capstyle="round")
        self.create_text(self._icon + 4, h, text=self._text,
                         font=theme.FONT_SMALL, fill=color, anchor="w")
