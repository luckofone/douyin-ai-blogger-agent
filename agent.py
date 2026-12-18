#!/usr/bin/env python3
"""AI 每日一课 · 抖音 AI 博主 Agent（统一入口）。

把「选题 -> DeepSeek 写文案 -> 渲染 8 张图文卡片 -> 18:30 打开发布页 -> 19:00 自动发布」
和登录、状态、环境诊断、Windows 计划任务管理整合到同一个 agent 命令里。
"""
from __future__ import annotations

import logging
import os
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

AGENT_NAME = "douyin-ai-blogger-agent"
VERSION = "1.0.0"


def _fix_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


def print_help() -> None:
    print(
        f"""{AGENT_NAME} v{VERSION} —— 抖音 AI 博主自动运营 Agent

用法:
  python agent.py run [选项]              每日完整流程（默认 scheduled：18:30 打开填表，19:00 自动发布）
  python agent.py generate [选项]         只生成图文，不发布（= run --no-publish）
  python agent.py rehearse [选项]         填好发布页并截图，但绝不点击发布（= run --rehearse）
  python agent.py publish [选项]          复用当天已生成内容，只走发布（= run --publish-only）
  python agent.py login                   扫码登录抖音创作者中心，保存登录态
  python agent.py status [--limit N]      查看最近的发布记录与当前计划
  python agent.py doctor                  检查 Python 依赖、API Key、登录态、浏览器、定时任务
  python agent.py schedule install        注册 Windows 每日 18:30 计划任务（19:00 自动发布）
  python agent.py schedule status         查看计划任务状态
  python agent.py schedule uninstall      移除计划任务
  python agent.py version                 显示版本

常用示例:
  .venv\\Scripts\\python.exe agent.py generate --date 2026-12-20
  .venv\\Scripts\\python.exe agent.py rehearse --date 2026-12-20
  .venv\\Scripts\\python.exe agent.py run --mode auto
  .venv\\Scripts\\python.exe agent.py run --publish-at 19:00
  .venv\\Scripts\\python.exe agent.py schedule install

说明:
  * 抖音原生「定时发布」要求至少提前 2 小时，18:30 启动无法原生定时到 19:00；
    因此 scheduled 模式会在 18:30 自动打开并填好发布页，等到 19:00 自动点击“发布”。
  * 到点时请保持电脑开机、当前 Windows 用户已登录且不要关闭浏览器窗口；
    如果弹出安全验证/短信验证，需要你手动完成，脚本不会绕过验证。
  * 详细选项：python agent.py run --help
"""
    )


def _powershell() -> str:
    return "powershell.exe"


def cmd_login(args: list[str]) -> int:
    if args and args[0] in ("-h", "--help"):
        print("用法: python agent.py login\n打开抖音创作者中心，用抖音 App 扫码登录，登录态保存在 profile/douyin。")
        return 0
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
    from app import publisher
    from app.config import load_config

    cfg = load_config()
    try:
        ok = publisher.ensure_login_flow(cfg)
    except publisher.PublishError as exc:
        print(f"登录流程失败：{exc}")
        return 1
    except ModuleNotFoundError as exc:
        print(f"缺少依赖：{exc}\n请先运行：powershell -ExecutionPolicy Bypass -File tools\\setup.ps1")
        return 1
    except Exception as exc:
        print(f"登录流程出错：{type(exc).__name__}: {exc}")
        return 1
    if ok:
        print("抖音登录成功，登录状态已保存到 profile/douyin。")
        return 0
    print("没有检测到登录成功（等待超时）。请关闭浏览器窗口后重新运行：python agent.py login")
    return 1


def cmd_status(args: list[str]) -> int:
    limit = 7
    i = 0
    while i < len(args):
        if args[i] in ("-h", "--help"):
            print("用法: python agent.py status [--limit N]")
            return 0
        if args[i] == "--limit" and i + 1 < len(args):
            try:
                limit = max(1, int(args[i + 1]))
            except ValueError:
                print("--limit 需要整数")
                return 2
            i += 2
            continue
        print(f"未知参数：{args[i]}")
        return 2

    from app.config import get_api_key, load_config
    from app.state import find_run, load_history, today_str

    cfg = load_config()
    schedule = cfg.get("schedule", {})
    history = load_history()
    runs = history.get("runs", [])[-limit:]
    today = today_str()
    print(f"{AGENT_NAME} v{VERSION}")
    print(f"项目目录：{ROOT}")
    print(f"发布模式：{cfg['douyin'].get('publish_mode', 'semi')}")
    print(f"计划任务：每天 {schedule.get('time', '18:30')} 启动，{schedule.get('publish_time', '19:00')} 自动发布（任务名 {schedule.get('task_name', 'DouyinAIBloggerDaily')}）")
    print(f"DeepSeek API Key：{'已配置' if get_api_key(cfg) else '未配置（将使用备用模板）'}")
    print(f"今日（{today}）：{_run_line(find_run(history, today)) if find_run(history, today) else '暂无记录'}")
    print(f"\n最近 {len(runs)} 条记录：")
    if not runs:
        print("  （暂无）")
    for run in runs:
        print("  " + _run_line(run))
    return 0


def _run_line(run: dict) -> str:
    date = run.get("date", "?")
    status = run.get("status", "?")
    title = run.get("content_title") or run.get("title") or ""
    generator = run.get("generator") or ""
    published_at = run.get("published_at") or ""
    parts = [str(date), str(status)]
    if generator:
        parts.append(str(generator))
    if title:
        parts.append(f"《{title}》")
    if published_at:
        parts.append(f"发布于 {published_at}")
    return " | ".join(parts)


def _task_status(task_name: str) -> str | None:
    """Query the Windows scheduled task.

    Some restricted terminals (for example low-integrity sandboxes) cannot reach
    the Task Scheduler API through a child process. In that case fall back to
    reading the task definition XML from C:\\Windows\\System32\\Tasks.
    """
    safe = task_name.replace("'", "''")
    ps = (
        f"$t = Get-ScheduledTask -TaskName '{safe}' -ErrorAction SilentlyContinue; "
        "if ($t) { $i = Get-ScheduledTaskInfo -TaskName '" + safe + "'; "
        "Write-Output ('STATE=' + $t.State); "
        "Write-Output ('NEXT=' + $i.NextRunTime); "
        "Write-Output ('LAST=' + $i.LastRunTime); "
        "Write-Output ('RESULT=' + $i.LastTaskResult) } else { Write-Output 'STATE=NOT_INSTALLED' }"
    )
    try:
        proc = subprocess.run(
            [_powershell(), "-NoProfile", "-NonInteractive", "-Command", ps],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            cwd=str(ROOT),
        )
    except Exception as exc:
        return f"无法查询计划任务：{exc}"
    out = (proc.stdout or "").strip()
    if "STATE=" in out and "STATE=NOT_INSTALLED" not in out:
        return out
    fallback = _task_status_from_xml(task_name)
    if fallback:
        return fallback
    return out or (proc.stderr or "").strip() or "未获取到状态"


_TASK_NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}


def _task_status_from_xml(task_name: str) -> str | None:
    root_dir = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "Tasks"
    path = root_dir.joinpath(*[p for p in task_name.lstrip("\\").split("\\") if p])
    if not path.exists():
        return None
    try:
        data = path.read_text(encoding="utf-16", errors="replace")
        root = ET.fromstring(data)
    except Exception:
        return None

    enabled_el = root.find("t:Settings/t:Enabled", _TASK_NS)
    task_enabled = enabled_el is None or (enabled_el.text or "").strip().lower() == "true"
    trig_el = root.find("t:Triggers/t:CalendarTrigger", _TASK_NS)
    trig_enabled = trig_el is not None and (
        (trig_el.findtext("t:Enabled", default="true", namespaces=_TASK_NS) or "").strip().lower() == "true"
    )
    state = "READY" if (task_enabled and trig_enabled) else "DISABLED"
    lines = [f"STATE={state}"]

    next_text = "unknown"
    start = trig_el.findtext("t:StartBoundary", default="", namespaces=_TASK_NS) if trig_el is not None else ""
    if start:
        try:
            start_dt = datetime.fromisoformat(start.replace("Z", "+00:00")).astimezone()
            now = datetime.now(start_dt.tzinfo)
            candidate = start_dt.replace(year=now.year, month=now.month, day=now.day)
            if candidate <= now or candidate < start_dt:
                candidate += timedelta(days=1)
            if candidate < start_dt:
                candidate = start_dt
            next_text = candidate.strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            pass
    lines.append(f"NEXT={next_text}")
    lines.append("LAST=unknown")
    lines.append("RESULT=unknown")
    desc = root.findtext("t:RegistrationInfo/t:Description", default="", namespaces=_TASK_NS)
    if desc:
        lines.append("DESCRIPTION=" + " ".join(desc.split()))
    command = root.findtext("t:Actions/t:Exec/t:Command", default="", namespaces=_TASK_NS)
    arguments = root.findtext("t:Actions/t:Exec/t:Arguments", default="", namespaces=_TASK_NS)
    if command:
        lines.append("ACTION=" + " ".join(f"{command} {arguments}".split()))
    lines.append("SOURCE=task_xml（当前环境无法通过任务计划 API 查询，已读取任务定义文件）")
    return "\n".join(lines)


def cmd_doctor(args: list[str]) -> int:
    if args and args[0] in ("-h", "--help"):
        print("用法: python agent.py doctor\n检查依赖、API Key、浏览器、抖音登录态与 Windows 计划任务。")
        return 0
    from importlib import metadata

    from app.config import ROOT as APP_ROOT, get_api_key, load_config, project_path

    cfg = load_config()
    problems = 0
    print(f"{AGENT_NAME} v{VERSION} 环境诊断")
    print(f"Python: {sys.version.split()[0]} ({platform.system()} {platform.release()})")
    print(f"项目目录: {APP_ROOT}")

    def package_line(label: str, dist: str, module: str) -> None:
        nonlocal problems
        try:
            __import__(module)
            try:
                ver = metadata.version(dist)
            except Exception:
                ver = "已安装"
            print(f"[OK]   {label}: {ver}")
        except Exception as exc:
            problems += 1
            print(f"[缺失] {label}: {exc}")

    package_line("Pillow", "pillow", "PIL")
    package_line("Playwright", "playwright", "playwright")
    print(f"[{'OK' if get_api_key(cfg) else '警告'}] DeepSeek API Key: {'已配置' if get_api_key(cfg) else '未配置（.env 中设置 DEEPSEEK_API_KEY）'}")
    if not get_api_key(cfg):
        problems += 1

    candidate_browsers = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft/Edge/Application/msedge.exe",
    ]
    found = [str(p) for p in candidate_browsers if p.exists()]
    if found:
        print(f"[OK]   浏览器: {found[0]}" + (f"（另有 {len(found) - 1} 个）" if len(found) > 1 else ""))
    else:
        problems += 1
        print("[缺失] 未找到 Chrome/Edge，请安装其一")

    profile_dir = project_path(cfg["douyin"].get("user_data_dir", "profile/douyin"))
    profile_ok = profile_dir.exists() and any(profile_dir.iterdir())
    print(f"[{'OK' if profile_ok else '警告'}] 抖音登录态目录: {profile_dir}（{'已有数据' if profile_ok else '不存在/为空，请运行 agent.py login 扫码'}）")
    if not profile_ok:
        problems += 1

    from app.state import find_run, load_history, today_str

    history = load_history()
    today_run = find_run(history, today_str())
    print(f"[信息] 历史记录: {len(history.get('runs', []))} 条；今日: {_run_line(today_run) if today_run else '暂无'}")
    print(f"[信息] 发布模式: {cfg['douyin'].get('publish_mode', 'semi')}；计划: 每天 {cfg.get('schedule', {}).get('time', '18:30')} 启动 -> {cfg.get('schedule', {}).get('publish_time', '19:00')} 自动发布")
    task_name = str(cfg.get("schedule", {}).get("task_name", "DouyinAIBloggerDaily"))
    task_info = _task_status(task_name)
    task_missing = (not task_info) or ("NOT_INSTALLED" in task_info) or ("DISABLED" in task_info)
    if task_missing:
        problems += 1
    print(f"[{'警告' if task_missing else 'OK'}]   计划任务 {task_name}:\n  " + (task_info or "未获取到状态").replace("\n", "\n  "))
    print(f"\n诊断完成：{'全部关键项就绪' if problems == 0 else f'有 {problems} 项需要处理'}")
    return 0 if problems == 0 else 1


def cmd_schedule(args: list[str]) -> int:
    if not args or args[0] in ("-h", "--help"):
        print("用法: python agent.py schedule install|status|uninstall [--time HH:MM] [--task-name NAME]")
        return 0
    action, rest = args[0], args[1:]
    if action == "status":
        from app.config import load_config

        cfg = load_config()
        task_name = str(cfg.get("schedule", {}).get("task_name", "DouyinAIBloggerDaily"))
        info = _task_status(task_name)
        print(f"计划任务 {task_name}:")
        print(info or "未获取到状态")
        return 0
    if action not in ("install", "uninstall"):
        print(f"未知 schedule 子命令：{action}")
        return 2
    script = ROOT / "tools" / ("install_schedule.ps1" if action == "install" else "uninstall_schedule.ps1")
    cmd = [_powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)]
    if action == "install":
        i = 0
        while i < len(rest):
            if rest[i] == "--time" and i + 1 < len(rest):
                cmd += ["-Time", rest[i + 1]]
                i += 2
            elif rest[i] == "--task-name" and i + 1 < len(rest):
                cmd += ["-TaskName", rest[i + 1]]
                i += 2
            else:
                print(f"未知参数：{rest[i]}")
                return 2
    proc = subprocess.run(cmd, cwd=str(ROOT))
    if proc.returncode != 0:
        script_name = script.name
        print(
            "\n提示：如果当前终端是受限/低完整性环境（例如某些沙箱或代理工具），"
            "Windows 计划任务接口会被拒绝（常见报错：拒绝访问 / The system cannot find the path specified）。\n"
            "请直接打开普通的 PowerShell 窗口，进入项目目录后运行：\n"
            f"  powershell -ExecutionPolicy Bypass -File tools\\{script_name}\n"
            "然后重新执行 python agent.py schedule status 查看状态。"
        )
    return proc.returncode


def main(argv: list[str] | None = None) -> int:
    _fix_console()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        print_help()
        return 0
    cmd, rest = args[0], args[1:]
    if cmd in ("version", "--version", "-V"):
        print(f"{AGENT_NAME} {VERSION}")
        return 0
    if cmd == "run":
        from run_daily import main as run_main

        return run_main(rest)
    if cmd in ("generate", "rehearse", "publish", "manual"):
        from run_daily import main as run_main

        prefix = {
            "generate": ["--no-publish"],
            "rehearse": ["--rehearse"],
            "publish": ["--publish-only"],
            "manual": ["--manual"],
        }[cmd]
        return run_main(prefix + rest)
    if cmd == "login":
        return cmd_login(rest)
    if cmd == "status":
        return cmd_status(rest)
    if cmd == "doctor":
        return cmd_doctor(rest)
    if cmd == "schedule":
        return cmd_schedule(rest)
    print(f"未知命令：{cmd}\n")
    print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
