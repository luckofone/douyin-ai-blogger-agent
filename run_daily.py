#!/usr/bin/env python3
"""每日流水线：选题 -> 生成文案 -> 渲染 8 张卡片 -> 自动定时发布到抖音。

常用命令：
    .venv\\Scripts\\python.exe run_daily.py                 # 默认 scheduled：填好发布页，等到 19:00 自动点“发布”
    .venv\\Scripts\\python.exe run_daily.py --mode auto     # 填好后立即自动点“发布”（测试用）
    .venv\\Scripts\\python.exe run_daily.py --no-publish    # 只生成，不打开浏览器
    .venv\\Scripts\\python.exe run_daily.py --manual        # 不启动浏览器：复制文案 + 打开图片目录
    .venv\\Scripts\\python.exe run_daily.py --publish-only  # 复用当天已生成的内容，只走发布
    .venv\\Scripts\\python.exe run_daily.py --force         # 强制重新生成（可能重复发布，慎用）
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import publisher  # noqa: E402
from app.config import get_api_key, load_config, project_path  # noqa: E402
from app.generator import generate_content  # noqa: E402
from app.notifier import notify  # noqa: E402
from app.renderer import render_all  # noqa: E402
from app.state import (  # noqa: E402
    find_run,
    load_history,
    now_iso,
    pick_topic,
    recent_titles,
    save_history,
    today_str,
    upsert_run,
)
from app.timing import planned_publish_at  # noqa: E402

log = logging.getLogger("run_daily")


def setup_logging(date_str: str) -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass
    fmt = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in list(root.handlers):
        root.removeHandler(handler)
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)
    root.addHandler(console)
    log_dir = ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(log_dir / f"{date_str}.log", encoding="utf-8")
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)
    # 降低第三方库噪音
    logging.getLogger("urllib3").setLevel(logging.WARNING)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AI 每日一课：生成图文并自动定时发布到抖音（默认 18:30 打开、19:00 自动发布）")
    parser.add_argument("--date", default=None, help="日期 YYYY-MM-DD，默认今天")
    parser.add_argument("--force", action="store_true", help="已发布也强制重新生成/重新发布")
    parser.add_argument("--no-publish", action="store_true", help="只生成和渲染，不发布")
    parser.add_argument("--publish-only", action="store_true", help="复用当天已生成内容，只执行发布")
    parser.add_argument("--manual", action="store_true", help="不启动浏览器：复制文案并打开图片文件夹")
    parser.add_argument(
        "--mode",
        choices=["semi", "auto", "scheduled"],
        default=None,
        help="覆盖配置里的 publish_mode：scheduled=等到计划时间自动点发布（默认），semi=人工点发布，auto=立即自动点发布",
    )
    parser.add_argument(
        "--publish-at",
        metavar="HH:MM",
        default=None,
        help="scheduled 模式下的自动发布时间，默认读取 config.json 的 schedule.publish_time（19:00）",
    )
    parser.add_argument("--rehearse", action="store_true", help="演练：自动选图并填好发布页，但绝不点击发布，截图后关闭浏览器")
    return parser.parse_args(argv)


def _resolve_date(value: str | None) -> str:
    if not value:
        return today_str()
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d")
    except ValueError as exc:
        raise SystemExit(f"日期格式不对：{value}，应为 YYYY-MM-DD") from exc
    if parsed.strftime("%Y-%m-%d") != value:
        raise SystemExit(f"日期无效：{value}")
    return value


def _rel(path: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(ROOT)).replace("\\", "/")
    except Exception:
        return str(path)


def _run_label(run: dict[str, Any] | None) -> str:
    if not run:
        return ""
    return str(run.get("content_title") or run.get("title") or "")


def _print_content(content: dict[str, Any], images: list[Path]) -> None:
    print("\n" + "=" * 56)
    print(f"标题：{content.get('title', '')}")
    print(f"主题：{content.get('topic_title', '')}（{content.get('category', '')}）")
    print(f"卡片：{len(images)} 张")
    print(f"正文：{content.get('caption', '')}")
    print("话题：" + " ".join(content.get("hashtags", [])))
    print("=" * 56 + "\n")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    date_str = _resolve_date(args.date)
    setup_logging(date_str)
    cfg = load_config()
    out_dir = project_path("outputs") / date_str
    history = load_history()
    run = find_run(history, date_str)

    if run and run.get("status") == "published" and not args.force:
        log.info("%s 的图文已经发布过（《%s》），本次跳过。确需重做请加 --force。", date_str, _run_label(run))
        return 0

    content: dict[str, Any] | None = None
    images: list[Path] = []

    try:
        if args.publish_only:
            if not run or not run.get("content"):
                log.error("--publish-only 需要当天已生成的内容，但没有找到 %s 的记录。请先运行一次生成。", date_str)
                return 1
            content = run["content"]
            images = [project_path(p) for p in run.get("images", [])]
            if not images or any(not p.exists() for p in images):
                log.info("本地图片缺失或记录不完整，使用已保存的文案重新渲染。")
                images = render_all(cfg, content, date_str, out_dir)
                upsert_run(
                    history, date_str,
                    images=[_rel(p) for p in images],
                    out_dir=_rel(out_dir),
                    updated_at=now_iso(),
                )
                save_history(history)
            log.info("复用 %s 已生成的内容（《%s》）。", date_str, content.get("title", ""))
        else:
            reusable = bool(
                run and run.get("content") and run.get("images") and not args.force
            )
            if reusable:
                content = run["content"]
                images = [project_path(p) for p in run.get("images", [])]
                if not images or any(not p.exists() for p in images):
                    log.info("记录中的图片文件缺失，重新渲染。")
                    images = render_all(cfg, content, date_str, out_dir)
                else:
                    log.info("复用 %s 已生成的图文（《%s》）。", date_str, content.get("title", ""))
            else:
                if not get_api_key(cfg):
                    log.warning("未配置 DEEPSEEK_API_KEY，本次使用内置备用模板生成内容。")
                topic = pick_topic(history)
                recent = recent_titles(history)
                log.info("选题：%s（%s）", topic["title"], topic["category"])
                content, generator, note = generate_content(cfg, topic, recent, date_str)
                if generator == "fallback" and note:
                    log.warning("文案使用备用模板：%s", note)
                log.info("文案生成完成：方式=%s，标题=《%s》", generator, content.get("title", ""))
                images = render_all(cfg, content, date_str, out_dir)
                log.info("渲染完成：%d 张 -> %s", len(images), out_dir)

            upsert_run(
                history,
                date_str,
                status="rendered",
                topic_id=content.get("topic_key"),
                content_title=content.get("title"),
                category=content.get("category"),
                generator=content.get("generator"),
                content=content,
                images=[_rel(p) for p in images],
                out_dir=_rel(out_dir),
                updated_at=now_iso(),
            )
            save_history(history)

        _print_content(content, images)

        if args.no_publish:
            log.info("已按 --no-publish 跳过发布。图片目录：%s", out_dir)
            return 0

        if args.manual:
            log.info("手动模式：复制文案并打开图片文件夹，不启动浏览器。")
            manual = publisher.prepare_manual(cfg, content, out_dir, images)
            upsert_run(
                history, date_str,
                status="manual_required",
                manual=manual,
                publish={"status": "manual_required", "message": "用户选择了手动模式（--manual）"},
                updated_at=now_iso(),
            )
            save_history(history)
            notify(cfg, "今日图文已备好", f"《{content.get('title', '')}》文案已复制到剪贴板，图片文件夹已打开，请到抖音手动发布。")
            print("已准备好：文案在剪贴板，图片文件夹已打开。请到抖音创作者中心手动发布。")
            return 0

        mode = (args.mode or str(cfg["douyin"].get("publish_mode", "semi"))).lower()
        if mode not in ("semi", "auto", "scheduled"):
            log.warning("配置里的发布模式 %r 不认识，改用 scheduled。", mode)
            mode = "scheduled"
        publish_at: datetime | None = None
        if mode == "scheduled":
            try:
                publish_at = planned_publish_at(cfg, date_str, args.publish_at)
            except ValueError as exc:
                log.error("定时发布配置有误：%s", exc)
                return 1
            if not args.rehearse:
                wait_minutes = (publish_at - datetime.now()).total_seconds() / 60
                max_wait = int(cfg.get("schedule", {}).get("max_wait_minutes", 240))
                if wait_minutes > max_wait:
                    msg = (
                        f"距离计划发布时间 {publish_at.strftime('%H:%M')} 还有约 {wait_minutes / 60:.1f} 小时，"
                        f"超过本次允许等待的 {max_wait} 分钟。图文已经生成，但这次不打开浏览器。"
                        "请在 18:30 左右运行（任务计划会自动运行），或加 --mode auto 立即发布。"
                    )
                    log.warning("%s", msg)
                    upsert_run(
                        history,
                        date_str,
                        status="rendered",
                        publish={
                            "status": "scheduled_too_early",
                            "message": msg,
                            "planned_publish_at": publish_at.isoformat(timespec="seconds"),
                        },
                        updated_at=now_iso(),
                    )
                    save_history(history)
                    notify(cfg, "图文已生成，未到发布窗口", msg)
                    print(msg)
                    return 2
            log.info("定时自动发布：计划在 %s 自动点击“发布”。", publish_at.strftime("%Y-%m-%d %H:%M"))
            log.info("开始定时自动发布（模式=scheduled）……浏览器窗口打开后请保持开机，不要关闭窗口。")
        else:
            log.info("开始发布到抖音（模式=%s）……浏览器窗口打开后请按提示操作。", mode)
        result = publisher.publish_to_douyin(
            cfg, content, images, date_str, mode=mode, notify=notify, rehearse=args.rehearse, publish_at=publish_at
        )
        status = str(result.get("status", "failed"))
        message = str(result.get("message", ""))
        log.info("发布结果：%s —— %s", status, message)

        if status == "rehearsed":
            upsert_run(
                history, date_str,
                status="rendered",
                rehearse=result,
                updated_at=now_iso(),
            )
            save_history(history)
            print("演练完成：已自动选图并填好标题、正文、话题，未点击发布。")
            if result.get("ready_screenshot"):
                print(f"发布页截图：{result['ready_screenshot']}")
            if mode == "scheduled" and result.get("scheduled_publish_at"):
                print(f"计划自动发布时间：{result['scheduled_publish_at']}（演练不会等待到该时间）")
            return 0

        if status == "published":
            upsert_run(
                history, date_str,
                status="published",
                published_at=now_iso(),
                publish=result,
                updated_at=now_iso(),
            )
            save_history(history)
            notify(cfg, "今日图文已发布", f"《{content.get('title', '')}》已成功发布到抖音。")
            print(f"发布成功：《{content.get('title', '')}》")
            return 0

        # 没有确认发布成功：复制文案 + 打开图片目录，方便手动补发
        log.warning("未确认发布成功（%s），准备手动兜底材料。", status)
        manual = publisher.prepare_manual(cfg, content, out_dir, images)
        upsert_run(
            history, date_str,
            status=status,
            publish=result,
            manual=manual,
            updated_at=now_iso(),
        )
        save_history(history)
        if status == "not_logged_in":
            notify(
                cfg,
                "抖音未登录，今日图文需手动发布",
                f"《{content.get('title', '')}》文案已复制到剪贴板，图片文件夹已打开。请先运行 tools\\login_douyin.py 扫码登录，再到抖音发布；或登录后运行 --publish-only 自动填表。",
            )
            print("未登录抖音：文案已复制、图片文件夹已打开。先运行 tools/login_douyin.py 扫码登录，再手动发布或运行 --publish-only。")
        elif status == "timeout":
            notify(
                cfg,
                "未检测到发布成功，请确认",
                f"《{content.get('title', '')}》等待超时。请到抖音创作者中心确认是否已发出；若没有，文案已复制到剪贴板。",
            )
            print("等待发布超时：请到抖音创作者中心确认作品是否已发出。")
        else:
            notify(
                cfg,
                "今日自动发布失败，需手动处理",
                f"《{content.get('title', '')}》自动发布未完成：{message[:160]}。文案已复制到剪贴板，图片文件夹已打开。",
            )
            print(f"自动发布未完成：{message}\n文案已复制到剪贴板，图片文件夹已打开，可手动发布。")
        return 2

    except Exception as exc:
        log.exception("每日任务执行失败")
        try:
            upsert_run(history, date_str, status="failed", error=f"{type(exc).__name__}: {exc}", updated_at=now_iso())
            save_history(history)
        except Exception:
            pass
        try:
            notify(cfg, "AI 博主每日任务失败", f"{date_str} 任务失败：{type(exc).__name__}: {str(exc)[:160]}")
        except Exception:
            pass
        print(f"任务失败：{type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
