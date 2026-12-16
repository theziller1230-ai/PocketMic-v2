"""生成 PocketMic 应用图标与托盘图标（纯标准库，无 PIL）。

设计稿见 taste/chromecast-ui/icon.html：24x24 网格的羽毛字形
（实心羽片 + 两根透明羽枝缝 + 圆头羽轴），应用图标为 Apple 风格圆角方形底
（圆角半径约为画布的 22.37%），羽毛居中占画布的 64%；托盘图标为透明底单色羽毛。

用法：
    python build/make_icon.py --style ink     # 默认：深墨底白羽
    python build/make_icon.py --style white   # 白底深墨羽
    python build/make_icon.py --style blue    # 蓝底白羽

输出（src/pm/assets/icons/）：
    pocketmic.ico          当前 --style 选择的应用图标（16/24/32/48/64/128/256）
    pocketmic-blue.ico     #007AFF 底 + #FFFFFF 羽毛
    pocketmic-white.ico    #FFFFFF 底 + #1D1D1F 羽毛（透明圆角外）
    pocketmic-ink.ico      #1D1D1F 底 + #FFFFFF 羽毛
    pocketmic-light.ico    透明底 #F5F5F7 羽毛（深色任务栏用，16/24/32/48）
    pocketmic-dark.ico     透明底 #1D1D1F 羽毛（浅色任务栏用，16/24/32/48）

三个风格变体每次都会一并写出，方便直接复制替换 pocketmic.ico。
"""

from __future__ import annotations

import argparse
import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICON_DIR = ROOT / "src" / "pm" / "assets" / "icons"

VIEWBOX = 24.0
CORNER_RADIUS = 0.2237        # 圆角半径占画布边长的比例（对应 CSS border-radius: 22.37%）
FEATHER_FRACTION = 0.64       # 应用图标中 24 网格字形占画布的比例，居中

APP_SIZES = (16, 24, 32, 48, 64, 128, 256)
TRAY_SIZES = (16, 24, 32, 48)

BLUE = (0, 122, 255, 255)     # #007AFF
WHITE = (255, 255, 255, 255)  # #FFFFFF
INK = (29, 29, 31, 255)       # #1D1D1F
LIGHT_COLOR = (245, 245, 247, 255)  # #F5F5F7，深色任务栏
DARK_COLOR = (29, 29, 31, 255)      # #1D1D1F，浅色任务栏

# style 名称 -> (背景色, 羽毛色)
STYLES = {
    "blue": (BLUE, WHITE),
    "white": (WHITE, INK),
    "ink": (INK, WHITE),
}

# 羽毛几何（24x24 网格坐标）
PLUME_START = (4.2, 19.8)
PLUME_CTRL_1 = (4.0, 9.4)
PLUME_TIP = (19.8, 4.2)
PLUME_CTRL_2 = (14.2, 20.0)
BARB_CUTS = (
    ((10.4, 13.6), (13.9, 15.1), 1.15),
    ((14.3, 9.7), (17.0, 10.8), 1.05),
)
STEM = ((4.2, 19.8), (2.6, 21.4), 1.6)


def _quadratic(p0, p1, p2, steps=48):
    out = []
    for index in range(steps + 1):
        t = index / steps
        mt = 1.0 - t
        out.append(
            (
                mt * mt * p0[0] + 2.0 * mt * t * p1[0] + t * t * p2[0],
                mt * mt * p0[1] + 2.0 * mt * t * p1[1] + t * t * p2[1],
            )
        )
    return out


def _plume_polygon():
    """羽片外轮廓：两段二次贝塞尔围成的封闭多边形（24 网格坐标）。"""
    first = _quadratic(PLUME_START, PLUME_CTRL_1, PLUME_TIP)
    second = _quadratic(PLUME_TIP, PLUME_CTRL_2, PLUME_START)
    return first + second[1:-1]


def _segment_tester(segment, scale_ss, offset_ss):
    """把 (端点A, 端点B, 线宽) 变换到子像素坐标并预计算距离检测参数。"""
    (ax, ay), (bx, by), width = segment
    ax = offset_ss + ax * scale_ss
    ay = offset_ss + ay * scale_ss
    bx = offset_ss + bx * scale_ss
    by = offset_ss + by * scale_ss
    dx = bx - ax
    dy = by - ay
    length_sq = dx * dx + dy * dy
    inv_length_sq = 1.0 / length_sq if length_sq else 0.0
    radius = width * scale_ss * 0.5
    return (ax, ay, dx, dy, inv_length_sq, radius * radius, radius)


def _hits_segment(px, py, tester) -> bool:
    ax, ay, dx, dy, inv_length_sq, radius_sq, _radius = tester
    t = ((px - ax) * dx + (py - ay) * dy) * inv_length_sq
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    ex = px - (ax + t * dx)
    ey = py - (ay + t * dy)
    return ex * ex + ey * ey <= radius_sq


def _edges(polygon):
    """扫描线填充用的边表，统一成 y1 < y2。"""
    edges = []
    count = len(polygon)
    for index in range(count):
        x1, y1 = polygon[index]
        x2, y2 = polygon[(index + 1) % count]
        if y1 == y2:
            continue
        if y1 < y2:
            edges.append((x1, y1, x2, y2))
        else:
            edges.append((x2, y2, x1, y1))
    return edges


def _scanline_intersections(edges, py):
    xs = []
    for x1, y1, x2, y2 in edges:
        if y1 <= py < y2:
            xs.append(x1 + (py - y1) * (x2 - x1) / (y2 - y1))
    xs.sort()
    return xs


def _span_columns(x0, x1, big):
    """连续区间 [x0, x1] 覆盖到的子像素列范围 [c0, c1)（按像素中心判定）。"""
    c0 = math.ceil(x0 - 0.5)
    c1 = math.ceil(x1 - 0.5)
    if c0 < 0:
        c0 = 0
    if c1 > big:
        c1 = big
    return c0, c1


def _rounded_row_span(py, big, radius):
    """圆角方形在子像素行 py 处的水平跨度 [x0, x1]。"""
    if py < 0.0 or py > big:
        return None
    inset = 0.0
    if py < radius:
        d = radius - py
        inset = radius - math.sqrt(max(0.0, radius * radius - d * d))
    elif py > big - radius:
        d = py - (big - radius)
        inset = radius - math.sqrt(max(0.0, radius * radius - d * d))
    return inset, big - inset


def _render_layers(size: int, with_background: bool):
    """计算一个尺寸的覆盖率图层。

    返回 (bg_counts, fg_counts, denom)，counts 为每个输出像素在
    ss x ss 超采样网格中被覆盖的子像素数（0..denom）。使用扫描线填充
    + 逐子像素判定羽枝缝/羽轴，避免对整张画布做逐像素多边形测试。
    """
    ss = 8 if size <= 64 else 4
    big = size * ss
    denom = ss * ss

    if with_background:
        glyph_side = size * FEATHER_FRACTION
        offset = (size - glyph_side) / 2.0
        glyph_scale = glyph_side / VIEWBOX
    else:
        offset = 0.0
        glyph_scale = size / VIEWBOX

    offset_ss = offset * ss
    scale_ss = glyph_scale * ss

    polygon = [
        (offset_ss + x * scale_ss, offset_ss + y * scale_ss)
        for x, y in _plume_polygon()
    ]
    edges = _edges(polygon)
    cut_testers = tuple(_segment_tester(cut, scale_ss, offset_ss) for cut in BARB_CUTS)
    stem_tester = _segment_tester(STEM, scale_ss, offset_ss)
    stem_ax, stem_ay, stem_dx, stem_dy, _inv, _r2, stem_radius = stem_tester
    stem_x0 = min(stem_ax, stem_ax + stem_dx) - stem_radius
    stem_x1 = max(stem_ax, stem_ax + stem_dx) + stem_radius
    stem_y0 = min(stem_ay, stem_ay + stem_dy) - stem_radius
    stem_y1 = max(stem_ay, stem_ay + stem_dy) + stem_radius
    stem_c0, stem_c1 = _span_columns(stem_x0, stem_x1, big)

    bg_counts = [0] * (size * size) if with_background else None
    fg_counts = [0] * (size * size)
    radius = CORNER_RADIUS * big

    for sy in range(big):
        py = sy + 0.5
        out_y = sy // ss
        row_base = out_y * size

        if with_background:
            span = _rounded_row_span(py, big, radius)
            if span is not None:
                c0, c1 = _span_columns(span[0], span[1], big)
                if c0 < c1:
                    x_start = c0 // ss
                    x_end = (c1 - 1) // ss
                    for ox in range(x_start, x_end + 1):
                        left = ox * ss
                        if c0 > left:
                            left = c0
                        right = (ox + 1) * ss
                        if c1 < right:
                            right = c1
                        if right > left:
                            bg_counts[row_base + ox] += right - left

        row_mark = None
        xs = _scanline_intersections(edges, py)
        if xs:
            row_mark = bytearray(big)
            for index in range(0, len(xs) - 1, 2):
                c0, c1 = _span_columns(xs[index], xs[index + 1], big)
                for c in range(c0, c1):
                    px = c + 0.5
                    if _hits_segment(px, py, cut_testers[0]) or _hits_segment(
                        px, py, cut_testers[1]
                    ):
                        continue
                    row_mark[c] = 1
                    fg_counts[row_base + c // ss] += 1

        if stem_y0 <= py < stem_y1 and stem_c0 < stem_c1:
            if row_mark is None:
                row_mark = bytearray(big)
            for c in range(stem_c0, stem_c1):
                if row_mark[c]:
                    continue
                if _hits_segment(c + 0.5, py, stem_tester):
                    row_mark[c] = 1
                    fg_counts[row_base + c // ss] += 1

    return bg_counts, fg_counts, denom


def _colorize(size: int, layers, background, feather):
    """把覆盖率图层合成为 RGBA 像素行（feather 叠加在 background 之上）。"""
    bg_counts, fg_counts, denom = layers
    inv_denom = 1.0 / denom
    bg_r, bg_g, bg_b, bg_a = background
    fg_r, fg_g, fg_b, fg_a = feather
    has_bg = bg_counts is not None
    rows = []
    index = 0
    for _y in range(size):
        row = []
        for _x in range(size):
            fc = fg_counts[index]
            bc = bg_counts[index] if has_bg else 0
            index += 1
            if fc == 0 and bc == 0:
                row.append((0, 0, 0, 0))
                continue
            fa = fc * inv_denom * (fg_a / 255.0)
            ba = bc * inv_denom * (bg_a / 255.0)
            if fa >= 1.0 and ba <= 0.0:
                row.append((fg_r, fg_g, fg_b, 255))
                continue
            inv_fa = 1.0 - fa
            bg_contrib = ba * inv_fa
            out_a = fa + bg_contrib
            if out_a <= 0.0:
                row.append((0, 0, 0, 0))
                continue
            inv_out = 1.0 / out_a
            r = int(round((fg_r * fa + bg_r * bg_contrib) * inv_out))
            g = int(round((fg_g * fa + bg_g * bg_contrib) * inv_out))
            b = int(round((fg_b * fa + bg_b * bg_contrib) * inv_out))
            a = int(round(255.0 * out_a))
            if a <= 0:
                row.append((0, 0, 0, 0))
            else:
                row.append((r, g, b, a))
        rows.append(row)
    return rows


def _png(rgba_rows) -> bytes:
    height = len(rgba_rows)
    width = len(rgba_rows[0])
    raw = bytearray()
    for row in rgba_rows:
        raw.append(0)
        for r, g, b, a in row:
            raw.extend((r, g, b, a))

    def chunk(tag: bytes, payload: bytes) -> bytes:
        return (
            struct.pack(">I", len(payload))
            + tag
            + payload
            + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


def build_ico(frames) -> bytes:
    """frames: [(size, png_bytes), ...] -> 标准 ICO（内嵌 PNG）。"""
    header = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries = bytearray()
    payload = bytearray()
    for size, data in frames:
        dim = size if size < 256 else 0
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        payload += data
    return header + bytes(entries) + bytes(payload)


def _build_app_ico(layers_by_size, background, feather) -> bytes:
    frames = [
        (size, _png(_colorize(size, layers_by_size[size], background, feather)))
        for size in APP_SIZES
    ]
    return build_ico(frames)


def _build_tray_ico(layers_by_size, color) -> bytes:
    frames = [
        (size, _png(_colorize(size, layers_by_size[size], (0, 0, 0, 0), color)))
        for size in TRAY_SIZES
    ]
    return build_ico(frames)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate PocketMic app and tray icons (pure standard library)."
    )
    parser.add_argument(
        "--style",
        choices=tuple(STYLES),
        default="ink",
        help="app icon style written to pocketmic.ico (default: ink)",
    )
    args = parser.parse_args(argv)

    ICON_DIR.mkdir(parents=True, exist_ok=True)

    app_layers = {size: _render_layers(size, True) for size in APP_SIZES}
    tray_layers = {size: _render_layers(size, False) for size in TRAY_SIZES}

    written = []
    for style_name, (background, feather) in STYLES.items():
        data = _build_app_ico(app_layers, background, feather)
        variant = ICON_DIR / f"pocketmic-{style_name}.ico"
        variant.write_bytes(data)
        written.append(variant)
        if style_name == args.style:
            target = ICON_DIR / "pocketmic.ico"
            target.write_bytes(data)
            written.append(target)

    for name, color in (
        ("pocketmic-light.ico", LIGHT_COLOR),
        ("pocketmic-dark.ico", DARK_COLOR),
    ):
        target = ICON_DIR / name
        target.write_bytes(_build_tray_ico(tray_layers, color))
        written.append(target)

    for target in written:
        print(f"wrote {target} ({target.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
