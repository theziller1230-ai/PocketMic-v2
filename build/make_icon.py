"""生成 PocketMic 托盘图标（纯标准库，无 PIL）。

托盘是深色任务栏时用浅色羽毛、浅色任务栏时用深色羽毛；16px 也要认得出，
所以用"实心叶片 + 透明羽枝缝 + 一根伸出的小棍"的实心画法，不用细线。

用法：python build/make_icon.py
输出：src/pm/assets/icons/pocketmic-light.ico（深色任务栏用）
      src/pm/assets/icons/pocketmic-dark.ico （浅色任务栏用）
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICON_DIR = ROOT / "src" / "pm" / "assets" / "icons"
SUPERSAMPLE = 6
VIEWBOX = 24.0

LIGHT_COLOR = (245, 245, 247, 255)   # 深色任务栏
DARK_COLOR = (29, 29, 31, 255)       # 浅色任务栏


def _quad(p0, p1, p2, steps=40):
    out = []
    for index in range(steps + 1):
        t = index / steps
        out.append(
            (
                (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1],
            )
        )
    return out


def _leaf_polygon():
    """叶片外轮廓（24 网格坐标）：根部(3.6,20.4) → 尖端(20.4,3.6)。"""

    base = (3.6, 20.4)
    tip = (20.4, 3.6)
    left = _quad(base, (3.4, 9.4), tip)
    right = _quad(base, (14.6, 20.6), tip)
    return left + right[1:]


def _dist_to_segment(px, py, ax, ay, bx, by) -> float:
    dx, dy = bx - ax, by - ay
    length_sq = dx * dx + dy * dy
    if length_sq == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_sq))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _inside_polygon(px, py, polygon) -> bool:
    inside = False
    count = len(polygon)
    for index in range(count):
        x1, y1 = polygon[index]
        x2, y2 = polygon[(index + 1) % count]
        if (y1 > py) != (y2 > py):
            x_cross = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
            if px < x_cross:
                inside = not inside
    return inside


def _barb_segments():
    """叶片内的三根羽枝缝（透明），以及伸出叶片的那根小棍。"""

    base = (3.6, 20.4)
    tip = (20.4, 3.6)
    slits = []
    for t, length in ((0.34, 5.0), (0.52, 4.4), (0.70, 3.4)):
        sx = base[0] + (tip[0] - base[0]) * t
        sy = base[1] + (tip[1] - base[1]) * t
        slits.append((sx, sy, sx + length * 0.72, sy + length * 0.30))
    stem = (base[0] - 1.9, base[1] + 1.9, base[0] + 0.2, base[1] - 0.2)
    return slits, stem


def render(size: int, color) -> list[list[tuple[int, int, int, int]]]:
    scale_factor = size / VIEWBOX
    ss = SUPERSAMPLE
    big = size * ss
    polygon = [(x * big / VIEWBOX, y * big / VIEWBOX) for x, y in _leaf_polygon()]
    slits, stem = _barb_segments()
    slit_width = 1.15 * big / VIEWBOX
    stem_width = 1.5 * big / VIEWBOX
    slits_scaled = [
        (a * big / VIEWBOX, b * big / VIEWBOX, c * big / VIEWBOX, d * big / VIEWBOX)
        for a, b, c, d in slits
    ]
    stem_scaled = tuple(v * big / VIEWBOX for v in stem)

    coverage = [[0.0] * big for _ in range(big)]
    for y in range(big):
        py = y + 0.5
        for x in range(big):
            px = x + 0.5
            if _inside_polygon(px, py, polygon):
                covered = True
                for ax, ay, bx, by in slits_scaled:
                    if _dist_to_segment(px, py, ax, ay, bx, by) <= slit_width / 2:
                        covered = False
                        break
                if covered:
                    coverage[y][x] = 1.0
    # 小棍画在叶片外面那一段，保证 16px 也能看出"羽毛不是树叶"
    ax, ay, bx, by = stem_scaled
    for y in range(big):
        py = y + 0.5
        for x in range(big):
            px = x + 0.5
            if coverage[y][x] == 0.0 and _dist_to_segment(px, py, ax, ay, bx, by) <= stem_width / 2:
                coverage[y][x] = 1.0

    rows = []
    for y in range(size):
        row = []
        for x in range(size):
            total = 0.0
            for sy in range(ss):
                for sx in range(ss):
                    total += coverage[y * ss + sy][x * ss + sx]
            alpha = int(round(color[3] * total / (ss * ss)))
            row.append((color[0], color[1], color[2], alpha))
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


def build_ico(color, sizes=(16, 32, 48)) -> bytes:
    frames = [(size, _png(render(size, color))) for size in sizes]
    header = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries = b""
    payload = b""
    for size, data in frames:
        entries += struct.pack(
            "<BBBBHHII",
            size if size < 256 else 0,
            size if size < 256 else 0,
            0, 0, 1, 32, len(data), offset,
        )
        offset += len(data)
        payload += data
    return header + entries + payload


if __name__ == "__main__":
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    for name, color in (("pocketmic-light.ico", LIGHT_COLOR), ("pocketmic-dark.ico", DARK_COLOR)):
        target = ICON_DIR / name
        target.write_bytes(build_ico(color))
        print(f"wrote {target} ({target.stat().st_size} bytes)")
