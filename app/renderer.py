"""用 Pillow 把每日文案渲染成 3:4 图文卡片（1080×1440）。"""
from __future__ import annotations

import html
import logging
import re
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

log = logging.getLogger("douyin_ai_blogger.renderer")

# 设计稿固定按 1080×1440 排版，输出时按配置尺寸缩放
DESIGN_W, DESIGN_H = 1080, 1440
SCALE = 2

BG = "#F5EFE3"
INK = "#1C1B1A"
MUTED = "#6E675C"
ACCENT = "#FF5B2E"
ACCENT_DARK = "#C93F16"
SOFT = "#FFE1D2"
CARD = "#FFFCF6"
LINE = "#E3D8C4"
WHITE = "#FFFFFF"
CREAM = "#FFF7EE"
RING = "#FF8A66"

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
}

_FONT_PATHS: dict[str, str] = {}
EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]")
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

    def __init__(self, bg: str = BG, width: int = DESIGN_W, height: int = DESIGN_H):
        self.width = width
        self.height = height
        self.s = SCALE
        self.img = Image.new("RGB", (width * SCALE, height * SCALE), bg)
        self.draw = ImageDraw.Draw(self.img)
        self._fonts: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}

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
    tw = c.text_w(name, "bold", size)
    fill = ACCENT if not dark else CREAM
    fg = WHITE if not dark else INK
    c.rr((72, 56, 72 + tw + 40, 56 + h), radius=h / 2, fill=fill)
    c.text((72 + 20, 56 + h / 2), name, "bold", size, fg, "lm")
    c.text((1008, 56 + h / 2), date_str.replace("-", "."), "medium", 24, CREAM if dark else MUTED, "rm")


def draw_footer(c: Canvas, cfg: dict[str, Any], page_no: int, total: int, dark: bool = False) -> None:
    brand = cfg["brand"]
    color = CREAM if dark else MUTED
    line_color = RING if dark else LINE
    c.line((72, 1304, 1008, 1304), fill=line_color, width=2)
    c.text((72, 1322), f"{brand['name']} · {brand['tagline']}", "medium", 22, color, "lt")
    c.text((1008, 1322), f"{page_no}/{total}", "bold", 22, color, "rt")


def draw_pill(c: Canvas, x: float, y: float, text: str, size: int = 24, fg: str = WHITE, bg: str = ACCENT,
              pad_x: float = 18, height: float | None = None) -> tuple[float, float]:
    h = height or round(size * 1.85)
    tw = c.text_w(text, "bold", size)
    c.rr((x, y, x + tw + pad_x * 2, y + h), radius=h / 2, fill=bg)
    c.text((x + pad_x, y + h / 2), text, "bold", size, fg, "lm")
    return x + tw + pad_x * 2, h


# ---------------------------------------------------------------------------
# 封面
# ---------------------------------------------------------------------------

def render_cover(cfg: dict[str, Any], content: dict[str, Any], card: dict[str, Any], date_str: str,
                 page_no: int, total: int) -> Image.Image:
    c = Canvas(BG)
    # 轻量装饰：右上角淡色 "AI" 水印 + 圆点
    c.text((1008, 128), "AI", "bold", 300, "#F8E6D9", "rt")
    c.ellipse((72, 230, 96, 254), fill=ACCENT)

    draw_header(c, cfg, date_str)

    category = clean_text(content.get("category", ""))
    eyebrow = f"今日主题 · {category}" if category else "今日主题"
    c.text((112, 226), eyebrow, "bold", 32, ACCENT_DARK, "lt")

    # 标题（最多 3 行，自动缩小）
    explicit = [ln.strip() for ln in clean_text(card.get("title", "")).replace("\\n", "\n").split("\n") if ln.strip()]
    if not explicit:
        explicit = [clean_text(content.get("topic_title", "AI 每日一课"))]
    size = 116
    lines: list[str] = []
    while size >= 72:
        lines = []
        for seg in explicit:
            lines.extend(c.wrap(seg, "bold", size, 900))
        if len(lines) <= 3:
            break
        size -= 8
    lines = lines[:3]
    line_h = round(size * 1.30)
    title_y = 336 if len(lines) <= 2 else 312

    # 最后一行加高亮底块
    last = lines[-1]
    last_w = c.text_w(last, "bold", size)
    last_top = title_y + (len(lines) - 1) * line_h
    c.rr((64, last_top + round(size * 0.56), 72 + last_w + 24, last_top + round(size * 1.14)),
         radius=14, fill=SOFT)
    for i, line in enumerate(lines):
        c.text((72, title_y + i * line_h), line, "bold", size, INK, "lt")
    title_bottom = title_y + len(lines) * line_h

    # 副标题
    sub_size = 46
    sub_lines = c.wrap(card.get("subtitle", ""), "medium", sub_size, 840)
    if len(sub_lines) > 2:
        sub_size = 40
        sub_lines = c.wrap(card.get("subtitle", ""), "medium", sub_size, 860)
    sub_lines = sub_lines[:2]
    sub_lh = round(sub_size * 1.42)
    sub_y = title_bottom + 26
    for i, line in enumerate(sub_lines):
        c.text((72, sub_y + i * sub_lh), line, "medium", sub_size, MUTED, "lt")

    # 底部“本期看点”卡片
    py0, py1 = 1012, 1272
    c.rr((72, py0, 1008, py1), radius=36, fill=CARD, outline=LINE, width=2)
    c.text((104, py0 + 30), "本期看点", "bold", 28, ACCENT_DARK, "lt")
    points = [clean_text(p) for p in card.get("points", []) if clean_text(p)][:3]
    for i, point in enumerate(points):
        row_y = py0 + 86 + i * 56
        c.rr((104, row_y, 140, row_y + 36), radius=10, fill=INK)
        c.text((122, row_y + 18), str(i + 1), "bold", 22, WHITE, "mm")
        c.text((158, row_y + 1), point, "medium", 33, INK, "lt")

    draw_footer(c, cfg, page_no, total)
    return c.finish()


# ---------------------------------------------------------------------------
# 内容卡
# ---------------------------------------------------------------------------

def render_content(cfg: dict[str, Any], content: dict[str, Any], card: dict[str, Any], date_str: str,
                   page_no: int, total: int, seq: int) -> Image.Image:
    c = Canvas(BG)
    draw_header(c, cfg, date_str)

    # 右上角序号小圆
    c.ellipse((936, 148, 1008, 220), fill=SOFT)
    c.text((972, 184), f"{seq:02d}", "bold", 26, ACCENT_DARK, "mm")
    # 小装饰
    c.ellipse((72, 170, 84, 182), fill=ACCENT)

    c.text((96, 168), f"要点 {seq:02d}", "bold", 29, ACCENT_DARK, "lt")

    heading = clean_text(card.get("heading", ""))
    h_size = 64
    h_lines: list[str] = []
    while h_size >= 46:
        h_lines = c.wrap(heading, "bold", h_size, 820)
        if len(h_lines) <= 2:
            break
        h_size -= 6
    h_lines = h_lines[:3]
    h_lh = round(h_size * 1.34)
    heading_y = 220
    for i, line in enumerate(h_lines):
        c.text((72, heading_y + i * h_lh), line, "bold", h_size, INK, "lt")
    heading_bottom = heading_y + len(h_lines) * h_lh
    bar_y = heading_bottom + 14
    c.rr((72, bar_y, 176, bar_y + 10), radius=5, fill=ACCENT)
    bullets_top = bar_y + 46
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
        # 极端情况：使用最小字号，允许轻微挤压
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
    for lines, height, line_h in items:
        c.rr((72, y, 1008, y + height), radius=26, fill=CARD, outline=LINE, width=2)
        dot_cy = y + pad_y + line_h * 0.5
        c.ellipse((95, dot_cy - 7, 109, dot_cy + 7), fill=ACCENT)
        for li, line in enumerate(lines):
            c.text((128, y + pad_y + li * line_h), line, "medium", b_size, INK, "lt")
        y += height + gap

    if example:
        y += 24 - gap  # 上面最后一个 bullet 之后统一留 24 间距
        c.rr((72, y, 1008, y + ex_height), radius=28, fill=SOFT)
        draw_pill(c, 98, y + 26, "照着做", size=22, fg=WHITE, bg=ACCENT, pad_x=16, height=40)
        for li, line in enumerate(ex_lines):
            c.text((98, y + 26 + 40 + 14 + li * ex_lh), line, "medium", ex_size, INK, "lt")

    draw_footer(c, cfg, page_no, total)
    return c.finish()


# ---------------------------------------------------------------------------
# 结尾卡
# ---------------------------------------------------------------------------

def render_ending(cfg: dict[str, Any], content: dict[str, Any], card: dict[str, Any], date_str: str,
                  page_no: int, total: int) -> Image.Image:
    c = Canvas(ACCENT)
    c.ellipse((-200, 1040, 300, 1540), outline=RING, width=5)
    c.ellipse((1000, 130, 1340, 470), outline=RING, width=5)

    draw_header(c, cfg, date_str, dark=True)

    heading = clean_text(card.get("heading", "今天就试一下"))
    h_size = 96
    h_lines = c.wrap(heading, "bold", h_size, 900)
    if len(h_lines) > 2:
        h_size = 78
        h_lines = c.wrap(heading, "bold", h_size, 920)
    h_lines = h_lines[:2]
    h_lh = round(h_size * 1.32)
    y = 248
    for i, line in enumerate(h_lines):
        c.text((72, y + i * h_lh), line, "bold", h_size, WHITE, "lt")
    y += len(h_lines) * h_lh + 30

    summary = clean_text(card.get("summary", ""))
    s_size = 44
    s_lines = c.wrap(summary, "medium", s_size, 900)
    while len(s_lines) > 1 and s_size > 34:
        s_size -= 2
        s_lines = c.wrap(summary, "medium", s_size, 900)
    if len(s_lines) > 2:
        s_size = 44
        s_lines = c.wrap(summary, "medium", s_size, 900)[:2]
    s_lh = round(s_size * 1.44)
    for i, line in enumerate(s_lines):
        c.text((72, y + i * s_lh), line, "medium", s_size, CREAM, "lt")
    y += len(s_lines) * s_lh + 50

    # 评论区问题卡
    question = clean_text(card.get("question", ""))
    q_size = 44
    q_lines = c.wrap(question, "bold", q_size, 800)[:2]
    q_lh = round(q_size * 1.40)
    q_h = 34 + 40 + 12 + len(q_lines) * q_lh + 34
    c.rr((72, y, 1008, y + q_h), radius=34, fill=CREAM)
    c.text((108, y + 34), "评论区聊聊", "bold", 27, ACCENT_DARK, "lt")
    for i, line in enumerate(q_lines):
        c.text((108, y + 34 + 40 + 12 + i * q_lh), line, "bold", q_size, INK, "lt")
    y += q_h + 42

    # 行动按钮
    cta = clean_text(card.get("cta", ""))
    cta_size = 38
    while cta_size > 28 and c.text_w(cta, "bold", cta_size) > 820:
        cta_size -= 2
    cta_lines = c.wrap(cta, "bold", cta_size, 860)[:2]
    btn_h = 110 if len(cta_lines) == 1 else 146
    btn_y = min(y, 1204 - btn_h)
    c.rr((72, btn_y, 1008, btn_y + btn_h), radius=min(55, btn_h / 2), fill=INK)
    cta_lh = round(cta_size * 1.3)
    text_start = btn_y + (btn_h - len(cta_lines) * cta_lh) / 2
    for i, line in enumerate(cta_lines):
        c.text((540, text_start + i * cta_lh), line, "bold", cta_size, CREAM, "mt")

    # 提示语
    c.text((540, 1250), "AI 输出可能有误 · 重要事项请核实", "medium", 23, "#FFE6DA", "mt")

    draw_footer(c, cfg, page_no, total, dark=True)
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
  img {{ width: 100%; display: block; border-radius: 12px; margin: 14px 0; background: #f5efe3; }}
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
  <div class="hint">发布文案已同步写入 caption.txt；抖音发布页会自动填入文案，请检查后手动点击“发布”。</div>
</div>
</body>
</html>
"""
    path = out_dir / "preview.html"
    path.write_text(page, encoding="utf-8")
    return path
