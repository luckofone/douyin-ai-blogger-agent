"""Tests for publish-time planning (18:30 run -> 19:00 publish)."""
from __future__ import annotations

import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.timing import DEFAULT_PUBLISH_TIME, parse_publish_time, planned_publish_at, resolve_publish_at


class TimingTests(unittest.TestCase):
    def test_default_is_19_00(self) -> None:
        self.assertEqual(DEFAULT_PUBLISH_TIME, "19:00")

    def test_parse_publish_time_valid(self) -> None:
        self.assertEqual(parse_publish_time("19:00"), (19, 0))
        self.assertEqual(parse_publish_time(" 9:05 "), (9, 5))
        self.assertEqual(parse_publish_time("00:00"), (0, 0))
        self.assertEqual(parse_publish_time("23:59"), (23, 59))

    def test_parse_publish_time_rejects_invalid(self) -> None:
        for value in ("", "19", "24:00", "19:60", "abc", "-1:00", "19:00:00"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_publish_time(value)

    def test_resolve_publish_at(self) -> None:
        self.assertEqual(
            resolve_publish_at("2026-12-19", "19:00"),
            datetime(2026, 12, 19, 19, 0),
        )
        self.assertEqual(
            resolve_publish_at("2026-12-19"),
            datetime(2026, 12, 19, 19, 0),
        )
        self.assertEqual(
            resolve_publish_at("2026-12-31", "08:15"),
            datetime(2026, 12, 31, 8, 15),
        )

    def test_planned_publish_at_reads_config(self) -> None:
        cfg = {"schedule": {"time": "18:30", "publish_time": "19:00"}}
        self.assertEqual(
            planned_publish_at(cfg, "2026-12-19"),
            datetime(2026, 12, 19, 19, 0),
        )
        self.assertEqual(
            planned_publish_at(cfg, "2026-12-19", "20:30"),
            datetime(2026, 12, 19, 20, 30),
        )

    def test_planned_publish_at_fallback_when_config_absent(self) -> None:
        self.assertEqual(
            planned_publish_at({}, "2026-12-19"),
            datetime(2026, 12, 19, 19, 0),
        )


if __name__ == "__main__":
    unittest.main()
