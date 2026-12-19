"""用 Pillow 把每日文案渲染成有手绘笔记本感的 3:4 图文卡片（1080×1440）。"""
from __future__ import annotations

import html
import logging
import math
import random
import re
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from app.mascot import draw_bubble, draw_mascot, expression_for_tag

log = logging.getLogger("douyin_ai_blogger.renderer")

# 设计稿固定按 1080×1440 排版，输出时按配置尺寸缩放
DESIGN_W, DESIGN_H = 1080, 1440
SCALE = 2

PAPER = "#F7F1E4"
BG = PAPER
INK = "#2A2520"
MUTED = "#6A6053"
ACCENT = "#EE5A2A"
ACCENT_DARK = "#B63D12"
SOFT = "#FFE3CE"
CARD = "#FFFDF7"
LINE = "#D8CBB4"
WHITE = "#FFFFFF"
CREAM = "#FFF8ED"
RING = "#F3B79C"
YELLOW = "#FFE08A"
YELLOW_SOFT = "#FFF0BE"
NOTE_BLUE = "#DCEBF2"
NOTE_BLUE_DARK = "#2E617A"
NOTE_GREEN = "#DDEFDF"
NOTE_GREEN_DARK = "#2F6643"
NOTE_PINK = "#FFDCD1"
SHADOW = "#E6DAC4"
GRID_DOT = "#EADFCB"
TAPE = "#F4C96E"

TAG_COLORS: dict[str, tuple[str, str]] = {
    "正经讲": (NOTE_BLUE, NOTE_BLUE_DARK),
    "说人话": (YELLOW, INK),
    "上手试": (NOTE_GREEN, NOTE_GREEN_DARK),
    "翻车提醒": (NOTE_PINK, ACCENT_DARK),
    "划重点": (SOFT, ACCENT_DARK),
}
STYLE_TAGS = ("正经讲", "说人话", "上手试", "翻车提醒", "划重点")

FONT_CANDIDATES: dict[str, list[str]] = {
    "bold": [
        r"C:\Windows\Fonts\Noto Sans SC Bold (TrueType).otf",
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
    ],
    "medium": [
        r"C:\Windows\Fonts\Noto Sans SC Medium (TrueType).otf",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
    ],
    "regular": [
        r"C:\Windows\Fonts\Noto Sans SC (TrueType).otf",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
    ],
    "kai": [
        r"C:\Windows\Fonts\STKAITI.TTF",
        r"C:\Windows\Fonts\simkai.ttf",
        r"C:\Windows\Fonts\STFANGSO.TTF",
        r"C:\Windows\Fonts\msyh.ttc",
    ],
    "hand": [
        r"C:\Windows\Fonts\STXINGKA.TTF",
        r"C:\Windows\Fonts\STKAITI.TTF",
        r"C:\Windows\Fonts\simkai.ttf",
        r"C:\Windows\Fonts\msyh.ttc",
    ],
}

_FONT_PATHS: dict[str, str] = {}
EMOJI_RE = re.compile("[" + chr(0x1F000) + "-" + chr(0x1FAFF) + chr(0x2600) + "-" + chr(0x27BF) + chr(0xFE0F) + chr(0x200D) + "]")
NO_START = "，。！？；：、）】》”’!?,.;:)]}%"
NO_END = "（【《“‘([{"


def _font_path(weight: str) -> str:
    if weight in _FONT_PATHS:
        return _FONT_PATHS[weight]
    for candidate in FONT_CANDIDATES.get(weight, FONT_CANDIDATES["regular"]):
        if Path(candidate).exists():
            _FONT_PATHS[weight] = candidate
            return candidate
    raise FileNotFoundError(f"找不到可用的中文字体（{weight}），请检查 Windows 字体目录")


def _rgba(color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    color = color.lstrip("#")
    return (int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16), alpha)


def clean_text(text: Any) -> str:
    value = str(text if text is not None else "")
    value = value.replace("\r", "")
    value = EMOJI_RE.sub("", value)
    return value.strip()


def _tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9][A-Za-z0-9_@#%+\-./:']*|\s+|.", text)


def wrap_lines(text: str, font: ImageFont.FreeTypeFont, max_width_px: float) -> list[str]:
    lines: list[str] = []
    for para in str(text).split("\n"):
        tokens = _tokens(para)
        cur = ""
        for tok in tokens:
            if not cur:
                cur = tok.lstrip()
                continue
            candidate = cur + tok
            if font.getlength(candidate) <= max_width_px:
                cur = candidate
                continue
            if tok and tok[0] in NO_START:
                # 标点不放行首，允许轻微溢出
                lines.append((cur + tok).rstrip())
                cur = ""
            elif cur and cur[-1] in NO_END:
                lines.append(cur[:-1].rstrip())
                cur = cur[-1] + tok.lstrip()
            else:
                lines.append(cur.rstrip())
                cur = tok.lstrip()
        if cur.strip() or not lines:
            lines.append(cur.rstrip())
    if not lines:
        lines = [""]
    return lines


class Canvas:
    """逻辑坐标 1080×1440，内部按 SCALE 放大绘制再缩回，保证圆角和边缘平滑。"""

    def __init__(self, bg: str = PAPER, width: int = DESIGN_W, height: int = DESIGN_H, seed: int = 0,
                 textured: bool = True):
        self.width = width
        self.height = height
        self.s = SCALE
        self.img = Image.new("RGB", (width * SCALE, height * SCALE), bg)
        self.draw = ImageDraw.Draw(self.img)
        self._fonts: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
        if textured and bg == PAPER:
            self._paper_texture(seed)

    def _paper_texture(self, seed: int) -> None:
        s = self.s
        r = 1.35 * s
        for y in range(24, self.height, 36):
            for x in range(24, self.width, 36):
                self.draw.ellipse((x * s - r, y * s - r, x * s + r, y * s + r), fill=GRID_DOT)
        rng = random.Random(7 + seed)
        for _ in range(150):
            x = rng.uniform(0, self.width)
            y = rng.uniform(0, self.height)
            length = rng.uniform(8, 34)
            ang = rng.uniform(-0.35, 0.35)
            self.draw.line(
                [(x * s, y * s), ((x + length * math.cos(ang)) * s, (y + length * math.sin(ang)) * s)],
                fill="#F0E6D4",
                width=max(1, round(s)),
            )

    def font(self, weight: str, size: int) -> ImageFont.FreeTypeFont:
        key = (weight, size)
        if key not in self._fonts:
            self._fonts[key] = ImageFont.truetype(_font_path(weight), size * self.s)
        return self._fonts[key]

    # ---- 基础图形 ----
    def rr(self, box, radius: float = 0, fill=None, outline=None, width: float = 1):
        s = self.s
        x0, y0, x1, y1 = (round(v * s) for v in box)
        self.draw.rounded_rectangle(
            (x0, y0, x1, y1),
            radius=round(radius * s),
            fill=fill,
            outline=outline,
            width=max(1, round(width * s)) if outline else 0,
        )

    def ellipse(self, box, fill=None, outline=None, width: float = 1):
        s = self.s
        x0, y0, x1, y1 = (round(v * s) for v in box)
        self.draw.ellipse(
            (x0, y0, x1, y1),
            fill=fill,
            outline=outline,
            width=max(1, round(width * s)) if outline else 0,
        )

    def line(self, points, fill=INK, width: float = 2):
        s = self.s
        if len(points) == 4 and all(isinstance(v, (int, float)) for v in points):
            points = [(points[0], points[1]), (points[2], points[3])]
        self.draw.line([(round(x * s), round(y * s)) for x, y in points], fill=fill, width=max(1, round(width * s)))

    def _blank_layer(self) -> Image.Image:
        return Image.new("RGBA", self.img.size, (0, 0, 0, 0))

    def _paste(self, layer: Image.Image, angle: float = 0.0, center: tuple[float, float] | None = None) -> None:
        if angle and center:
            layer = layer.rotate(
                angle,
                resample=Image.Resampling.BICUBIC,
                center=(center[0] * self.s, center[1] * self.s),
            )
        self.img.paste(layer, (0, 0), layer)
        self.draw = ImageDraw.Draw(self.img)

    def _rr_path(self, x0: float, y0: float, x1: float, y1: float, radius: float, step: float = 18.0) -> list[tuple[float, float]]:
        r = min(radius, (x1 - x0) / 2, (y1 - y0) / 2)
        pts: list[tuple[float, float]] = []

        def add_line(ax, ay, bx, by):
            n = max(1, int(math.hypot(bx - ax, by - ay) / step))
            for i in range(n):
                pts.append((ax + (bx - ax) * i / n, ay + (by - ay) * i / n))

        def add_arc(cx, cy, a0, a1):
            n = max(3, int(r * math.radians(abs(a1 - a0)) / step))
            for i in range(n + 1):
                a = math.radians(a0 + (a1 - a0) * i / n)
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))

        add_line(x0 + r, y0, x1 - r, y0)
        add_arc(x1 - r, y0 + r, -90, 0)
        add_line(x1, y0 + r, x1, y1 - r)
        add_arc(x1 - r, y1 - r, 0, 90)
        add_line(x1 - r, y1, x0 + r, y1)
        add_arc(x0 + r, y1 - r, 90, 180)
        add_line(x0, y1 - r, x0, y0 + r)
        add_arc(x0 + r, y0 + r, 180, 270)
        return pts

    def _jitter_path(self, pts: list[tuple[float, float]], rng: random.Random, amount: float) -> list[tuple[int, int]]:
        s = self.s
        jittered = [
            (round((x + rng.uniform(-amount, amount)) * s), round((y + rng.uniform(-amount, amount)) * s))
            for x, y in pts
        ]
        jittered.append(jittered[0])
        return jittered

    def sketch_rr(self, box, radius: float = 24, fill: str | None = CARD, outline: str | None = LINE,
                  width: float = 2.2, angle: float = 0.0, seed: int = 0,
                  shadow: tuple[float, float] | None = (4, 6), shadow_color: str = SHADOW,
                  fill_alpha: int = 255) -> None:
        """手绘感的圆角矩形：轻微抖动描边 + 纸张投影，可整体小角度倾斜。"""
        x0, y0, x1, y1 = box
        layer = self._blank_layer()
        ld = ImageDraw.Draw(layer)
        s = self.s
        if shadow:
            sx, sy = shadow
            ld.rounded_rectangle(
                (round((x0 + sx) * s), round((y0 + sy) * s), round((x1 + sx) * s), round((y1 + sy) * s)),
                radius=round(radius * s),
                fill=_rgba(shadow_color, 255),
            )
        if fill:
            ld.rounded_rectangle(
                (round(x0 * s), round(y0 * s), round(x1 * s), round(y1 * s)),
                radius=round(radius * s),
                fill=_rgba(fill, fill_alpha),
            )
        if outline:
            rng = random.Random(seed)
            path = self._rr_path(x0, y0, x1, y1, radius)
            for jitter, stroke in ((1.4, width), (2.5, max(1.0, width * 0.5))):
                ld.line(self._jitter_path(path, rng, jitter), fill=_rgba(outline), width=max(1, round(stroke * s)), joint="curve")
        self._paste(layer, angle, ((x0 + x1) / 2, (y0 + y1) / 2))

    def sketch_ellipse(self, box, fill: str | None = None, outline: str | None = INK, width: float = 3.0,
                       angle: float = 0.0, seed: int = 0) -> None:
        x0, y0, x1, y1 = box
        layer = self._blank_layer()
        ld = ImageDraw.Draw(layer)
        s = self.s
        if fill:
            ld.ellipse((round(x0 * s), round(y0 * s), round(x1 * s), round(y1 * s)), fill=_rgba(fill))
        if outline:
            rng = random.Random(seed)
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            rx, ry = (x1 - x0) / 2, (y1 - y0) / 2
            for jitter, stroke in ((0.035, width), (0.06, max(1.0, width * 0.5))):
                pts = []
                for i in range(44):
                    a = 2 * math.pi * i / 44
                    f = 1 + rng.uniform(-jitter, jitter)
                    pts.append((round((cx + rx * math.cos(a) * f) * s), round((cy + ry * math.sin(a) * f) * s)))
                pts.append(pts[0])
                ld.line(pts, fill=_rgba(outline), width=max(1, round(stroke * s)), joint="curve")
        self._paste(layer, angle, ((x0 + x1) / 2, (y0 + y1) / 2))

    def tape(self, cx: float, cy: float, w: float = 120, h: float = 30, angle: float = -4,
             color: str = TAPE, alpha: int = 205) -> None:
        layer = self._blank_layer()
        ld = ImageDraw.Draw(layer)
        s = self.s
        rng = random.Random(int(cx + cy) + 3)
        x0, x1 = cx - w / 2, cx + w / 2
        y0, y1 = cy - h / 2, cy + h / 2
        pts = [
            (x0 + rng.uniform(0, 5), y0 + rng.uniform(-1, 1)),
            (x1 - rng.uniform(0, 5), y0 + rng.uniform(-1, 1)),
            (x1 + rng.uniform(-2, 2), y1 + rng.uniform(-1, 1)),
            (x0 + rng.uniform(-2, 2), y1 + rng.uniform(-1, 1)),
        ]
        ld.polygon([(round(x * s), round(y * s)) for x, y in pts], fill=_rgba(color, alpha))
        ld.line(
            [(round((x0 + w * 0.28) * s), round(y0 * s)), (round((x0 + w * 0.22) * s), round(y1 * s))],
            fill=_rgba("#D6AA5B", 150),
            width=max(1, round(1.2 * s)),
        )
        self._paste(layer, angle, (cx, cy))

    def marker(self, box, color: str = YELLOW, alpha: int = 150, angle: float = -0.9, seed: int = 0) -> None:
        x0, y0, x1, y1 = box
        layer = self._blank_layer()
        ld = ImageDraw.Draw(layer)
        s = self.s
        rng = random.Random(seed + 17)
        pts = [
            (x0, y0 + rng.uniform(-2, 2)),
            (x1 + 4, y0 + rng.uniform(-3, 1)),
            (x1 + 8, y1 + rng.uniform(-1, 3)),
            (x0 - 5, y1 + rng.uniform(-1, 2)),
        ]
        ld.polygon([(round(x * s), round(y * s)) for x, y in pts], fill=_rgba(color, alpha))
        # 再叠一道更淡的笔触，像马克笔的来回涂抹
        pts2 = [
            (x0 + 10, y0 + (y1 - y0) * 0.45),
            (x1 - 14, y0 + (y1 - y0) * 0.4),
            (x1 - 8, y1 + 2),
            (x0 + 18, y1),
        ]
        ld.polygon([(round(x * s), round(y * s)) for x, y in pts2], fill=_rgba(color, max(20, alpha - 70)))
        self._paste(layer, angle, ((x0 + x1) / 2, (y0 + y1) / 2))

    def wavy_line(self, x0: float, y0: float, x1: float, y1: float, color: str = ACCENT, width: float = 3.2,
                  amp: float = 2.4, waves: float = 4, seed: int = 0) -> None:
        s = self.s
        rng = random.Random(seed + 5)
        n = max(20, int(abs(x1 - x0) / 7))
        pts = []
        for i in range(n + 1):
            t = i / n
            x = x0 + (x1 - x0) * t
            y = y0 + (y1 - y0) * t + math.sin(t * math.pi * 2 * waves) * amp + rng.uniform(-0.5, 0.5)
            pts.append((round(x * s), round(y * s)))
        self.draw.line(pts, fill=color, width=max(1, round(width * s)), joint="curve")

    def dashed_line(self, x0: float, y0: float, x1: float, y1: float, color: str = LINE, width: float = 2.0,
                    dash: float = 12, gap: float = 9) -> None:
        s = self.s
        length = math.hypot(x1 - x0, y1 - y0)
        if length <= 0:
            return
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        pos = 0.0
        while pos < length:
            end = min(pos + dash, length)
            self.draw.line(
                [(round((x0 + ux * pos) * s), round((y0 + uy * pos) * s)),
                 (round((x0 + ux * end) * s), round((y0 + uy * end) * s))],
                fill=color,
                width=max(1, round(width * s)),
            )
            pos += dash + gap

    def sparkle(self, cx: float, cy: float, r: float, color: str = ACCENT, angle: float = 0.0) -> None:
        s = self.s
        pts = []
        for i in range(8):
            ang = math.radians(angle - 90 + i * 45)
            rad = r if i % 2 == 0 else r * 0.32
            pts.append(((cx + rad * math.cos(ang)) * s, (cy + rad * math.sin(ang)) * s))
        self.draw.polygon(pts, fill=color)

    def plus_doodle(self, cx: float, cy: float, size: float = 9, color: str = LINE, width: float = 2.0) -> None:
        self.line((cx - size, cy, cx + size, cy), fill=color, width=width)
        self.line((cx, cy - size, cx, cy + size), fill=color, width=width)

    def bezier_arrow(self, p0, p1, p2, p3, color: str = ACCENT, width: float = 3.4, head: float = 16,
                     seed: int = 0) -> None:
        s = self.s
        rng = random.Random(seed + 23)
        pts = []
        for i in range(29):
            t = i / 28
            x = (1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * p1[0] + 3 * (1 - t) * t ** 2 * p2[0] + t ** 3 * p3[0]
            y = (1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * p1[1] + 3 * (1 - t) * t ** 2 * p2[1] + t ** 3 * p3[1]
            pts.append((round((x + rng.uniform(-0.5, 0.5)) * s), round((y + rng.uniform(-0.5, 0.5)) * s)))
        self.draw.line(pts, fill=color, width=max(1, round(width * s)), joint="curve")
        ang = math.atan2(p3[1] - p2[1], p3[0] - p2[0])
        for delta in (2.55, -2.55):
            ex = p3[0] + head * math.cos(ang + delta)
            ey = p3[1] + head * math.sin(ang + delta)
            self.draw.line([(round(p3[0] * s), round(p3[1] * s)), (round(ex * s), round(ey * s))],
                           fill=color, width=max(1, round(width * s)), joint="curve")

    # ---- 文字 ----
    def text(self, xy, text: str, weight: str = "regular", size: int = 40, fill: str = INK, anchor: str = "lt"):
        s = self.s
        self.draw.text(
            (round(xy[0] * s), round(xy[1] * s)),
            clean_text(text),
            font=self.font(weight, size),
            fill=fill,
            anchor=anchor,
        )

    def text_w(self, text: str, weight: str, size: int) -> float:
        return self.font(weight, size).getlength(clean_text(text)) / self.s

    def wrap(self, text: str, weight: str, size: int, max_width: float) -> list[str]:
        return wrap_lines(clean_text(text), self.font(weight, size), max_width * self.s)

    def finish(self, out_w: int | None = None, out_h: int | None = None) -> Image.Image:
        return self.img.resize((out_w or self.width, out_h or self.height), Image.Resampling.LANCZOS)


# ---------------------------------------------------------------------------
# 通用组件
# ---------------------------------------------------------------------------

def draw_header(c: Canvas, cfg: dict[str, Any], date_str: str, dark: bool = False) -> None:
    brand = cfg["brand"]
    name = brand["name"]
    size = 26
    h = 50
    x = 72
    y = 56
    tw = c.text_w(name, "bold", size)
    w = tw + 44
    c.tape(x + w * 0.55, y + 2, 46, 18, angle=-7, color="#F3CE85", alpha=190)
    c.sketch_rr((x, y, x + w, y + h), radius=16, fill=ACCENT, outline=ACCENT_DARK, width=1.7,
                angle=-1.3, seed=11, shadow=(2, 3))
    c.text((x + 22, y + h / 2), name, "bold", size, WHITE, "lm")
    date_text = date_str.replace("-", ".")
    dw = c.text_w(date_text, "kai", 28)
    c.text((1008, y + h / 2), date_text, "kai", 28, MUTED, "rm")
    c.wavy_line(1008 - dw - 2, y + h / 2 + 22, 1004, y + h / 2 + 22, color=LINE, width=2.0, amp=1.4, waves=2.5, seed=5)


def draw_footer(c: Canvas, cfg: dict[str, Any], page_no: int, total: int, dark: bool = False) -> None:
    brand = cfg["brand"]
    color = MUTED if not dark else CREAM
    c.dashed_line(72, 1300, 1008, 1300, color=LINE if not dark else RING, width=2.2, dash=10, gap=7)
    c.text((72, 1320), f"{brand['name']} · {brand['tagline']}", "kai", 26, color, "lt")
    c.text((1008, 1320), f"{page_no}/{total}", "kai", 28, color, "rt")


def draw_label(c: Canvas, x: float, y: float, text: str, size: int = 24, fg: str = WHITE, bg: str = ACCENT,
               pad_x: float = 16, height: float | None = None, angle: float = -1.5, seed: int = 21,
               font: str = "bold", outline: str | None = None) -> tuple[float, float]:
    h = height or round(size * 1.85)
    tw = c.text_w(text, font, size)
    c.sketch_rr((x, y, x + tw + pad_x * 2, y + h), radius=11, fill=bg, outline=outline or bg,
                width=1.6, angle=angle, seed=seed, shadow=(2, 3))
    c.text((x + pad_x, y + h / 2), text, font, size, fg, "lm")
    return x + tw + pad_x * 2, h


def _marginal_doodles(c: Canvas, seq: int) -> None:
    c.sparkle(1042, 360 + (seq % 3) * 140, 11, YELLOW, angle=12)
    c.sparkle(38, 760 + (seq % 2) * 180, 8, ACCENT, angle=-8)
    c.plus_doodle(1040, 980, 8, LINE, 2.0)
    c.plus_doodle(40, 420, 7, LINE, 2.0)


# ---------------------------------------------------------------------------
# 封面
# ---------------------------------------------------------------------------

def render_cover(cfg: dict[str, Any], content: dict[str, Any], card: dict[str, Any], date_str: str,
                 page_no: int, total: int) -> Image.Image:
    c = Canvas(PAPER, seed=101)

    # 背景：手绘水印 + 小涂鸦
    watermark = "AI" if content.get("track", "ai") != "life" else "课"
    c.text((1008, 118), watermark, "bold", 300, "#EFE3CF", "rt")
    c.sparkle(962, 322, 22, ACCENT, angle=8)
    c.sparkle(1002, 378, 12, YELLOW, angle=-10)
    c.plus_doodle(1024, 468, 9, LINE, 2.2)

    draw_header(c, cfg, date_str)

    category = clean_text(content.get("category", ""))
    eyebrow = f"今日主题 · {category}" if category else "今日主题"
    ew = c.text_w(eyebrow, "kai", 40)
    c.marker((58, 214, 96 + ew + 24, 272), color=YELLOW, alpha=160, angle=-1.0, seed=3)
    c.sparkle(76, 232, 10, ACCENT)
    c.text((102, 242), eyebrow, "kai", 40, ACCENT_DARK, "lm")

    # 标题（最多 3 行，自动缩小）
    explicit = [ln.strip() for ln in clean_text(card.get("title", "")).replace("\\n", "\n").split("\n") if ln.strip()]
    if not explicit:
        explicit = [clean_text(content.get("topic_title", "每日一课"))]
    size = 116
    lines: list[str] = []
    while size >= 72:
        lines = []
        for seg in explicit:
            lines.extend(c.wrap(seg, "bold", size, 900))
        if len(lines) <= 3:
            break
        size -= 8
    # 模型已经分好两行时，优先稍微缩小字号让每行完整放下，避免把最后一个字挤成孤零零的一行
    if len(explicit) >= 2 and len(lines) > len(explicit):
        fit_size = 116
        while fit_size >= 72 and any(c.text_w(seg, "bold", fit_size) > 900 for seg in explicit):
            fit_size -= 4
        if fit_size >= 72:
            size = fit_size
            lines = explicit[:3]
    lines = lines[:3]
    line_h = round(size * 1.30)
    title_y = 330 if len(lines) <= 2 else 300

    last = lines[-1]
    last_w = c.text_w(last, "bold", size)
    last_top = title_y + (len(lines) - 1) * line_h
    c.marker((58, last_top + round(size * 0.54), 84 + last_w + 18, last_top + round(size * 1.12)),
             color=YELLOW, alpha=155, angle=-1.1, seed=9)
    for i, line in enumerate(lines):
        c.text((72, title_y + i * line_h), line, "bold", size, INK, "lt")
    title_bottom = title_y + len(lines) * line_h
    c.wavy_line(74, title_bottom - 8, min(900, 74 + max(260, last_w * 0.8)), title_bottom - 8,
                color=ACCENT, width=4.2, amp=3.0, waves=5, seed=15)

    # 副标题（楷体像手写笔记）
    sub_size = 48
    sub_lines = c.wrap(card.get("subtitle", ""), "kai", sub_size, 820)
    if len(sub_lines) > 2:
        sub_size = 42
        sub_lines = c.wrap(card.get("subtitle", ""), "kai", sub_size, 840)
    sub_lines = sub_lines[:2]
    sub_lh = round(sub_size * 1.40)
    sub_y = title_bottom + 20
    for i, line in enumerate(sub_lines):
        c.text((72, sub_y + i * sub_lh), line, "kai", sub_size, MUTED, "lt")
    sub_bottom = sub_y + len(sub_lines) * sub_lh

    # 底部“本期看点”便签卡
    py0, py1 = 1012, 1272
    # 固定人物「小课」：站在看点卡右侧，指着本期看点；版面太满时只露头
    track = content.get("track", "ai")
    bubble_text = {
        "ai": "小课：今天学一招",
        "industry": "小课：这事跟咱有关",
        "life": "小课：生活小提醒",
    }.get(track, "小课：今天学一招")
    gap = py0 - sub_bottom
    if gap >= 150:
        mh = min(252, gap - 12)
        k = mh / 270
        mw = 220 * k
        mx = 790 - mw
        mtop = py0 - 10 - mh
        draw_bubble(c, mx - 10, mtop + 34, bubble_text, size=28, seed=121)
        draw_mascot(c, mx, mtop, scale=k, pose="point", expression="smile" if track != "ai" else "idea",
                    seed=101)
    else:
        k = 0.62
        draw_mascot(c, 360, py0 - 108, scale=k, pose="peek", expression="smile", seed=101)
    c.tape(540, py0 + 2, 150, 34, angle=-2.5, color="#F4C96E", alpha=205)
    c.sketch_rr((72, py0, 1008, py1), radius=28, fill=CARD, outline=LINE, width=2.6,
                angle=-0.6, seed=7, shadow=(6, 8))
    # 从副标题指向看点卡的小箭头
    arrow_top = min(sub_bottom + 18, py0 - 120)
    c.bezier_arrow((78, arrow_top), (34, arrow_top + 40), (86, py0 - 52), (94, py0 - 16),
                   color=ACCENT, width=3.4, head=15, seed=21)

    c.text((104, py0 + 26), "本期看点", "hand", 42, ACCENT_DARK, "lt")
    c.wavy_line(104, py0 + 76, 260, py0 + 76, color=ACCENT, width=3.0, amp=2.2, waves=3, seed=17)
    points = [clean_text(p) for p in card.get("points", []) if clean_text(p)][:3]
    for i, point in enumerate(points):
        row_y = py0 + 104 + i * 52
        c.sketch_ellipse((104, row_y - 2, 140, row_y + 34), fill=CREAM, outline=ACCENT,
                         width=2.4, seed=30 + i)
        c.text((122, row_y + 16), str(i + 1), "hand", 28, ACCENT_DARK, "mm")
        c.text((158, row_y + 1), point, "medium", 33, INK, "lt")
        if i < len(points) - 1:
            c.dashed_line(158, row_y + 46, 968, row_y + 46, color="#EDE2CF", width=1.6, dash=6, gap=7)

    # 右上角手写便签
    sticker = clean_text(card.get("sticker", "")) or "照做就行"
    sw = c.text_w(sticker, "kai", 30) + 34
    sx = 1004 - sw
    sy = py0 - 30
    c.sketch_rr((sx, sy, sx + sw, sy + 50), radius=10, fill=YELLOW, outline="#D6A33A",
                width=2.0, angle=4.5, seed=13, shadow=(3, 4))
    c.text((sx + 17, sy + 24), sticker, "kai", 30, INK, "lm")
    c.tape(sx + sw * 0.55, sy + 3, 42, 16, angle=-8, color="#F6D58B", alpha=190)

    draw_footer(c, cfg, page_no, total)
    return c.finish()


# ---------------------------------------------------------------------------
# 内容卡
# ---------------------------------------------------------------------------

def render_content(cfg: dict[str, Any], content: dict[str, Any], card: dict[str, Any], date_str: str,
                   page_no: int, total: int, seq: int) -> Image.Image:
    c = Canvas(PAPER, seed=200 + seq)
    draw_header(c, cfg, date_str)
    _marginal_doodles(c, seq)

    # 右上角手绘序号圈
    c.sparkle(902, 158, 12, YELLOW, angle=10)
    c.sketch_ellipse((934, 144, 1010, 220), fill=SOFT, outline=ACCENT, width=2.6, seed=seq * 13 + 1)
    c.text((972, 182), f"{seq:02d}", "hand", 40, ACCENT_DARK, "mm")

    c.text((96, 164), f"要点 {seq:02d}", "kai", 36, ACCENT_DARK, "lt")
    c.wavy_line(96, 210, 238, 210, color=ACCENT, width=2.8, amp=2.0, waves=3, seed=seq)

    heading = clean_text(card.get("heading", ""))
    h_size = 64
    h_lines: list[str] = []
    while h_size >= 46:
        h_lines = c.wrap(heading, "bold", h_size, 760)
        if len(h_lines) <= 2:
            break
        h_size -= 6
    h_lines = h_lines[:3]
    h_lh = round(h_size * 1.32)
    heading_y = 224
    for i, line in enumerate(h_lines):
        if i == len(h_lines) - 1:
            lw = c.text_w(line, "bold", h_size)
            ly = heading_y + i * h_lh
            c.marker((60, ly + round(h_size * 0.55), 86 + lw + 14, ly + round(h_size * 1.12)),
                     color=YELLOW, alpha=145, angle=-0.8, seed=seq * 3 + 2)
        c.text((72, heading_y + i * h_lh), line, "bold", h_size, INK, "lt")
    heading_bottom = heading_y + len(h_lines) * h_lh
    bar_y = heading_bottom + 12
    c.wavy_line(72, bar_y + 4, 192, bar_y + 4, color=ACCENT, width=5.0, amp=2.6, waves=2, seed=seq + 1)

    # 语气贴纸 + 手写批注
    tag = clean_text(card.get("tag", "")) or STYLE_TAGS[(seq - 1) % 4]
    tag_fill, tag_dark = TAG_COLORS.get(tag, (SOFT, ACCENT_DARK))
    meta_y = bar_y + 22
    tag_h = 44
    tag_w = c.text_w(tag, "kai", 30) + 38
    c.sketch_rr((88, meta_y, 88 + tag_w, meta_y + tag_h), radius=12, fill=tag_fill, outline=tag_dark,
                width=1.9, angle=-1.8, seed=seq * 7 + 2, shadow=(2, 3))
    c.text((88 + 19, meta_y + tag_h / 2), tag, "kai", 30, tag_dark, "lm")
    note = clean_text(card.get("note", ""))
    if note:
        c.sparkle(88 + tag_w + 22, meta_y + 22, 8, ACCENT, angle=12)
        c.text((88 + tag_w + 36, meta_y + tag_h / 2), note, "kai", 30, MUTED, "lm")
    # 小课的头肩像放在标题右侧，用表情呼应本页语气
    m_scale = 0.62
    draw_mascot(c, 1008 - 220 * m_scale, 224, scale=m_scale, pose="bust",
                expression=expression_for_tag(tag, seq), bust=True, seed=seq * 31)
    bullets_top = meta_y + tag_h + 26
    bottom_limit = 1276

    bullets = [clean_text(b) for b in card.get("bullets", []) if clean_text(b)]
    example = clean_text(card.get("example", ""))

    def bullet_metrics(b_size: int, pad_y: int, gap: int):
        line_h = round(b_size * 1.42)
        items = []
        for b in bullets:
            lines = c.wrap(b, "medium", b_size, 852)
            items.append((lines, len(lines) * line_h + pad_y * 2, line_h))
        total_h = sum(h for _, h, _ in items) + gap * max(0, len(items) - 1)
        return items, total_h

    def example_metrics(ex_size: int):
        lines = c.wrap(example, "medium", ex_size, 880)
        line_h = round(ex_size * 1.45)
        height = 26 + 40 + 14 + len(lines) * line_h + 26
        return lines, height, line_h

    chosen = None
    for b_size in (42, 40, 38, 36, 34, 32, 30):
        pad_y = 24 if b_size >= 36 else 20
        gap = 16 if b_size >= 36 else 12
        items, bullet_total = bullet_metrics(b_size, pad_y, gap)
        if example:
            for ex_size in (34, 32, 30, 28):
                ex_lines, ex_height, ex_lh = example_metrics(ex_size)
                if bullets_top + bullet_total + 24 + ex_height <= bottom_limit:
                    chosen = (b_size, pad_y, gap, items, example, ex_size, ex_lines, ex_height, ex_lh)
                    break
        elif bullets_top + bullet_total <= bottom_limit:
            chosen = (b_size, pad_y, gap, items, "", 0, [], 0, 0)
        if chosen:
            break

    if chosen is None:
        b_size, pad_y, gap = 28, 16, 10
        items, _ = bullet_metrics(b_size, pad_y, gap)
        if example:
            ex_size = 26
            ex_lines, ex_height, ex_lh = example_metrics(ex_size)
        else:
            ex_size, ex_lines, ex_height, ex_lh = 0, [], 0, 0
        chosen = (b_size, pad_y, gap, items, example, ex_size, ex_lines, ex_height, ex_lh)

    b_size, pad_y, gap, items, example, ex_size, ex_lines, ex_height, ex_lh = chosen

    total_h = sum(h for _, h, _ in items) + gap * max(0, len(items) - 1)
    if example:
        total_h += 24 + ex_height
    slack = max(0, bottom_limit - bullets_top - total_h)
    y = bullets_top + min(64, slack // 4)

    for idx, (lines, height, line_h) in enumerate(items):
        angle = -0.55 if idx % 2 == 0 else 0.55
        c.sketch_rr((72, y, 1008, y + height), radius=24, fill=CARD, outline=LINE, width=2.2,
                    angle=angle, seed=300 + seq * 17 + idx, shadow=(4, 6))
        dot_cy = y + pad_y + line_h * 0.55
        c.ellipse((97, dot_cy - 8, 115, dot_cy + 8), fill=YELLOW)
        c.ellipse((100, dot_cy - 6, 113, dot_cy + 7), fill=ACCENT)
        c.ellipse((104, dot_cy - 8, 116, dot_cy + 5), fill=ACCENT)
        for li, line in enumerate(lines):
            c.text((130, y + pad_y + li * line_h), line, "medium", b_size, INK, "lt")
        y += height + gap

    if example:
        y += 24 - gap
        x0, x1 = 72, 1008
        box_y0, box_y1 = y, y + ex_height
        c.tape((x0 + x1) / 2 - 250, box_y0 + 2, 112, 26, angle=-5, color="#F3C56A", alpha=200)
        c.sketch_rr((x0, box_y0, x1, box_y1), radius=24, fill=YELLOW_SOFT, outline="#E2BF62",
                    width=2.3, angle=0.6, seed=seq * 3 + 1, shadow=(4, 6))
        lw = c.text_w("照着做", "hand", 30)
        lx, ly = 98, box_y0 + 25
        c.sketch_rr((lx, ly, lx + lw + 28, ly + 40), radius=10, fill=ACCENT, outline=ACCENT_DARK,
                    width=1.5, angle=-1.5, seed=seq * 11, shadow=(2, 2))
        c.text((lx + 14, ly + 20), "照着做", "hand", 30, WHITE, "lm")
        for li, line in enumerate(ex_lines):
            c.text((98, box_y0 + 26 + 40 + 14 + li * ex_lh), line, "medium", ex_size, INK, "lt")

    # 少量边角手绘点缀
    c.sparkle(1042, heading_y + 130, 9, YELLOW, angle=15)
    c.plus_doodle(40, 1120, 7, LINE, 2.0)

    draw_footer(c, cfg, page_no, total)
    return c.finish()


# ---------------------------------------------------------------------------
# 结尾卡
# ---------------------------------------------------------------------------

def render_ending(cfg: dict[str, Any], content: dict[str, Any], card: dict[str, Any], date_str: str,
                  page_no: int, total: int) -> Image.Image:
    c = Canvas(PAPER, seed=500)
    # 手绘大圆环与星星
    c.sketch_ellipse((960, 120, 1420, 580), outline=RING, width=5.0, seed=41)
    c.sparkle(990, 196, 24, ACCENT, angle=8)
    c.sparkle(930, 246, 13, YELLOW, angle=-12)
    c.plus_doodle(1028, 620, 9, LINE, 2.2)

    draw_header(c, cfg, date_str)

    heading = clean_text(card.get("heading", "今天就试一下"))
    h_size = 96
    h_lines = c.wrap(heading, "bold", h_size, 780)
    if len(h_lines) > 2:
        h_size = 78
        h_lines = c.wrap(heading, "bold", h_size, 780)
    h_lines = h_lines[:2]
    h_lh = round(h_size * 1.30)
    y = 250
    for i, line in enumerate(h_lines):
        if i == len(h_lines) - 1:
            lw = c.text_w(line, "bold", h_size)
            ly = y + i * h_lh
            c.marker((58, ly + round(h_size * 0.56), 86 + lw + 16, ly + round(h_size * 1.12)),
                     color=YELLOW, alpha=160, angle=-1.0, seed=502)
        c.text((72, y + i * h_lh), line, "bold", h_size, INK, "lt")
    y += len(h_lines) * h_lh + 26

    summary = clean_text(card.get("summary", ""))
    s_size = 46
    s_lines = c.wrap(summary, "kai", s_size, 900)
    while len(s_lines) > 1 and s_size > 36:
        s_size -= 2
        s_lines = c.wrap(summary, "kai", s_size, 900)
    if len(s_lines) > 2:
        s_size = 44
        s_lines = c.wrap(summary, "kai", s_size, 900)[:2]
    s_lh = round(s_size * 1.42)
    for i, line in enumerate(s_lines):
        c.text((72, y + i * s_lh), line, "kai", s_size, MUTED, "lt")
    y += len(s_lines) * s_lh + 42

    # 评论区问题卡
    question = clean_text(card.get("question", ""))
    q_size = 44
    q_lines = c.wrap(question, "bold", q_size, 800)[:2]
    q_lh = round(q_size * 1.40)
    q_h = 34 + 40 + 12 + len(q_lines) * q_lh + 34
    c.tape(240, y + 2, 120, 28, angle=-4, color="#F3C56A", alpha=200)
    c.sketch_rr((72, y, 1008, y + q_h), radius=28, fill=CREAM, outline=LINE, width=2.4,
                angle=0.7, seed=43, shadow=(6, 8))
    c.text((108, y + 32), "评论区聊聊", "kai", 34, ACCENT_DARK, "lt")
    c.wavy_line(108, y + 74, 256, y + 74, color=ACCENT, width=2.8, amp=2.2, waves=3, seed=44)
    for i, line in enumerate(q_lines):
        c.text((108, y + 32 + 40 + 12 + i * q_lh), line, "bold", q_size, INK, "lt")
    y += q_h + 40

    # 行动按钮：像贴在笔记本上的黑色手绘便签
    cta = clean_text(card.get("cta", ""))
    cta_size = 38
    while cta_size > 28 and c.text_w(cta, "bold", cta_size) > 800:
        cta_size -= 2
    cta_lines = c.wrap(cta, "bold", cta_size, 850)[:2]
    btn_h = 104 if len(cta_lines) == 1 else 140
    btn_y = max(y, 1120 - btn_h)
    # 小课在问题卡和行动按钮之间的空白处挥手；空间不够时缩小到右上角陪看
    gap = btn_y - y
    if gap >= 150:
        mh = min(228, gap - 14)
        k = mh / 270
        mx = 870 - 110 * k
        mtop = btn_y - 12 - mh
        if gap >= 190:
            draw_bubble(c, mx - 8, mtop + 28, "小课：评论区见", size=28, seed=503)
        draw_mascot(c, mx, mtop, scale=k, pose="wave", expression="smile", seed=503)
    else:
        k = 0.58
        draw_mascot(c, 1008 - 220 * k, 218, scale=k, pose="bust", expression="wink",
                    bust=True, seed=503)
    c.tape(540, btn_y - 2, 124, 24, angle=3, color="#F3C56A", alpha=200)
    c.sketch_rr((72, btn_y, 1008, btn_y + btn_h), radius=min(34, btn_h / 2), fill=INK, outline=INK,
                width=2.2, angle=-0.7, seed=45, shadow=(5, 7), shadow_color="#E0D3BC")
    cta_lh = round(cta_size * 1.30)
    text_start = btn_y + (btn_h - len(cta_lines) * cta_lh) / 2
    for i, line in enumerate(cta_lines):
        c.text((540, text_start + i * cta_lh), line, "bold", cta_size, CREAM, "mt")
    c.sparkle(134, btn_y + 28, 11, YELLOW, angle=14)
    c.sparkle(944, btn_y + btn_h - 26, 9, YELLOW, angle=-10)

    c.text((540, 1254), "AI 输出可能有误 · 重要事项请核实", "kai", 26, MUTED, "mt")

    draw_footer(c, cfg, page_no, total)
    return c.finish()


# ---------------------------------------------------------------------------
# 批量渲染 & 预览页
# ---------------------------------------------------------------------------

def render_all(cfg: dict[str, Any], content: dict[str, Any], date_str: str, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.png"):
        try:
            old.unlink()
        except OSError:
            pass
    cards = content.get("cards", [])
    total = len(cards)
    out_w = int(cfg["content"].get("image_width", DESIGN_W))
    out_h = int(cfg["content"].get("image_height", DESIGN_H))
    paths: list[Path] = []
    seq = 0
    for i, card in enumerate(cards):
        ctype = card.get("type")
        if ctype == "cover":
            img = render_cover(cfg, content, card, date_str, i + 1, total)
        elif ctype == "content":
            seq += 1
            img = render_content(cfg, content, card, date_str, i + 1, total, seq)
        elif ctype == "ending":
            img = render_ending(cfg, content, card, date_str, i + 1, total)
        else:
            continue
        if (out_w, out_h) != (DESIGN_W, DESIGN_H):
            img = img.resize((out_w, out_h), Image.Resampling.LANCZOS)
        path = out_dir / f"{i + 1:02d}_{ctype}.png"
        img.save(path, "PNG", optimize=True)
        paths.append(path)
    write_preview(content, paths, out_dir, cfg)
    return paths


def write_preview(content: dict[str, Any], image_paths: list[Path], out_dir: Path, cfg: dict[str, Any]) -> Path:
    title = html.escape(content.get("title", ""))
    caption = html.escape(content.get("caption", ""))
    tags = html.escape(" ".join(content.get("hashtags", [])))
    category = html.escape(content.get("category", ""))
    generator = html.escape(content.get("generator", ""))
    gen_label = "DeepSeek 生成" if generator == "deepseek" else "备用模板"
    imgs = "\n".join(f'<img src="{html.escape(p.name)}" alt="{html.escape(p.stem)}">' for p in image_paths)
    page = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · {html.escape(cfg['brand']['name'])}</title>
<style>
  :root {{ color-scheme: dark; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: #17160f; color: #f5efe3; font-family: "Microsoft YaHei", "PingFang SC", sans-serif; }}
  .wrap {{ max-width: 560px; margin: 0 auto; padding: 24px 16px 60px; }}
  h1 {{ font-size: 22px; line-height: 1.5; margin: 8px 0; }}
  .meta {{ color: #b9b09f; font-size: 13px; margin-bottom: 20px; }}
  .pill {{ display: inline-block; background: #ff5b2e; color: #fff; border-radius: 999px; padding: 4px 12px; font-size: 12px; margin-right: 8px; }}
  img {{ width: 100%; display: block; border-radius: 12px; margin: 14px 0; background: #f7f1e4; }}
  .caption {{ background: #26241b; border: 1px solid #3a372a; border-radius: 14px; padding: 18px; margin-top: 24px; line-height: 1.8; font-size: 15px; white-space: pre-wrap; }}
  .tags {{ color: #ff9a76; margin-top: 12px; line-height: 1.9; font-size: 14px; }}
  .hint {{ color: #b9b09f; font-size: 13px; margin-top: 18px; line-height: 1.8; }}
</style>
</head>
<body>
<div class="wrap">
  <div><span class="pill">{html.escape(cfg['brand']['name'])}</span><span class="meta">{category} · {gen_label}</span></div>
  <h1>{title}</h1>
  {imgs}
  <div class="caption">{caption}<div class="tags">{tags}</div></div>
  <div class="hint">发布文案会由 Agent 自动填入抖音发布页；scheduled 模式在设定时间自动发布前，请先核对预览图和文案。</div>
</div>
</body>
</html>
"""
    path = out_dir / "preview.html"
    path.write_text(page, encoding="utf-8")
    return path
