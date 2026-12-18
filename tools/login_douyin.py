#!/usr/bin/env python3
"""扫码登录抖音创作者中心，并保存登录状态到 profile/douyin。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
except Exception:
    pass


def main() -> int:
    try:
        from app.config import load_config
        from app.publisher import ensure_login_flow, PublishError
    except Exception as exc:
        print(f"导入失败：{exc}\n请先在项目目录运行 tools\\setup.ps1 安装依赖。")
        return 1

    cfg = load_config()
    try:
        ok = ensure_login_flow(cfg)
    except PublishError as exc:
        print(f"登录流程失败：{exc}")
        return 1
    except ModuleNotFoundError as exc:
        print(f"缺少依赖：{exc}\n请运行：.venv\\Scripts\\python.exe -m pip install -r requirements.txt")
        return 1
    except Exception as exc:
        print(f"登录流程出错：{type(exc).__name__}: {exc}")
        return 1
    if ok:
        print("抖音登录成功，登录状态已保存。现在可以运行 agent.py rehearse 或 agent.py run 执行发布流程。")
        return 0
    print("没有检测到登录成功（等待超时）。请关掉浏览器窗口后重新运行本工具。")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
