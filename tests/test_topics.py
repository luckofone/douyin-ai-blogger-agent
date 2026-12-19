"""选题轮换与扩展范围（AI / 行业 / 生活）的离线单元测试。"""
from __future__ import annotations

import unittest

from app import generator as g
from app.config import load_config
from app.state import pick_topic, topic_track
from app.topics import TOPICS


def _history(*topic_ids: str) -> dict:
    return {
        "runs": [
            {
                "date": f"2026-01-{i + 1:02d}",
                "topic_id": tid,
                "created_at": f"2026-01-{i + 1:02d} 18:30:00",
            }
            for i, tid in enumerate(topic_ids)
        ]
    }


class TopicsPoolTests(unittest.TestCase):
    def test_54_unique_topics_and_three_tracks(self):
        self.assertEqual(len(TOPICS), 54)
        ids = [t["id"] for t in TOPICS]
        self.assertEqual(len(ids), len(set(ids)))
        counts = {"ai": 0, "industry": 0, "life": 0}
        for topic in TOPICS:
            counts[topic_track(topic)] += 1
        self.assertEqual(counts, {"ai": 36, "industry": 9, "life": 9})

    def test_topics_rotate_across_ai_industry_life(self):
        history = _history("weekly_report")
        self.assertEqual(pick_topic(history)["id"], "industry_customer_service")
        history = _history("weekly_report", "industry_customer_service")
        self.assertEqual(pick_topic(history)["id"], "life_parcel_evidence")
        history = _history("weekly_report", "industry_customer_service", "life_parcel_evidence")
        self.assertEqual(pick_topic(history)["id"], "prompt_formula")

    def test_full_cycle_has_no_repeat_then_picks_oldest(self):
        history: dict = {"runs": []}
        picked: list[str] = []
        for i in range(len(TOPICS)):
            topic = pick_topic(history)
            picked.append(topic["id"])
            history["runs"].append(
                {
                    "date": "2026-01-01",
                    "topic_id": topic["id"],
                    "created_at": f"2026-01-01 18:30:{i:02d}",
                }
            )
        self.assertEqual(len(set(picked)), len(TOPICS))
        self.assertEqual(pick_topic(history)["id"], picked[0])


class ExpandedPromptTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()

    def _prompt_for(self, topic_id: str) -> str:
        topic = next(t for t in TOPICS if t["id"] == topic_id)
        return g.build_user_prompt(self.cfg, topic, [], "2026-12-20")

    def test_industry_prompt_asks_for_practical_response(self):
        prompt = self._prompt_for("industry_customer_service")
        for word in ("AI 影响行业", "不制造焦虑", "可以直接照做的一步", "普通人"):
            self.assertIn(word, prompt)
        self.assertNotIn("可直接复制的提示词模板", prompt)

    def test_life_prompt_does_not_force_ai_template(self):
        prompt = self._prompt_for("life_parcel_evidence")
        for word in ("生活小技巧", "不硬扯 AI", "可以直接照着做的清单或一句话话术"):
            self.assertIn(word, prompt)
        self.assertNotIn("可直接复制的提示词模板", prompt)

    def test_ai_prompt_keeps_copyable_template_requirement(self):
        prompt = self._prompt_for("weekly_report")
        self.assertIn("AI 实用技巧", prompt)
        self.assertIn("可直接复制的提示词模板", prompt)

    def test_brand_is_broadened_beyond_ai(self):
        brand = self.cfg["brand"]
        self.assertEqual(brand["name"], "每日一课")
        self.assertNotIn("AI", brand["name"])
        self.assertNotIn("AI", brand["footer"])


if __name__ == "__main__":
    unittest.main()
