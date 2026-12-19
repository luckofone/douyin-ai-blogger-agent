"""小课人物（卡面形象）离线渲染测试。"""
import unittest

from PIL import ImageChops

from app.mascot import (
    EXPRESSION_BY_TAG,
    draw_bubble,
    draw_mascot,
    expression_for_tag,
)
from app.renderer import Canvas, PAPER


class MascotTests(unittest.TestCase):
    def test_tag_expression_mapping(self):
        self.assertEqual(EXPRESSION_BY_TAG["正经讲"], "serious")
        self.assertEqual(EXPRESSION_BY_TAG["说人话"], "smile")
        self.assertEqual(EXPRESSION_BY_TAG["上手试"], "wink")
        self.assertEqual(EXPRESSION_BY_TAG["翻车提醒"], "warn")
        self.assertEqual(EXPRESSION_BY_TAG["划重点"], "idea")
        self.assertEqual(expression_for_tag("正经讲", 2), "serious")
        self.assertEqual(expression_for_tag("不存在的标签", 1), "smile")
        self.assertEqual(expression_for_tag("不存在的标签", 2), "idea")
        self.assertEqual(expression_for_tag("不存在的标签", 3), "wink")
        self.assertEqual(expression_for_tag("不存在的标签", 4), "smile")

    def test_all_poses_and_expressions_render(self):
        for pose in ("point", "wave", "stand", "peek"):
            for expression in ("smile", "serious", "idea", "warn", "wink"):
                c = Canvas(PAPER, textured=False)
                draw_mascot(
                    c,
                    320,
                    260,
                    scale=0.7,
                    pose=pose,
                    expression=expression,
                    seed=7,
                )
                img = c.finish()
                self.assertEqual(img.size, (1080, 1440))

    def test_expression_changes_drawing(self):
        def draw(expression):
            c = Canvas(PAPER, textured=False)
            draw_mascot(c, 320, 260, scale=0.8, pose="bust", expression=expression, seed=3)
            return c.finish()

        smile = draw("smile")
        warn = draw("warn")
        serious = draw("serious")
        self.assertIsNotNone(ImageChops.difference(smile, warn).getbbox())
        self.assertIsNotNone(ImageChops.difference(smile, serious).getbbox())

    def test_bubble_returns_box(self):
        c = Canvas(PAPER, textured=False)
        box = draw_bubble(c, 760, 520, "小课：今天学一招", size=28, seed=121)
        self.assertEqual(len(box), 4)
        x0, y0, x1, y1 = box
        self.assertLess(x0, x1)
        self.assertLess(y0, y1)
        self.assertLessEqual(x1, 760)
        self.assertEqual(c.finish().size, (1080, 1440))


if __name__ == "__main__":
    unittest.main()
