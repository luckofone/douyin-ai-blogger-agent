"""Offline tests for publisher helper logic (no browser, no network)."""
from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import publisher


class FakeLocator:
    def __init__(self, body: str = "") -> None:
        self._body = body

    def inner_text(self, timeout: int = 0) -> str:
        return self._body


class FakePage:
    def __init__(self, url: str = "https://creator.douyin.com/creator-micro/content/post/image", body: str = "") -> None:
        self.url = url
        self._body = body
        self.closed = False

    def locator(self, selector: str) -> FakeLocator:
        return FakeLocator(self._body)

    def is_closed(self) -> bool:
        return self.closed

    def wait_for_timeout(self, ms: int) -> None:
        pass


class FakeContext:
    def __init__(self, pages: list[FakePage]) -> None:
        self.pages = pages


class BuildDescriptionTests(unittest.TestCase):
    def test_normalizes_caption_and_dedupes_tags(self) -> None:
        caption, tags = publisher.build_description(
            {
                "caption": "第一行\n\n第二行  \t  多空格",
                "hashtags": ["#AI工具", "AI教程", "#AI工具", "  ", "AI 教程", "#"],
            }
        )
        self.assertEqual(caption, "第一行 第二行 多空格")
        self.assertEqual(tags, ["AI工具", "AI教程"])

    def test_caps_tags_at_douyin_five_topic_limit(self) -> None:
        _, tags = publisher.build_description(
            {"caption": "正文", "hashtags": [f"话题{i}" for i in range(8)]}
        )
        self.assertEqual(len(tags), 5)
        self.assertEqual(tags, ["话题0", "话题1", "话题2", "话题3", "话题4"])

    def test_truncates_caption_to_fit_total_description_limit(self) -> None:
        caption, tags = publisher.build_description(
            {"caption": "字" * (publisher.MAX_DESC + 50), "hashtags": ["AI工具"]}
        )
        self.assertEqual(tags, ["AI工具"])
        tag_text = " ".join(f"#{t}" for t in tags)
        self.assertLessEqual(len(caption) + 2 + len(tag_text), publisher.MAX_DESC)
        self.assertGreater(len(caption), 900)

    def test_empty_content(self) -> None:
        caption, tags = publisher.build_description({})
        self.assertEqual(caption, "")
        self.assertEqual(tags, [])


class ScheduledWaitingTests(unittest.TestCase):
    def test_past_target_returns_immediately(self) -> None:
        target = datetime.now() - timedelta(seconds=1)
        self.assertIsNone(
            publisher._wait_until_publish_time(None, {}, lambda *a, **k: None, target, "测试")
        )

    def test_closed_browser_returns_manual_required(self) -> None:
        target = datetime.now() + timedelta(seconds=10)
        ctx = FakeContext([])
        result = publisher._wait_until_publish_time(
            ctx, {}, lambda *a, **k: None, target, "测试"
        )
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result["status"], "manual_required")

    def test_verify_prompt_notifies_once_and_keeps_waiting(self) -> None:
        target = datetime.now() + timedelta(seconds=0.3)
        page = FakePage(body="请完成安全验证")
        ctx = FakeContext([page])
        calls: list[tuple] = []
        result = publisher._wait_until_publish_time(
            ctx, {}, lambda *a, **k: calls.append(a), target, "测试标题"
        )
        self.assertIsNone(result)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], "等待发布期间需要你处理页面提示")


class AutoPublishTests(unittest.TestCase):
    def test_browser_closed_returns_false(self) -> None:
        ctx = FakeContext([])
        page = FakePage()
        with patch.object(publisher, "_click_publish_once") as click:
            ok = publisher._auto_publish_now(ctx, page, {}, lambda *a, **k: None, "测试")
        self.assertFalse(ok)
        click.assert_not_called()

    def test_already_published_is_not_clicked_again(self) -> None:
        page = FakePage(url="https://creator.douyin.com/creator-micro/content/manage")
        ctx = FakeContext([page])
        with patch.object(publisher, "_click_publish_once") as click:
            ok = publisher._auto_publish_now(ctx, page, {}, lambda *a, **k: None, "测试")
        self.assertTrue(ok)
        click.assert_not_called()

    def test_success_click_confirms_and_notifies(self) -> None:
        page = FakePage()
        ctx = FakeContext([page])
        notified: list[tuple] = []
        with patch.object(publisher, "_click_publish_once", return_value=(True, "已点击发布")) as click, \
             patch.object(publisher, "_confirm_publish_dialog", return_value=False) as confirm:
            ok = publisher._auto_publish_now(
                ctx, page, {}, lambda *a, **k: notified.append(a), "测试标题"
            )
        self.assertTrue(ok)
        click.assert_called_once()
        confirm.assert_called_once_with(page)
        self.assertEqual(notified[0][1], "已自动点击发布")

    def test_timeout_notifies_manual_click(self) -> None:
        page = FakePage()
        ctx = FakeContext([page])
        notified: list[tuple] = []
        with patch.object(publisher, "_click_publish_once") as click:
            ok = publisher._auto_publish_now(
                ctx, page, {}, lambda *a, **k: notified.append(a), "测试标题", timeout_seconds=0
            )
        self.assertFalse(ok)
        click.assert_not_called()
        self.assertEqual(notified[0][1], "请手动点击发布")


if __name__ == "__main__":
    unittest.main()
