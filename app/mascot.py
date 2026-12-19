"""卡面固定人物「小课」：手绘风、可换表情和动作的程序化插画。

所有图形按 220×270 的本地坐标绘制，再由调用方按 scale 放到画布上。
人物设定：橙色卫衣、深棕短发、星星发卡、胸前「课」字工牌。
"""
from __future__ import annotations

import math
import random
from typing import Any

from PIL import ImageDraw

INK = "#2A2520"
HAIR = "#3B2B23"
SKIN = "#FFE1C2"
SKIN_SHADE = "#F5C7A3"
BLUSH = "#FFBFA9"
HOODIE = "#EE5A2A"
HOODIE_DARK = "#C9481D"
CREAM = "#FFF8ED"
YELLOW = "#FFE08A"
MOUTH = "#8A3A2A"
TEAR = "#9FD3EA"
TEAR_DARK = "#2E617A"

EXPRESSION_BY_TAG = {
    "正经讲": "serious",
    "说人话": "smile",
    "上手试": "wink",
    "翻车提醒": "warn",
    "划重点": "idea",
}


def expression_for_tag(tag: str, seq: int = 1) -> str:
    """把卡片语气贴纸映射成人物表情，保证每页小课的情绪和内容一致。"""
    if tag in EXPRESSION_BY_TAG:
        return EXPRESSION_BY_TAG[tag]
    return ("smile", "idea", "wink", "smile")[(max(1, seq) - 1) % 4]


def draw_bubble(c: Any, right_x: float, top_y: float, text: str, size: int = 28,
                seed: int = 0, tail_dir: str = "right") -> tuple[float, float, float, float]:
    """画一个手绘对话气泡，尾巴朝右指向人物；right_x 为气泡右边缘。"""
    w = c.text_w(text, "kai", size) + 36
    h = round(size * 1.9)
    x0, x1 = right_x - w, right_x
    y0, y1 = top_y, top_y + h
    s = c.s
    layer = c._blank_layer()
    ld = ImageDraw.Draw(layer)
    if tail_dir == "right":
        tail = [(x1 - 4, y0 + h * 0.48), (x1 - 4, y0 + h * 0.80), (x1 + 20, y0 + h * 0.76)]
        ld.polygon([(round(x * s), round(y * s)) for x, y in tail], fill=CREAM)
        ld.line([(round(x1 * s), round((y0 + h * 0.48) * s)), (round((x1 + 20) * s), round((y0 + h * 0.76) * s)),
                 (round(x1 * s), round((y0 + h * 0.80) * s))], fill=INK, width=max(1, round(2.6 * s)),
                joint="curve")
    c._paste(layer)
    c.sketch_rr((x0, y0, x1, y1), radius=16, fill=CREAM, outline=INK, width=2.4,
                angle=-1.0, seed=seed, shadow=(3, 4))
    c.text((x0 + 18, y0 + h / 2), text, "kai", size, INK, "lm")
    return x0, y0, x1, y1


class _Pen:
    def __init__(self, c: Any, x: float, y: float, scale: float, flip: bool = False):
        self.c = c
        self.s = c.s
        self.x = x
        self.y = y
        self.k = scale
        self.flip = flip
        self.layer = c._blank_layer()
        self.d = ImageDraw.Draw(self.layer)

    def P(self, lx: float, ly: float) -> tuple[float, float]:
        if self.flip:
            lx = 220 - lx
        return ((self.x + lx * self.k) * self.s, (self.y + ly * self.k) * self.s)

    def w(self, v: float) -> int:
        return max(1, round(v * self.k * self.s))

    def ell(self, cx: float, cy: float, rx: float, ry: float, fill: str | None = SKIN,
            outline: str | None = INK, width: float = 3.0, seed: int = 0,
            jitter: float = 0.016, n: int = 40) -> None:
        rng = random.Random(seed)
        pts = []
        for i in range(n):
            a = 2 * math.pi * i / n
            f = 1 + (rng.uniform(-jitter, jitter) if outline else 0)
            pts.append(self.P(cx + rx * math.cos(a) * f, cy + ry * math.sin(a) * f))
        if fill:
            self.d.polygon(pts, fill=fill)
        if outline:
            self.d.line(pts + [pts[0]], fill=outline, width=self.w(width), joint="curve")

    def poly(self, pts: list[tuple[float, float]], fill: str, outline: str | None = INK,
             width: float = 3.0, jitter: float = 0.0, seed: int = 1) -> None:
        rng = random.Random(seed)
        mapped = []
        for lx, ly in pts:
            if jitter:
                lx += rng.uniform(-jitter, jitter)
                ly += rng.uniform(-jitter, jitter)
            mapped.append(self.P(lx, ly))
        self.d.polygon(mapped, fill=fill)
        if outline:
            self.d.line(mapped + [mapped[0]], fill=outline, width=self.w(width), joint="curve")

    def rrect(self, box: tuple[float, float, float, float], radius: float, fill: str,
              outline: str | None = INK, width: float = 3.0) -> None:
        x0, y0 = self.P(box[0], box[1])
        x1, y1 = self.P(box[2], box[3])
        self.d.rounded_rectangle((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)),
                                 radius=self.w(radius), fill=fill,
                                 outline=outline, width=self.w(width) if outline else 0)

    def stroke(self, pts: list[tuple[float, float]], fill: str = INK, width: float = 3.0,
               jitter: float = 0.0, seed: int = 1, closed: bool = False) -> None:
        rng = random.Random(seed)
        mapped = []
        for lx, ly in pts:
            if jitter:
                lx += rng.uniform(-jitter, jitter)
                ly += rng.uniform(-jitter, jitter)
            mapped.append(self.P(lx, ly))
        if closed:
            mapped.append(mapped[0])
        self.d.line(mapped, fill=fill, width=self.w(width), joint="curve")
        r = self.w(width) / 2
        for px, py in mapped[:1] + mapped[-1:]:
            self.d.ellipse((px - r, py - r, px + r, py + r), fill=fill)

    def limb(self, pts: list[tuple[float, float]], fill: str = HOODIE, width: float = 22,
             outline: str = INK, edge: float = 3.4) -> None:
        """带深色描边的圆头手臂/手指。"""
        mapped = [self.P(lx, ly) for lx, ly in pts]
        r_out = self.w(width / 2 + edge)
        r_in = self.w(width / 2)
        for px, py in mapped:
            self.d.ellipse((px - r_out, py - r_out, px + r_out, py + r_out), fill=outline)
        self.d.line(mapped, fill=outline, width=max(1, round(self.w(width) + 2 * edge)), joint="curve")
        for px, py in mapped:
            self.d.ellipse((px - r_in, py - r_in, px + r_in, py + r_in), fill=fill)
        self.d.line(mapped, fill=fill, width=self.w(width), joint="curve")

    def txt(self, xy: tuple[float, float], text: str, weight: str = "bold", size: float = 20,
            fill: str = INK, anchor: str = "mm") -> None:
        px, py = self.P(*xy)
        self.d.text((round(px), round(py)), text, font=self.c.font(weight, max(8, round(size * self.k))),
                    fill=fill, anchor=anchor)


def _star_points(cx: float, cy: float, r: float) -> list[tuple[float, float]]:
    pts = []
    for i in range(8):
        ang = math.radians(-90 + i * 45)
        rad = r if i % 2 == 0 else r * 0.36
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    return pts


def _draw_face(p: _Pen, expression: str, seed: int) -> None:
    # 腮红
    p.ell(78, 104, 8.5, 4.6, fill=BLUSH, outline=None, jitter=0.0, seed=seed + 1)
    p.ell(142, 104, 8.5, 4.6, fill=BLUSH, outline=None, jitter=0.0, seed=seed + 2)

    left_x, right_x, eye_y = 92, 128, 88
    normal_eye = expression in ("smile", "serious", "warn", "wink")

    if expression == "wink":
        # 左眼正常，右眼俏皮一弯
        p.ell(left_x, eye_y, 4.8, 6.4, fill=INK, outline=None, jitter=0.0, seed=seed + 3)
        p.ell(left_x + 1.5, eye_y - 2.1, 1.6, 1.9, fill="#FFFFFF", outline=None, jitter=0.0, seed=seed + 4)
        pts = [(right_x - 7 + 14 * t / 10, eye_y + 3.5 - 5.0 * math.sin(math.pi * t / 10)) for t in range(11)]
        p.stroke(pts, fill=INK, width=3.2)
    elif expression == "idea":
        for ex in (left_x, right_x):
            p.ell(ex, eye_y, 5.6, 7.2, fill=INK, outline=None, jitter=0.0, seed=seed + 5)
            p.ell(ex + 1.7, eye_y - 2.4, 1.9, 2.2, fill="#FFFFFF", outline=None, jitter=0.0, seed=seed + 6)
    else:
        for ex in (left_x, right_x):
            p.ell(ex, eye_y, 4.7, 6.2, fill=INK, outline=None, jitter=0.0, seed=seed + 7)
            p.ell(ex + 1.4, eye_y - 2.0, 1.5, 1.8, fill="#FFFFFF", outline=None, jitter=0.0, seed=seed + 8)

    # 眉毛
    if expression == "serious":
        p.stroke([(82, 73), (99, 77)], fill=HAIR, width=3.2)
        p.stroke([(138, 73), (121, 77)], fill=HAIR, width=3.2)
        # 圆框眼镜
        for ex in (left_x, right_x):
            p.ell(ex, eye_y + 1, 13.2, 12.2, fill=None, outline=INK, width=2.2, jitter=0.0)
        p.stroke([(105, eye_y + 1), (115, eye_y + 1)], fill=INK, width=2.2)
        p.stroke([(79, eye_y + 1), (68, eye_y - 2)], fill=INK, width=2.0)
        p.stroke([(141, eye_y + 1), (152, eye_y - 2)], fill=INK, width=2.0)
    elif expression == "warn":
        p.stroke([(82, 79), (98, 73)], fill=HAIR, width=3.0)
        p.stroke([(138, 79), (122, 73)], fill=HAIR, width=3.0)
    elif expression == "idea":
        p.stroke([(84, 71), (99, 68)], fill=HAIR, width=3.0)
        p.stroke([(136, 71), (121, 68)], fill=HAIR, width=3.0)
    else:
        p.stroke([(84, 75), (99, 73)], fill=HAIR, width=3.0)
        p.stroke([(136, 75), (121, 73)], fill=HAIR, width=3.0)

    # 小鼻子
    p.stroke([(108, 96), (111, 99), (114, 96)], fill="#C9825B", width=2.0)

    # 嘴巴
    if expression == "serious":
        p.stroke([(101, 109), (119, 109)], fill=INK, width=3.0)
    elif expression == "idea":
        p.ell(110, 110, 5.4, 6.6, fill=MOUTH, outline=INK, width=2.2, jitter=0.0)
    elif expression == "warn":
        pts = [(100 + 20 * t / 12, 109 + 2.6 * math.sin(t * math.pi * 1.5)) for t in range(13)]
        p.stroke(pts, fill=INK, width=3.0)
        # 额头汗滴
        p.poly([(163, 53), (170, 64), (169, 70), (163, 72), (157, 70), (156, 64)], fill=TEAR,
               outline=TEAR_DARK, width=2.0)
        p.stroke([(160, 62), (161, 67)], fill="#FFFFFF", width=2.0)
    else:
        pts = [(100 + 20 * t / 12, 105 + 5.2 * math.sin(math.pi * t / 12)) for t in range(13)]
        p.stroke(pts, fill=INK, width=3.2)


def _draw_head(p: _Pen, expression: str, seed: int) -> None:
    # 耳朵、后发
    p.ell(48, 88, 9, 10.5, fill=SKIN, outline=INK, width=2.8, seed=seed + 10)
    p.ell(172, 88, 9, 10.5, fill=SKIN, outline=INK, width=2.8, seed=seed + 11)
    p.ell(110, 72, 62, 56, fill=HAIR, outline=INK, width=3.2, seed=seed + 12, jitter=0.02)
    # 两侧鬓发
    p.ell(50, 94, 9, 22, fill=HAIR, outline=INK, width=2.6, seed=seed + 13)
    p.ell(170, 94, 9, 22, fill=HAIR, outline=INK, width=2.6, seed=seed + 14)
    # 脸
    p.ell(110, 84, 48, 43, fill=SKIN, outline=INK, width=3.0, seed=seed + 15, jitter=0.012)
    # 刘海（尖尖的几缕，增加手绘感）
    bangs = [(58, 64), (62, 38), (80, 26), (98, 30), (110, 20), (124, 30),
             (142, 24), (159, 38), (163, 64), (154, 50), (146, 68), (134, 44),
             (122, 68), (110, 46), (98, 68), (86, 44), (74, 68), (66, 50)]
    p.poly(bangs, fill=HAIR, outline=INK, width=2.4, jitter=0.7, seed=seed + 16)
    # 星星发卡
    p.poly(_star_points(158, 50, 9.5), fill=YELLOW, outline=INK, width=1.8)
    _draw_face(p, expression, seed)


def _draw_extras(p: _Pen, expression: str) -> None:
    if expression == "idea":
        p.poly(_star_points(186, 40, 11), fill=YELLOW, outline=INK, width=1.8)
        p.poly(_star_points(203, 65, 6), fill=HOODIE, outline=None, width=1.0)


def draw_mascot(c: Any, x: float, y: float, scale: float = 1.0, pose: str = "stand",
                expression: str = "smile", bust: bool = False, flip: bool = False,
                seed: int = 0) -> None:
    """在画布 (x, y) 处绘制人物。

    pose: point（指向左下方）/ wave（挥手）/ stand / bust（只画头肩）/ peek（只露头）
    bust=True 不画脚，躯干在胸口下方收口；peek 会自动启用 bust。
    """
    if pose == "peek":
        bust = True
    p = _Pen(c, x, y, scale, flip=flip)

    # 鞋子（全身时）
    if not bust:
        p.ell(86, 254, 17, 10, fill=HAIR, outline=INK, width=3.0, seed=seed + 20)
        p.ell(134, 254, 17, 10, fill=HAIR, outline=INK, width=3.0, seed=seed + 21)
        p.stroke([(72, 258), (98, 258)], fill=CREAM, width=3.0)
        p.stroke([(120, 258), (148, 258)], fill=CREAM, width=3.0)

    # 垂在身侧的手臂
    if not bust and pose in ("stand", "point", "wave"):
        p.limb([(70, 170), (54, 198), (50, 219)], fill=HOODIE, width=21)
        p.ell(50, 224, 11, 10, fill=SKIN, outline=INK, width=2.8, seed=seed + 22)

    # 脖子与卫衣
    p.rrect((96, 116, 124, 154), 11, SKIN, INK, 2.8)
    if bust:
        p.rrect((50, 140, 170, 198), 34, HOODIE, INK, 3.2)
    else:
        p.rrect((50, 140, 170, 246), 36, HOODIE, INK, 3.2)

    # 领口、抽绳、口袋
    p.poly([(88, 140), (110, 170), (132, 140), (140, 147), (110, 182), (80, 147)],
           fill=CREAM, outline=INK, width=2.5)
    p.stroke([(98, 158), (93, 194)], fill=CREAM, width=4.0)
    p.stroke([(122, 158), (127, 190)], fill=CREAM, width=4.0)
    p.ell(93, 197, 4, 4, fill=CREAM, outline=INK, width=1.6, jitter=0.0)
    p.ell(127, 193, 4, 4, fill=CREAM, outline=INK, width=1.6, jitter=0.0)
    if not bust:
        p.stroke([(84, 218), (136, 218)], fill=HOODIE_DARK, width=3.4)

    # 胸前工牌「课」
    p.rrect((132, 166, 162, 194), 6, YELLOW, INK, 2.0)
    p.txt((147, 180), "课", "bold", 21, INK, "mm")

    _draw_head(p, expression, seed + 30)
    _draw_extras(p, expression)

    # 动作手臂
    if pose == "point":
        p.limb([(68, 164), (40, 186), (20, 204)], fill=HOODIE, width=22)
        p.ell(18, 205, 12, 11, fill=SKIN, outline=INK, width=2.8, seed=seed + 23)
        p.limb([(14, 208), (2, 220)], fill=SKIN, width=8, outline=INK, edge=2.6)
    elif pose == "wave" and not bust:
        p.limb([(152, 166), (176, 150), (188, 124)], fill=HOODIE, width=22)
        p.ell(190, 120, 12, 13, fill=SKIN, outline=INK, width=2.8, seed=seed + 24)
        # 手指与挥动的小弧线
        p.limb([(186, 112), (184, 102)], fill=SKIN, width=6, outline=INK, edge=2.2)
        p.limb([(192, 112), (194, 101)], fill=SKIN, width=6, outline=INK, edge=2.2)
        p.limb([(197, 117), (204, 110)], fill=SKIN, width=6, outline=INK, edge=2.2)
        p.stroke([(206, 100), (212, 108), (208, 118)], fill=HOODIE, width=3.0)
    elif pose == "peek" and bust:
        p.ell(52, 188, 13, 9, fill=SKIN, outline=INK, width=2.8, seed=seed + 25)
        p.ell(168, 188, 13, 9, fill=SKIN, outline=INK, width=2.8, seed=seed + 26)

    c._paste(p.layer)
