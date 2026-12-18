"""内容风格与手绘风字段的离线单元测试。"""
from __future__ import annotations

import unittest

from app import generator as g
from app.config import load_config


def _raw_content() -> dict:
    return {
        "title": "跟AI说话，记住这4句话",
        "cards": [
            {
                "type": "cover",
                "title": "跟AI说话\n记住这4句话",
                "subtitle": "像跟同事交代事一样，说清楚它才懂",
                "points": ["先告诉它你是谁", "说明要做什么事", "给出背景和格式要求"],
            },
            {
                "type": "content",
                "tag": "亲民",
                "heading": "AI 答非所问，别急着怪它",
                "bullets": ["你说“帮我写个总结”", "它不知道给谁看、写多长", "把要求说清楚，它才接得住"],
                "example": "你是行政专员，帮我写请假条，给领导看，100字内。",
                "note": "像点菜，说清口味",
            },
            {
                "type": "content",
                "tag": "避坑",
                "heading": "模糊问法，只能瞎猜",
                "bullets": ["只说“帮我写请假条”", "没提字数，可能写半页纸", "没说要正式还是随意"],
                "example": "帮我写请假条",
                "note": "我第一次也这么问",
            },
            {
                "type": "content",
                "tag": "专业",
                "heading": "具体问法，一次到位",
                "bullets": ["先说身份：你是行政专员", "再说任务：帮我写请假条", "补背景和要求"],
                "example": "你是行政专员，帮我写请假条，给领导看，100字内，语气正式。",
                "note": "复制过去改改就能用",
            },
            {
                "type": "content",
                "heading": "跟点外卖一个道理",
                "bullets": ["只喊“来份饭”，店家只能随便给", "说清“不要辣、多放葱”才合口味", "多说两句省得返工"],
                "example": "就像点外卖备注：不要香菜，多放醋，少辣。",
            },
            {
                "type": "ending",
                "heading": "今天就试一下",
                "summary": "把四句话套进模板，跟AI说一次清楚话。",
                "question": "你最想让AI帮你做什么事？",
            },
        ],
        "caption": "比如有人问 AI 写请假条，只说一句“帮我写”，往往要来回改几遍。",
        "hashtags": ["#AI入门", "#AI技巧", "#普通人学AI"],
    }


class StyleIssueTests(unittest.TestCase):
    def test_clean_content_passes(self):
        cfg = load_config()
        content = g.normalize_content(
            _raw_content(), cfg, {"id": "t", "title": "测试", "category": "AI 入门"}, "2026-12-20"
        )
        self.assertEqual(g.style_issues(content), [])

    def test_catches_ai_tone_and_emoji(self):
        bad = {
            "title": "震惊！必看",
            "cards": [
                {"type": "content", "heading": "一键搞定", "bullets": ["干货满满"], "example": "综上所述", "note": "😀"}
            ],
            "caption": "宝子们，今天教你一个神器",
        }
        issues = g.style_issues(bad)
        joined = "；".join(issues)
        self.assertIn("营销词", joined)
        self.assertIn("套话", joined)
        self.assertIn("emoji", joined)

    def test_catches_made_up_personal_story(self):
        content = {"title": "标题", "cards": [], "caption": "昨天同事让我帮他写请假条，改了三遍。"}
        issues = g.style_issues(content)
        self.assertTrue(any("真人真事" in item for item in issues), issues)

    def test_generic_personal_feeling_is_allowed(self):
        content = {"title": "标题", "cards": [], "caption": "我第一次也这么问，后来改了三遍。"}
        self.assertEqual(g.style_issues(content), [])

    def test_requires_professional_and_approachable_switch(self):
        content = {
            "title": "标题",
            "cards": [{"type": "content", "tag": "正经讲", "heading": "先说清楚", "bullets": ["给背景"]}],
            "caption": "先把背景说清楚。",
        }
        issues = g.style_issues(content)
        self.assertTrue(any("说人话" in item for item in issues), issues)
        content["cards"][0]["tag"] = "说人话"
        issues = g.style_issues(content)
        self.assertTrue(any("正经讲" in item for item in issues), issues)
        content["cards"].append(
            {"type": "content", "tag": "正经讲", "heading": "再补要求", "bullets": ["给格式"]}
        )
        self.assertEqual(g.style_issues(content), [])


class NormalizeContentTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.topic = {"id": "prompt_formula", "title": "跟 AI 说话，记住这 4 句话", "category": "AI 入门"}

    def test_adds_default_tag_sticker_and_note(self):
        content = g.normalize_content(_raw_content(), self.cfg, self.topic, "2026-12-20")
        cards = content["cards"]
        self.assertEqual(cards[0]["sticker"], "照做就行")
        content_cards = [c for c in cards if c["type"] == "content"]
        self.assertEqual([c["tag"] for c in content_cards], ["说人话", "翻车提醒", "正经讲", "翻车提醒"])
        self.assertEqual(content_cards[3]["note"], "")
        self.assertTrue(all(c["example"] for c in content_cards))
        self.assertTrue(cards[-1]["type"] == "ending")

    def test_requires_enough_content_cards(self):
        raw = _raw_content()
        raw["cards"] = [c for c in raw["cards"] if c["type"] != "content"][:2] + raw["cards"][-1:]
        with self.assertRaises(g.GenerationError):
            g.normalize_content(raw, self.cfg, self.topic, "2026-12-20")

    def test_title_is_clipped(self):
        raw = _raw_content()
        raw["title"] = "这是一个特别特别特别特别特别特别特别特别长的标题"
        content = g.normalize_content(raw, self.cfg, self.topic, "2026-12-20")
        self.assertLessEqual(len(content["title"]), int(self.cfg["content"]["max_title_chars"]) + 6)


class FallbackAndPromptTests(unittest.TestCase):
    def test_fallback_templates_are_clean_and_have_handdrawn_fields(self):
        cfg = load_config()
        for date_str in ("2026-12-19", "2026-12-20"):
            content = g.build_fallback_content(cfg, date_str)
            self.assertEqual(g.style_issues(content), [], date_str)
            self.assertTrue(content["cards"][0].get("sticker"))
            for card in content["cards"]:
                if card.get("type") == "content":
                    self.assertIn(card.get("tag"), g.STYLE_TAGS)
                    self.assertTrue(card.get("note"))

    def test_prompt_carries_truthfulness_and_handdrawn_rules(self):
        cfg = load_config()
        topic = {"id": "t", "title": "测试", "angle": "角度", "category": "AI 入门"}
        prompt = g.build_user_prompt(cfg, topic, ["旧标题"], "2026-12-20")
        for word in ("真实可信", "不要 AI 腔", "正经讲", "说人话", "手绘", "sticker", "note", "不要编造"):
            self.assertIn(word, prompt)


if __name__ == "__main__":
    unittest.main()
