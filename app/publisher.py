"""抖音图文半自动发布。

流程（选择器参考 2026-09 社区实测，平台改版后可能需要调整）：
1. 用本机 Chrome/Edge 的独立用户目录打开创作者中心（首次需扫码登录，登录态会保留）；
2. 打开上传页 -> 点“发布图文” -> 选择全部图片；
3. 等进入 content/post/image 页面 -> 填标题、描述、话题；
4. semi 模式：通知用户，由用户在浏览器里核对后点“发布”，脚本等待并检测结果；
   auto 模式：立即自己点一次“发布”（遇到验证码/验证仍由用户处理）；
   scheduled 模式：填好并截图后等待到计划时间（默认 19:00）自动点“发布”；
   抖音原生「定时发布」要求至少提前 2 小时，若任务 18:30 启动无法原生定时到 19:00，
   所以采用“18:30 打开并填好 -> 等 19:00 自动点击发布”的方式；
5. 检测到跳转 content/manage 或“发布成功”即认为已发布。
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .config import project_path
from .notifier import notify as default_notify

log = logging.getLogger("douyin_ai_blogger.publisher")

HOME_URL = "https://creator.douyin.com/"
UPLOAD_URL = "https://creator.douyin.com/creator-micro/content/upload"
IMAGE_UPLOAD_URL = "https://creator.douyin.com/creator-micro/content/upload?default-tab=3"
POST_IMAGE_PART = "/creator-micro/content/post/image"
MANAGE_PART = "/creator-micro/content/manage"
MAX_TITLE = 20
MAX_DESC = 1000
MAX_TAGS = 5
MAX_IMAGES = 35

# 2026-12 实测新版页面占位符为“添加作品标题”，旧版/部分灰度版本为“填写作品标题”
TITLE_SELECTOR = 'input[placeholder*="作品标题"]'
EDITOR_SELECTOR = 'div.zone-container[contenteditable="true"]'
LOGIN_MARKERS = ("扫码登录", "验证码登录", "密码登录", "请先登录", "登录抖音")
VERIFY_MARKERS = ("安全验证", "身份验证", "请完成验证", "短信验证", "接收验证码", "拖动滑块")


class PublishError(RuntimeError):
    pass


class NotLoggedInError(PublishError):
    pass


def _setup_env() -> Path:
    """Playwright 默认把临时文件放到 %TEMP%，部分环境会 EPERM，这里改到项目内 data/tmp。
    必须在启动 Playwright 驱动进程之前调用（os.environ 会被子进程继承）。"""
    tmp = project_path("data/tmp")
    tmp.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = str(tmp)
    os.environ["TMP"] = str(tmp)
    return tmp


# 在模块导入时就改好 TEMP/TMP，确保任何调用方先启动 Playwright 驱动也不会用到受限的默认临时目录
_setup_env()


def _creationflags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


# ---------------------------------------------------------------------------
# 浏览器
# ---------------------------------------------------------------------------

def launch_context(pw, cfg: dict[str, Any], headless: bool = False):
    """启动持久化浏览器上下文，登录状态保存在 profile/douyin。"""
    _setup_env()
    d = cfg["douyin"]
    user_dir = project_path(d["user_data_dir"])
    user_dir.mkdir(parents=True, exist_ok=True)
    channels: list[str] = []
    preferred = (d.get("browser_channel") or "").strip()
    if preferred:
        channels.append(preferred)
    for ch in ("chrome", "msedge"):
        if ch not in channels:
            channels.append(ch)
    errors: list[str] = []
    for channel in channels:
        try:
            ctx = pw.chromium.launch_persistent_context(
                user_data_dir=str(user_dir),
                channel=channel,
                headless=headless,
                viewport={"width": 1440, "height": 960},
                locale="zh-CN",
                timezone_id="Asia/Shanghai",
                args=["--start-maximized"],
            )
            log.info("已启动浏览器：%s（用户目录 %s）", channel, user_dir)
            return ctx
        except Exception as exc:
            msg = str(exc)
            log.warning("启动浏览器 %s 失败：%s", channel, msg)
            if "ProcessSingleton" in msg or "already in use" in msg.lower() or "正在使用" in msg:
                raise PublishError(
                    "发布用的浏览器窗口已经打开（可能是上一次任务还在等待确认，或登录工具没有关闭）。"
                    "请先关闭那个 Chrome 窗口，再重新运行。"
                ) from exc
            errors.append(f"{channel}: {msg.splitlines()[0]}")
    raise PublishError("找不到可用的 Chrome 或 Edge，无法启动浏览器：" + " | ".join(errors))


def _pages(context) -> list:
    try:
        return [p for p in context.pages if not p.is_closed()]
    except Exception:
        return []


def _first_page(context):
    pages = _pages(context)
    if pages:
        return pages[0]
    return context.new_page()


def _is_logged_in(page) -> bool:
    try:
        if page is None or page.is_closed():
            return False
        url = page.url or ""
        if "/login" in url.lower():
            return False
        body = page.locator("body").inner_text(timeout=2500)
        if any(marker in body for marker in LOGIN_MARKERS):
            return False
        if "/creator-micro/" in url:
            return True
        return any(t in body for t in ("发布作品", "内容管理", "作品管理"))
    except Exception:
        return False


def find_logged_in_page(context):
    for page in _pages(context):
        if _is_logged_in(page):
            return page
    return None


def _wait_for_login(context, cfg: dict[str, Any], notify: Callable, timeout_minutes: int | None = None) -> bool:
    minutes = timeout_minutes if timeout_minutes is not None else int(cfg["douyin"].get("login_timeout_minutes", 10))
    deadline = time.time() + max(1, minutes) * 60
    last_report = 0.0
    while time.time() < deadline:
        if not _pages(context):
            return False
        if find_logged_in_page(context) is not None:
            time.sleep(1.5)
            return True
        if time.time() - last_report > 60:
            log.info("等待扫码登录中……（剩余约 %d 分钟）", int((deadline - time.time()) / 60) + 1)
            last_report = time.time()
        time.sleep(1.5)
    return False


def ensure_login_flow(cfg: dict[str, Any], notify: Callable = default_notify, headless: bool = False) -> bool:
    """打开创作者中心等待扫码登录（供 tools/login_douyin.py 使用）。"""
    from playwright.sync_api import sync_playwright

    _setup_env()
    with sync_playwright() as pw:
        context = launch_context(pw, cfg, headless=headless)
        try:
            page = _first_page(context)
            page.goto(UPLOAD_URL, wait_until="domcontentloaded", timeout=90000)
            time.sleep(2)
            if _is_logged_in(page):
                log.info("已经处于登录状态。")
                print("已经登录，不需要重新扫码。")
                return True
            msg = "请在弹出的浏览器窗口使用抖音 App 扫码登录（二维码在页面右侧）。登录成功后窗口会自动关闭。"
            log.info(msg)
            print(msg)
            notify(cfg, "请扫码登录抖音", "请在刚打开的浏览器里用抖音 App 扫码，登录成功后会自动继续。")
            ok = _wait_for_login(context, cfg, notify)
            if ok:
                print("登录成功，登录状态已保存到 profile/douyin。")
                log.info("登录成功。")
            else:
                print("等待登录超时，请重新运行登录工具。")
            time.sleep(1.5)
            return ok
        finally:
            try:
                context.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# 页面操作
# ---------------------------------------------------------------------------

def _visible_locator(locator, max_scan: int = 12):
    try:
        count = locator.count()
    except Exception:
        return None
    for i in range(min(count, max_scan)):
        el = locator.nth(i)
        try:
            if el.is_visible():
                return el
        except Exception:
            continue
    return None


def _open_image_text_tab(page) -> None:
    """在上传页切换到图文模式。页面若已处于图文模式则不强制点击。"""
    for locator in (
        page.get_by_text("发布图文", exact=True),
        page.get_by_role("tab", name=re.compile("图文")),
    ):
        el = _visible_locator(locator)
        if el is not None:
            try:
                el.click()
                page.wait_for_timeout(1200)
                log.info("已点击“发布图文”。")
                return
            except Exception as exc:
                log.debug("点击发布图文失败：%s", exc)
    # 没找到入口时，尝试直达图文上传地址
    if "default-tab=3" not in (page.url or ""):
        log.info("未找到“发布图文”入口，改为直接打开图文上传地址。")
        page.goto(IMAGE_UPLOAD_URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(1500)


def _open_upload_page(context, cfg: dict[str, Any], notify: Callable, page):
    d = cfg["douyin"]
    upload_url = d.get("upload_url") or UPLOAD_URL
    page.goto(upload_url, wait_until="domcontentloaded", timeout=90000)
    time.sleep(2.0)
    if _is_logged_in(page):
        return page
    log.warning("上传页显示登录界面，等待用户扫码登录。")
    notify(cfg, "需要扫码登录抖音", "抖音登录已过期，请在弹出的浏览器里扫码登录；登录后会自动继续发布流程。")
    if not _wait_for_login(context, cfg, notify):
        raise NotLoggedInError("等待扫码登录超时，未登录抖音创作者中心。")
    page = find_logged_in_page(context) or page
    page.goto(upload_url, wait_until="domcontentloaded", timeout=90000)
    time.sleep(2.0)
    if not _is_logged_in(page):
        raise NotLoggedInError("登录后仍无法进入抖音上传页。")
    return page


def _upload_images(page, images: list[Path]) -> None:
    selectors = [
        "div[class^='container'] input[accept*='image']",
        "input[accept*='image']",
        "input[type='file'][accept*='image']",
        "input[type='file']",
    ]
    deadline = time.time() + 60
    last_error = ""
    while time.time() < deadline:
        for selector in selectors:
            try:
                locator = page.locator(selector)
                if locator.count() == 0:
                    continue
                locator.first.set_input_files([str(p) for p in images])
                log.info("已选择 %d 张图片上传。", len(images))
                return
            except Exception as exc:
                last_error = str(exc).splitlines()[0]
        page.wait_for_timeout(700)
    raise PublishError(f"找不到图片上传控件，或上传失败：{last_error or '页面可能已改版'}")


def _wait_editor(page, timeout_seconds: int = 180) -> None:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        try:
            if any(t in page.locator("body").inner_text(timeout=1500) for t in ("上传失败", "格式不支持", "图片上传失败")):
                raise PublishError("抖音提示图片上传失败（请检查图片格式和大小）。")
        except PublishError:
            raise
        except Exception:
            pass
        try:
            title = page.locator(TITLE_SELECTOR).first
            if title.count() > 0 and title.is_visible():
                log.info("已进入图文发布编辑页：%s", page.url)
                return
        except Exception:
            pass
        page.wait_for_timeout(1000)
    raise PublishError("等待图文发布编辑页超时：图片可能还没上传完，或抖音页面结构已变化。")


def _wait_images_uploaded(page, count: int, timeout_seconds: int = 180) -> None:
    """进入编辑页时图片常常还在后台上传；等页面出现“已添加N张图片”再填表/发布。"""
    deadline = time.time() + timeout_seconds
    pattern = re.compile(rf"已添加\s*{count}\s*张图片")
    last_error = ""
    while time.time() < deadline:
        try:
            body = page.locator("body").inner_text(timeout=1500)
            if pattern.search(body):
                log.info("图片上传完成：已添加 %d 张图片。", count)
                return
            for mark in ("上传失败", "图片上传失败", "上传出错"):
                if mark in body:
                    raise PublishError(f"抖音提示图片上传异常（{mark}），请检查网络或图片后重试。")
        except PublishError:
            raise
        except Exception as exc:
            last_error = str(exc).splitlines()[0]
        page.wait_for_timeout(1000)
    raise PublishError(
        f"等待 {count} 张图片上传完成超时（{timeout_seconds} 秒），请检查网络或图片大小。{last_error}"
    )


def _fill_form(page, title: str, description: str, tags: list[str]) -> None:
    title_input = page.locator(TITLE_SELECTOR).first
    title_input.wait_for(state="visible", timeout=120000)
    title_input.click()
    title_input.fill(title[:MAX_TITLE])

    editor = page.locator(EDITOR_SELECTOR).first
    editor.wait_for(state="visible", timeout=60000)
    editor.click()
    page.keyboard.press("Control+A")
    page.keyboard.press("Delete")
    page.wait_for_timeout(200)
    if description:
        page.keyboard.type(description)
    for tag in tags:
        page.keyboard.type(" #" + tag)
        page.keyboard.press("Space")
        page.wait_for_timeout(200)
    page.keyboard.press("Escape")  # 收起话题下拉
    page.wait_for_timeout(250)
    try:
        # 点击表单标题让编辑器失焦，确保话题下拉收起、内容落盘
        page.get_by_text("基础信息", exact=True).first.click(timeout=2000)
        page.wait_for_timeout(300)
    except Exception:
        pass

    try:
        actual_title = title_input.input_value().strip()
        if actual_title != title[:MAX_TITLE]:
            log.warning("标题填入结果与预期不一致：%r", actual_title)
        editor_text = editor.inner_text().strip()
        log.info("已填标题《%s》，描述+话题共 %d 字。", title[:MAX_TITLE], len(editor_text))
    except Exception as exc:
        log.debug("检查填写结果失败：%s", exc)


def _click_publish_once(page) -> tuple[bool, str]:
    button = page.get_by_role("button", name="发布", exact=True)
    el = _visible_locator(button)
    if el is None:
        return False, "页面上没有找到“发布”按钮"
    try:
        el.scroll_into_view_if_needed()
    except Exception:
        pass
    try:
        if not el.is_enabled():
            return False, "“发布”按钮当前不可点击（可能内容还在校验，或必填项未完成）"
    except Exception:
        pass
    try:
        el.click(timeout=8000)
    except Exception as exc:
        return False, f"点击“发布”按钮失败：{str(exc).splitlines()[0]}"
    return True, "已点击发布"


def _confirm_publish_dialog(page) -> bool:
    """自动模式下，点击发布后若出现二次确认弹窗，点一次确认。"""
    page.wait_for_timeout(1500)
    for locator in (
        page.get_by_role("button", name="确认发布", exact=True),
        page.locator(".semi-modal").get_by_role("button", name="确认", exact=True),
        page.locator(".semi-modal").get_by_role("button", name="发布", exact=True),
        page.get_by_role("button", name="确定", exact=True),
    ):
        el = _visible_locator(locator)
        if el is not None:
            try:
                el.click()
                log.info("已点击发布确认弹窗。")
                return True
            except Exception:
                continue
    return False


def _screenshot(page, path: Path) -> str | None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(path), full_page=True)
        return str(path)
    except Exception as exc:
        log.debug("截图失败：%s", exc)
        return None


def _save_debug(page, out_dir: Path, stem: str) -> dict[str, str]:
    result: dict[str, str] = {}
    if page is None:
        return result
    shot = _screenshot(page, out_dir / f"{stem}.png")
    if shot:
        result["screenshot"] = shot
    try:
        html_text = page.content()
        html_path = out_dir / f"{stem}.html"
        html_path.write_text(html_text[:1_500_000], encoding="utf-8")
        result["html"] = str(html_path)
        result["url"] = page.url
    except Exception:
        pass
    return result


def _wait_for_result(context, page, cfg: dict[str, Any], notify: Callable, out_dir: Path) -> dict[str, Any]:
    minutes = int(cfg["douyin"].get("confirm_timeout_minutes", 240))
    deadline = time.time() + max(1, minutes) * 60
    notified_verify = False
    last_report = 0.0
    while time.time() < deadline:
        pages = _pages(context)
        if not pages:
            return {"status": "manual_required", "message": "浏览器窗口被关闭，未检测到发布成功。"}
        for current in pages:
            try:
                url = current.url or ""
                if MANAGE_PART in url:
                    time.sleep(1.2)
                    shot = _screenshot(current, out_dir / "published.png")
                    return {"status": "published", "message": "已检测到跳转到作品管理页，发布成功。", "screenshot": shot}
                body = current.locator("body").inner_text(timeout=1500)
                if any(t in body for t in ("发布成功", "作品已发布", "发布完成")):
                    time.sleep(1.2)
                    shot = _screenshot(current, out_dir / "published.png")
                    return {"status": "published", "message": "页面出现发布成功提示。", "screenshot": shot}
                if not notified_verify and any(t in body for t in VERIFY_MARKERS):
                    log.warning("检测到验证提示，等待用户手动处理。")
                    notify(cfg, "需要你手动完成验证", "抖音弹出了安全验证或短信验证，请在浏览器窗口中完成，脚本会继续等待发布结果。")
                    notified_verify = True
            except Exception as exc:
                log.debug("轮询发布结果：%s", exc)
        if time.time() - last_report > 300:
            left = int((deadline - time.time()) / 60)
            log.info("仍在等待发布完成（约剩 %d 分钟）……", max(0, left))
            last_report = time.time()
        time.sleep(2)
    if page is not None:
        _screenshot(page, out_dir / "publish_timeout.png")
    return {
        "status": "timeout",
        "message": f"等待 {minutes} 分钟仍未检测到发布成功，请打开抖音创作者中心确认作品是否已发出。",
    }


def _wait_until_publish_time(context, cfg: dict[str, Any], notify: Callable, target: datetime, title: str) -> dict[str, Any] | None:
    """等待到计划发布时间。返回 None 表示已到时间；返回 dict 表示需要提前结束的结果。"""
    if target <= datetime.now():
        return None
    notified = False
    last_report = 0.0
    while True:
        remaining = (target - datetime.now()).total_seconds()
        if remaining <= 0:
            return None
        pages = _pages(context)
        if not pages:
            return {
                "status": "manual_required",
                "message": "浏览器窗口在等待定时发布时被关闭，未自动发布。",
            }
        if not notified:
            try:
                body = pages[0].locator("body").inner_text(timeout=1500)
                if any(t in body for t in VERIFY_MARKERS) or any(t in body for t in LOGIN_MARKERS):
                    log.warning("等待定时发布期间检测到登录/验证提示，等待用户处理。")
                    notify(
                        cfg,
                        "等待发布期间需要你处理页面提示",
                        f"《{title}》将在 {target.strftime('%H:%M')} 自动发布，但页面上出现了登录失效或安全验证提示，请查看浏览器窗口并手动处理。",
                    )
                    notified = True
            except Exception:
                pass
        if time.time() - last_report > 300:
            log.info(
                "等待定时发布中：将在 %s 自动点击发布（约剩 %d 分钟）……",
                target.strftime("%H:%M"),
                max(0, int(remaining // 60)),
            )
            last_report = time.time()
        time.sleep(min(5.0, max(0.5, remaining)))


def _auto_publish_now(context, page, cfg: dict[str, Any], notify: Callable, title: str, timeout_seconds: int = 90) -> bool:
    """到了定时时间后自动点击一次“发布”；按钮暂不可用时会重试，并兼容用户手动点了发布的情况。"""
    deadline = time.time() + timeout_seconds
    reported_retry = False
    while time.time() < deadline:
        pages = _pages(context)
        if not pages:
            log.warning("自动点击发布时浏览器窗口已被关闭。")
            return False
        if page is None or page.is_closed():
            page = pages[0]
        try:
            url = page.url or ""
            body = page.locator("body").inner_text(timeout=1000)
            if MANAGE_PART in url or any(t in body for t in ("发布成功", "作品已发布", "发布完成")):
                log.info("检测到作品已发布，不再重复点击发布。")
                return True
        except Exception:
            pass
        clicked, msg = _click_publish_once(page)
        if clicked:
            _confirm_publish_dialog(page)
            log.info("已自动点击“发布”。")
            notify(cfg, "已自动点击发布", f"《{title}》已到定时发布时间，脚本已自动点击“发布”，正在确认发布结果。")
            return True
        if not reported_retry:
            log.info("暂未点击成功，稍后重试：%s", msg)
            reported_retry = True
        time.sleep(3)
    log.warning("自动点击“发布”重试超时，转为等待手动点击。")
    notify(
        cfg,
        "请手动点击发布",
        f"《{title}》已到定时发布时间，但脚本没能自动点击“发布”：可能按钮还在校验或页面已变化。请在浏览器窗口中点击“发布”，脚本会继续检测结果。",
    )
    return False


def _sanitize_text(value: str) -> str:
    value = str(value or "").replace("\r", " ")
    value = re.sub(r"\s*\n+\s*", " ", value)
    return re.sub(r"[ \t]{2,}", " ", value).strip()


def _normalize_tags(tags: Any) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for tag in tags or []:
        value = str(tag).strip().lstrip("#").strip()
        value = re.sub(r"\s+", "", value)
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
        if len(result) >= MAX_TAGS:
            break
    return result


def build_description(content: dict[str, Any]) -> tuple[str, list[str]]:
    caption = _sanitize_text(content.get("caption", ""))
    tags = _normalize_tags(content.get("hashtags", []))
    tag_text = " ".join(f"#{t}" for t in tags)
    if caption and tag_text:
        full_len = len(caption) + 2 + len(tag_text)
        if full_len > MAX_DESC:
            overflow = full_len - MAX_DESC
            caption = caption[: max(0, len(caption) - overflow - 1)].rstrip()
    return caption, tags


# ---------------------------------------------------------------------------
# 兜底：复制文案 + 打开图片文件夹
# ---------------------------------------------------------------------------

def _copy_to_clipboard(text: str) -> bool:
    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update()
        root.destroy()
        return True
    except Exception as exc:
        log.debug("tkinter 复制剪贴板失败：%s", exc)
    if sys.platform == "win32":
        try:
            env = os.environ.copy()
            env["DAILY_AI_CLIPBOARD"] = text
            subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", "Set-Clipboard -Value $env:DAILY_AI_CLIPBOARD"],
                env=env,
                timeout=15,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=_creationflags(),
            )
            return True
        except Exception as exc:
            log.debug("PowerShell 复制剪贴板失败：%s", exc)
    return False


def prepare_manual(cfg: dict[str, Any], content: dict[str, Any], out_dir: Path, images: list[Path] | None = None) -> dict[str, Any]:
    """自动流程走不通时，把发布文案复制到剪贴板并打开图片文件夹，方便手动发布。"""
    caption, tags = build_description(content)
    full_text = f"{caption}\n\n{' '.join('#' + t for t in tags)}".strip()
    copied = _copy_to_clipboard(full_text)
    folder = out_dir if images is None or not images else images[0].parent
    opened = False
    if sys.platform == "win32":
        try:
            os.startfile(str(folder))  # type: ignore[attr-defined]
            opened = True
        except Exception as exc:
            log.debug("打开图片文件夹失败：%s", exc)
    log.info("手动兜底：文案已复制=%s，已打开图片文件夹=%s（%s）", copied, opened, folder)
    return {
        "copied": copied,
        "folder_opened": opened,
        "folder": str(folder),
        "text": full_text,
    }


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------

def publish_to_douyin(
    cfg: dict[str, Any],
    content: dict[str, Any],
    images: list[Path],
    date_str: str,
    mode: str | None = None,
    notify: Callable = default_notify,
    headless: bool = False,
    rehearse: bool = False,
    publish_at: datetime | None = None,
) -> dict[str, Any]:
    """发布图文，返回 {status, message, ...}。
    status: published | timeout | manual_required | not_logged_in | failed | rehearsed
    rehearse=True 时只自动选图并填好发布页、截图，然后关闭浏览器，不点“发布”。
    """
    from playwright.sync_api import sync_playwright

    _setup_env()
    images = [Path(p).resolve() for p in images]
    for img in images:
        if not img.exists():
            raise PublishError(f"图片不存在：{img}")
        if img.suffix.lower() in (".webp", ".gif"):
            raise PublishError(f"抖音图文不支持 {img.suffix} 格式：{img.name}")
    if not 2 <= len(images) <= MAX_IMAGES:
        raise PublishError(f"抖音图文需要 2~{MAX_IMAGES} 张图片，当前 {len(images)} 张。")

    mode = (mode or cfg["douyin"].get("publish_mode") or "semi").lower()
    if mode not in ("semi", "auto", "scheduled"):
        mode = "semi"
    scheduled_target: datetime | None = None
    if mode == "scheduled":
        from .timing import planned_publish_at

        scheduled_target = publish_at or planned_publish_at(cfg, date_str)
        if scheduled_target.tzinfo is not None:
            scheduled_target = scheduled_target.astimezone().replace(tzinfo=None)

    raw_title = _sanitize_text(content.get("title", "")) or _sanitize_text(content.get("topic_title", "AI 每日一课"))
    title = raw_title[:MAX_TITLE]
    description, tags = build_description(content)
    out_dir = project_path("outputs") / date_str
    out_dir.mkdir(parents=True, exist_ok=True)
    log.info("开始发布：%s，标题《%s》，%d 张图片，模式=%s", date_str, title, len(images), mode)

    result: dict[str, Any] = {
        "status": "failed",
        "message": "",
        "mode": mode,
        "title": title,
        "images": len(images),
    }
    if scheduled_target is not None:
        result["scheduled_publish_at"] = scheduled_target.isoformat(timespec="seconds")
    page = None
    with sync_playwright() as pw:
        context = None
        try:
            context = launch_context(pw, cfg, headless=headless)
            page = _first_page(context)
            page.set_default_timeout(30000)
            page = _open_upload_page(context, cfg, notify, page)
            _open_image_text_tab(page)
            if not _is_logged_in(page):
                raise NotLoggedInError("当前页面不在登录状态。")
            _upload_images(page, images)
            _wait_editor(page)
            _wait_images_uploaded(page, len(images))
            if any(t in page.locator("body").inner_text(timeout=2000) for t in VERIFY_MARKERS):
                log.warning("发布编辑页出现验证提示，继续填表，但需要用户完成验证。")
                notify(cfg, "需要你手动完成验证", "抖音页面出现验证提示，请在浏览器窗口完成验证后继续。")
            _fill_form(page, title, description, tags)
            page.wait_for_timeout(1200)
            try:
                # 抖音编辑页很长，把最底部的“发布”按钮滚进视野，半自动模式下用户一眼就能看到
                page.get_by_role("button", name="发布", exact=True).first.scroll_into_view_if_needed(timeout=4000)
                page.wait_for_timeout(400)
            except Exception:
                try:
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                except Exception:
                    pass
            try:
                page.bring_to_front()
            except Exception:
                pass
            shot = _screenshot(page, out_dir / "publish_ready.png")
            if shot:
                result["ready_screenshot"] = shot
            if rehearse:
                rehearse_msg = "已填好发布页并截图，未点击发布。"
                if scheduled_target is not None:
                    rehearse_msg += f" 计划于 {scheduled_target.strftime('%Y-%m-%d %H:%M')} 自动发布。"
                log.info("演练模式：已自动选图并填好发布页（标题、正文、话题），不点击发布。")
                result.update(status="rehearsed", message=rehearse_msg, ready_screenshot=shot)
                return result

            if mode == "scheduled" and scheduled_target is not None:
                now = datetime.now()
                if scheduled_target > now:
                    minutes = max(1, int((scheduled_target - now).total_seconds() // 60) + 1)
                    log.info(
                        "定时自动发布：已填好发布页，将在 %s 自动点击“发布”（约 %d 分钟后）。",
                        scheduled_target.strftime("%Y-%m-%d %H:%M"),
                        minutes,
                    )
                    notify(
                        cfg,
                        f"图文已排好，{scheduled_target.strftime('%H:%M')} 自动发布",
                        f"《{title}》已填入抖音发布页，脚本会在 {scheduled_target.strftime('%H:%M')} 自动点击“发布”（约 {minutes} 分钟后）。请保持电脑开机，不要关闭浏览器窗口。",
                    )
                    wait_outcome = _wait_until_publish_time(context, cfg, notify, scheduled_target, title)
                    if wait_outcome is not None:
                        result.update(wait_outcome)
                        return result
                else:
                    log.info("已到或已过计划发布时间 %s，立即自动点击“发布”。", scheduled_target.strftime("%Y-%m-%d %H:%M"))
                _auto_publish_now(context, page, cfg, notify, title)
            elif mode == "auto":
                clicked, click_msg = _click_publish_once(page)
                log.info("自动发布：%s（%s）", click_msg, "已点击" if clicked else "未点击")
                if clicked:
                    _confirm_publish_dialog(page)
                    notify(cfg, "已点击发布", f"《{title}》已自动点击“发布”，正在确认结果。")
                else:
                    notify(cfg, "请手动点击发布", f"《{title}》已填好，但自动点击失败：{click_msg}。请在浏览器中点击“发布”。")
            else:
                notify(
                    cfg,
                    "图文已填好，请点击发布",
                    f"《{title}》已填入抖音发布页，请在浏览器窗口核对后点击“发布”。脚本会自动检测结果（最多等待 {int(cfg['douyin'].get('confirm_timeout_minutes', 240))} 分钟）。",
                )

            outcome = _wait_for_result(context, page, cfg, notify, out_dir)
            result.update(outcome)
            return result
        except NotLoggedInError as exc:
            log.error("未登录：%s", exc)
            result.update(status="not_logged_in", message=str(exc))
            if page is not None:
                result.update(_save_debug(page, out_dir, "publish_not_logged_in"))
            return result
        except PublishError as exc:
            log.error("发布失败：%s", exc)
            result.update(status="failed", message=str(exc))
            if page is not None:
                result.update(_save_debug(page, out_dir, "publish_error"))
            return result
        except Exception as exc:
            log.exception("发布过程出现未预期错误")
            result.update(status="failed", message=f"{type(exc).__name__}: {exc}")
            if page is not None:
                result.update(_save_debug(page, out_dir, "publish_error"))
            return result
        finally:
            if context is not None:
                try:
                    context.close()
                except Exception:
                    pass


def is_logged_in(page) -> bool:
    """对外暴露的登录态检查，便于测试。"""
    return _is_logged_in(page)
