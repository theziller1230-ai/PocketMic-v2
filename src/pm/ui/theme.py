"""视觉常量：浅色白卡、清晰黑字、小圆角。"""

from __future__ import annotations

BG = "#F2F2F4"
CARD = "#FFFFFF"
BORDER = "#E6E6EA"
TEXT = "#141416"
MUTED = "#4B5057"
DIVIDER = "#F2F2F5"

STATUS_OK = "#34AB53"
STATUS_IDLE = "#9E9EA6"
STATUS_FAIL = "#E5484D"

ACCENT = "#1D1D1F"
ACCENT_TEXT = "#FFFFFF"

FONT_FAMILY = "Microsoft YaHei UI"
# 负字号 = 直接指定像素高度。正数（点）会被 GDI 换算成 9*96/72=12.0 之类的
# 分数像素，缩放后发虚；写死像素能让 ClearType 正确对齐像素网格。
FONT_SMALL = (FONT_FAMILY, -12)
FONT_BODY = (FONT_FAMILY, -13)
FONT_BODY_BOLD = (FONT_FAMILY, -13, "bold")
FONT_SECTION = (FONT_FAMILY, -14, "bold")
FONT_TITLE = (FONT_FAMILY, -22, "bold")
FONT_BRAND = (FONT_FAMILY, -14, "bold")

MAIN_WIDTH = 740
MAIN_HEIGHT = 604
MAIN_RADIUS = 8
RAIL_WIDTH = 96

CARD_RADIUS = 6
PAD = 10
ROW_HEIGHT = 24
LAMP_SIZE = 9
