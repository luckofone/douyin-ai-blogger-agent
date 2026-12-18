"""Windows 桌面通知（基于 PowerShell NotifyIcon），不依赖第三方库。"""
from __future__ import annotations

import base64
import logging
import os
import subprocess
import sys
from typing import Any

log = logging.getLogger("douyin_ai_blogger.notifier")

# 子进程运行 10 秒让气泡显示出来，然后自动退出；主流程不等待它
_PS_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$notify = New-Object System.Windows.Forms.NotifyIcon
$notify.Icon = [System.Drawing.SystemIcons]::Information
$notify.BalloonTipTitle = $env:DAILY_AI_TITLE
$notify.BalloonTipText = $env:DAILY_AI_TEXT
$notify.Visible = $true
$notify.ShowBalloonTip(10000)
Start-Sleep -Seconds 10
$notify.Dispose()
"""


def notify(cfg: dict[str, Any] | None, title: str, message: str) -> bool:
    """弹出 Windows 桌面通知；失败只记录日志，不影响主流程。"""
    title = str(title or "")[:64]
    message = str(message or "")[:240]
    log.info("通知：%s | %s", title, message)
    if sys.platform != "win32":
        return False
    try:
        env = os.environ.copy()
        env["DAILY_AI_TITLE"] = title
        env["DAILY_AI_TEXT"] = message
        encoded = base64.b64encode(_PS_SCRIPT.encode("utf-16le")).decode("ascii")
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-EncodedCommand",
                encoded,
            ],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=creationflags,
        )
        return True
    except Exception as exc:  # 通知失败不应影响发布
        log.debug("桌面通知失败：%s", exc)
        return False


def noop_notify(cfg: dict[str, Any] | None, title: str, message: str) -> bool:
    log.info("通知（已静音）：%s | %s", title, message)
    return True
