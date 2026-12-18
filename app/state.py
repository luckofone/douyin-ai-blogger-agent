"""历史运行记录：防重复选题、追踪发布状态。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import ROOT
from .topics import TOPICS

DATA_DIR = ROOT / "data"
HISTORY_FILE = DATA_DIR / "history.json"


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def load_history() -> dict[str, Any]:
    if not HISTORY_FILE.exists():
        return {"runs": []}
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("runs"), list):
            return data
    except Exception:
        # 损坏时备份再重建
        try:
            HISTORY_FILE.rename(HISTORY_FILE.with_suffix(".broken.json"))
        except Exception:
            pass
    return {"runs": []}


def save_history(history: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = HISTORY_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(HISTORY_FILE)


def find_run(history: dict[str, Any], date: str) -> dict[str, Any] | None:
    for run in reversed(history["runs"]):
        if run.get("date") == date:
            return run
    return None


def upsert_run(history: dict[str, Any], date: str, **fields: Any) -> dict[str, Any]:
    run = find_run(history, date)
    if run is None:
        run = {"date": date, "created_at": now_iso()}
        history["runs"].append(run)
    run.update(fields)
    return run


def pick_topic(history: dict[str, Any]) -> dict[str, str]:
    """优先从未用过的选题里按顺序取；全部用过就取最久以前用过的。"""
    used_at: dict[str, str] = {}
    for run in history["runs"]:
        tid = run.get("topic_id")
        if tid:
            used_at[tid] = run.get("created_at", "")
    unused = [t for t in TOPICS if t["id"] not in used_at]
    if unused:
        return unused[0]
    return min(TOPICS, key=lambda t: used_at.get(t["id"], ""))


def recent_titles(history: dict[str, Any], limit: int = 12) -> list[str]:
    titles: list[str] = []
    for run in history["runs"][-limit:]:
        title = run.get("content_title") or run.get("title")
        if title:
            titles.append(title)
    return titles
