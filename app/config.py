"""读取配置与本地 .env。"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "config.json"
ENV_FILE = ROOT / ".env"


def load_env(path: Path | None = None) -> dict[str, str]:
    """解析简单的 KEY=VALUE 形式 .env，不依赖第三方库。"""
    path = path or ENV_FILE
    result: dict[str, str] = {}
    if not path.exists():
        return result
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        result[key] = value
    return result


def load_config(path: Path | None = None) -> dict[str, Any]:
    path = path or CONFIG_FILE
    cfg = json.loads(path.read_text(encoding="utf-8"))
    env = load_env()
    # 系统环境变量优先于 .env
    for key in ("DEEPSEEK_API_KEY", "DEEPSEEK_MODEL", "DEEPSEEK_BASE_URL"):
        if os.environ.get(key):
            env[key] = os.environ[key]
    cfg["env"] = env
    if cfg["env"].get("DEEPSEEK_MODEL"):
        cfg["deepseek"]["model"] = cfg["env"]["DEEPSEEK_MODEL"]
    if cfg["env"].get("DEEPSEEK_BASE_URL"):
        cfg["deepseek"]["base_url"] = cfg["env"]["DEEPSEEK_BASE_URL"].rstrip("/")
    return cfg


def get_api_key(cfg: dict[str, Any]) -> str:
    key = (cfg.get("env", {}).get("DEEPSEEK_API_KEY") or "").strip()
    # 忽略 .env.example 里带过来的占位符，避免拿它去调用 DeepSeek 得到 401
    low = key.lower()
    if not key or "your" in low or "xxxx" in low or "替换" in key or "填写" in key:
        return ""
    return key


def project_path(value: str | Path) -> Path:
    """把 config 中的相对路径转成项目目录下的绝对路径。"""
    p = Path(value)
    return p if p.is_absolute() else (ROOT / p)
