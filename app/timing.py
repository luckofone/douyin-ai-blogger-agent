"""定时发布的时间计算（纯函数，便于测试）。"""
from __future__ import annotations

from datetime import datetime
from typing import Any

DEFAULT_PUBLISH_TIME = "19:00"


def parse_publish_time(value: str) -> tuple[int, int]:
    """把 HH:MM 解析成 (hour, minute)。"""
    text = str(value or "").strip()
    parts = text.split(":")
    if len(parts) != 2:
        raise ValueError(f"发布时间格式应为 HH:MM：{value!r}")
    try:
        hour, minute = int(parts[0]), int(parts[1])
    except ValueError as exc:
        raise ValueError(f"发布时间格式应为 HH:MM：{value!r}") from exc
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"发布时间超出范围（00:00–23:59）：{value!r}")
    return hour, minute


def resolve_publish_at(date_str: str, publish_time: str | None = None) -> datetime:
    """返回 date_str 当天 publish_time 对应的本地时间。"""
    hour, minute = parse_publish_time(publish_time or DEFAULT_PUBLISH_TIME)
    try:
        day = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(f"日期格式应为 YYYY-MM-DD：{date_str!r}") from exc
    return datetime(day.year, day.month, day.day, hour, minute)


def planned_publish_at(cfg: dict[str, Any], date_str: str, publish_time: str | None = None) -> datetime:
    """从配置读取 schedule.publish_time（可用参数覆盖），计算计划发布时间。"""
    value = publish_time or cfg.get("schedule", {}).get("publish_time") or DEFAULT_PUBLISH_TIME
    return resolve_publish_at(date_str, value)
