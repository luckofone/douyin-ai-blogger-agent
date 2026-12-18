"""每日文案生成：调用 DeepSeek，校验 JSON，失败时使用备用模板。"""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from datetime import datetime
from typing import Any

from .config import get_api_key

log = logging.getLogger("douyin_ai_blogger.generator")


class GenerationError(RuntimeError):
    pass


SYSTEM_PROMPT = """你是抖音账号“AI 每日一课”的主笔，专门把 AI 讲给完全不懂技术的普通人听。
你的内容满足四条标准：
1. 今天看完今天就能用，步骤具体到“打开什么、输入什么、怎么问”。
2. 全部用大白话；必须出现术语时，用一句话解释。
3. 不编造工具功能、价格、政策、数据、书籍内容；不确定就不写。涉及法律、医疗、金融、隐私、儿童的内容，必须提醒“重要事项请核实或咨询专业人士”。
4. 不贩卖焦虑，不写“再不学就晚了”“震惊”“必看”“最强”这类话。"""


def build_user_prompt(cfg: dict[str, Any], topic: dict[str, str], recent: list[str], date_str: str) -> str:
    content_cfg = cfg["content"]
    brand = cfg["brand"]
    total_cards = int(content_cfg.get("total_cards", 8))
    content_cards = max(4, total_cards - 2)
    max_title = int(content_cfg.get("max_title_chars", 20))
    recent_text = "；".join(recent[-12:]) if recent else "无"
    return f"""今天是 {date_str}。请写一期抖音图文内容。

【今日选题】
分类：{topic['category']}
题目：{topic['title']}
写作角度：{topic['angle']}

【目标读者】{content_cfg['audience']}
【语气要求】{content_cfg['tone']}
【最近已发布的内容标题（不要重复这些角度）】{recent_text}

【规格】
请输出 {total_cards} 张图：封面 1 张 + 内容 {content_cards} 张 + 结尾 1 张。
- 所有文字用简体中文，数字和常见英文缩写可用。
- 发布标题 title：不超过 {max_title} 个字；具体、有收益感；不要用“震惊/必看/最强/封神”。
- 封面 cover：
  - title 不超过 16 个字，可以用 \\n 分成两行，最多两行；
  - subtitle 不超过 22 个字；
  - points 恰好 3 条，每条不超过 14 个字，是这一期的 3 个看点。
- 每张内容卡 content：
  - heading 不超过 14 个字，是这一屏的结论；
  - bullets 3~4 条，每条不超过 24 个字；
  - example 不超过 44 个字，必须给出“可以直接复制给 AI 的一句话”或一个具体做法；
  - 至少有一张内容卡包含可直接复制的提示词模板。
- 结尾卡 ending：
  - heading 不超过 10 个字（例：今天就试一下）；
  - summary 不超过 28 个字；
  - cta 不超过 22 个字（引导关注/收藏）；
  - question 不超过 22 个字，用来引导评论。
- caption：100~180 字，第一句要抓人，讲清今天能解决什么问题，结尾带一个互动问题；caption 里不要写 # 话题。
- hashtags：5~8 个，每个以 # 开头、中间不能有空格，贴合本期内容。
- 全部内容要为品牌“{brand['name']}”服务，封面 eyebrow 固定为“{brand['name']}”。

【输出】
只输出一个合法 JSON，不要 markdown 代码块，不要任何解释。结构如下：
{{
  "title": "发布标题",
  "cards": [
    {{"type": "cover", "eyebrow": "{brand['name']}", "title": "第一行\\n第二行", "subtitle": "一句话说清收益", "points": ["看点一", "看点二", "看点三"]}},
    {{"type": "content", "heading": "这一屏的结论", "bullets": ["要点一", "要点二", "要点三"], "example": "可以直接复制给 AI 的一句话"}},
    {{"type": "content", "heading": "...", "bullets": ["...", "...", "..."], "example": "..."}},
    {{"type": "ending", "heading": "今天就试一下", "summary": "一句话总结", "cta": "关注我，每天学一个能马上用的 AI 技巧", "question": "你最想让 AI 帮你做什么？"}}
  ],
  "caption": "发布文案，结尾带互动问题",
  "hashtags": ["#AI工具", "#AI教程", "#效率提升", "#普通人学AI", "#干货分享"]
}}"""


def _extract_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        raise GenerationError("模型返回中没有找到 JSON")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise GenerationError(f"模型返回的 JSON 解析失败：{exc}") from exc


def _call_deepseek(cfg: dict[str, Any], messages: list[dict[str, str]], api_key: str) -> str:
    ds = cfg["deepseek"]
    url = f"{ds['base_url'].rstrip('/')}/chat/completions"
    payload = {
        "model": ds.get("model", "deepseek-chat"),
        "messages": messages,
        "temperature": ds.get("temperature", 0.85),
        "max_tokens": ds.get("max_tokens", 4096),
        "response_format": {"type": "json_object"},
        "stream": False,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=ds.get("timeout_seconds", 120)) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        if exc.code == 401:
            raise GenerationError("DeepSeek API Key 无效（HTTP 401），请检查 .env 中的 DEEPSEEK_API_KEY") from exc
        if exc.code == 402:
            raise GenerationError("DeepSeek 账户余额不足（HTTP 402），请到 platform.deepseek.com 充值") from exc
        if exc.code == 429:
            raise GenerationError("DeepSeek 请求太频繁（HTTP 429），稍后重试") from exc
        raise GenerationError(f"DeepSeek 接口报错 HTTP {exc.code}：{detail}") from exc
    except urllib.error.URLError as exc:
        raise GenerationError(f"无法连接 DeepSeek 接口：{exc.reason}") from exc
    except TimeoutError as exc:
        raise GenerationError("DeepSeek 接口超时") from exc

    try:
        data = json.loads(body)
        return data["choices"][0]["message"]["content"]
    except Exception as exc:
        raise GenerationError(f"DeepSeek 返回格式异常：{body[:200]}") from exc


def _clip(text: Any, max_chars: int, default: str = "") -> str:
    value = str(text if text is not None else default).strip()
    if not value:
        value = default
    value = value.replace("**", "").replace("\r", "")
    if len(value) > max_chars:
        value = value[: max_chars - 1].rstrip() + "…"
    return value


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def normalize_content(
    raw: dict[str, Any],
    cfg: dict[str, Any],
    topic: dict[str, str],
    date_str: str,
) -> dict[str, Any]:
    """校验并规整大模型输出；结构不达标时抛 GenerationError。"""
    brand = cfg["brand"]
    cards_raw = _as_list(raw.get("cards"))
    if not cards_raw:
        raise GenerationError("模型返回缺少 cards")

    cover_raw = next((c for c in cards_raw if isinstance(c, dict) and c.get("type") == "cover"), None)
    ending_raw = next((c for c in cards_raw if isinstance(c, dict) and c.get("type") == "ending"), None)
    content_raw = [c for c in cards_raw if isinstance(c, dict) and c.get("type") == "content"]
    if cover_raw is None:
        raise GenerationError("模型返回缺少封面卡")
    if len(content_raw) < 4:
        raise GenerationError(f"模型返回的内容卡太少（{len(content_raw)} 张）")

    cover_title = str(cover_raw.get("title") or topic["title"]).strip()
    cover_title = cover_title.replace("\\n", "\n")
    lines = [ln.strip() for ln in cover_title.split("\n") if ln.strip()]
    if not lines:
        lines = [topic["title"]]
    lines = [_clip(ln, 18) for ln in lines[:3]]

    points = [_clip(p, 18) for p in _as_list(cover_raw.get("points")) if str(p).strip()]
    if len(points) < 3:
        points = (points + ["今天看完就能用", "步骤具体可照做", "不堆术语讲人话"])[:3]
    points = points[:3]

    cover = {
        "type": "cover",
        "eyebrow": _clip(cover_raw.get("eyebrow"), 16, brand["name"]),
        "title": "\n".join(lines),
        "subtitle": _clip(cover_raw.get("subtitle"), 28, topic["title"]),
        "points": points,
    }

    cards: list[dict[str, Any]] = [cover]
    for card in content_raw[:8]:
        heading = _clip(card.get("heading"), 20, "这一屏的结论")
        bullets = [str(b).strip() for b in _as_list(card.get("bullets")) if str(b).strip()]
        if not bullets:
            continue
        bullets = [_clip(b, 34) for b in bullets[:4]]
        cards.append({
            "type": "content",
            "heading": heading,
            "bullets": bullets,
            "example": _clip(card.get("example"), 60, ""),
        })
    if len(cards) - 1 < 3:
        raise GenerationError("模型返回的有效内容卡太少")

    if ending_raw is None:
        ending_raw = {}
    ending = {
        "type": "ending",
        "heading": _clip(ending_raw.get("heading"), 14, "今天就试一下"),
        "summary": _clip(ending_raw.get("summary"), 34, "今天学到的，找一个场景马上用一次"),
        "cta": _clip(ending_raw.get("cta"), 30, brand["footer"]),
        "question": _clip(ending_raw.get("question"), 28, "你最想让 AI 帮你做什么？"),
    }
    cards.append(ending)

    hashtags: list[str] = []
    for tag in _as_list(raw.get("hashtags")):
        tag = str(tag).strip().replace(" ", "")
        if not tag:
            continue
        if not tag.startswith("#"):
            tag = "#" + tag
        if tag not in hashtags:
            hashtags.append(tag)
    if len(hashtags) < 3:
        hashtags = ["#AI工具", "#AI教程", "#效率提升", "#普通人学AI", "#干货分享"]
    hashtags = hashtags[:8]

    title = _clip(raw.get("title"), int(cfg["content"].get("max_title_chars", 20)) + 6, topic["title"])
    caption = _clip(raw.get("caption"), 280, "")
    if not caption:
        caption = f"{cover['subtitle']}。{ending['summary']}。{ending['question']}"
    # caption 里不留 # 话题，避免和 hashtags 重复
    caption = " ".join(part for part in caption.split() if not part.startswith("#"))

    return {
        "date": date_str,
        "topic_key": topic["id"],
        "category": topic["category"],
        "topic_title": topic["title"],
        "title": title,
        "cards": cards,
        "caption": caption.strip(),
        "hashtags": hashtags,
        "generator": "deepseek",
    }


def generate_with_deepseek(
    cfg: dict[str, Any],
    topic: dict[str, str],
    recent: list[str],
    date_str: str,
    api_key: str,
) -> dict[str, Any]:
    ds = cfg["deepseek"]
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(cfg, topic, recent, date_str)},
    ]
    attempts = int(ds.get("max_retries", 2)) + 1
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            log.info("调用 DeepSeek 生成文案（第 %d/%d 次）", attempt, attempts)
            text = _call_deepseek(cfg, messages, api_key)
            raw = _extract_json(text)
            content = normalize_content(raw, cfg, topic, date_str)
            content["generator"] = "deepseek"
            return content
        except GenerationError as exc:
            last_error = exc
            msg = str(exc)
            retryable = not any(code in msg for code in ("HTTP 401", "HTTP 402", "API Key 无效", "余额不足"))
            log.warning("第 %d 次生成失败：%s", attempt, exc)
            if not retryable or attempt == attempts:
                break
            time.sleep(2 * attempt)
        except Exception as exc:  # 解析等意外错误
            last_error = exc
            log.warning("第 %d 次生成异常：%s", attempt, exc)
            if attempt == attempts:
                break
            time.sleep(2 * attempt)
    raise GenerationError(str(last_error or "未知生成错误"))


# ---------------------------------------------------------------------------
# 备用模板：DeepSeek 不可用时的兜底内容（离线可渲染、可直接发布）
# ---------------------------------------------------------------------------

_FALLBACK_PROMPT_FORMULA: dict[str, Any] = {
    "topic_key": "fallback_prompt_formula",
    "category": "AI 入门",
    "topic_title": "跟 AI 说话，记住这 4 句话",
    "title": "跟 AI 说话，记住这 4 句话",
    "cards": [
        {
            "type": "cover",
            "eyebrow": "AI 每日一课",
            "title": "跟 AI 说话\n记住这 4 句话",
            "subtitle": "把模糊请求，改成 AI 听得懂的指令",
            "points": ["万能提问公式", "模糊与具体对比", "直接复制就能用"],
        },
        {
            "type": "content",
            "heading": "为什么 AI 总是答非所问",
            "bullets": [
                "你说：帮我写个总结",
                "AI 不知道给谁看、写多长",
                "它只能猜，结果就像套话",
                "问题不在 AI，在没说清要求",
            ],
            "example": "记住：AI 不会读心，它只会按你给的信息做事。",
        },
        {
            "type": "content",
            "heading": "第 1 句：你是谁",
            "bullets": [
                "先告诉 AI 它要扮演谁",
                "例子：资深行政、英语老师",
                "角色越具体，回答越对路",
            ],
            "example": "你是一位有 10 年经验的行政主管。",
        },
        {
            "type": "content",
            "heading": "第 2 句：帮我做什么",
            "bullets": [
                "一句话说清任务",
                "写什么、改什么、分析什么",
                "别一次塞三件不相关的事",
            ],
            "example": "请把我下面这段流水账，整理成周报。",
        },
        {
            "type": "content",
            "heading": "第 3 句：给谁看",
            "bullets": [
                "说清读者是谁、什么场合",
                "给领导看要结果，给同事看要步骤",
                "补充时间、篇幅、场景",
            ],
            "example": "读者是部门领导，篇幅 300 字以内。",
        },
        {
            "type": "content",
            "heading": "第 4 句：有什么要求",
            "bullets": [
                "格式：分点、表格还是清单",
                "语气：正式、口语还是客气",
                "禁区：不要编数据",
            ],
            "example": "分 3 点写，语气正式，不要编造数字。",
        },
        {
            "type": "content",
            "heading": "对比一下就知道",
            "bullets": [
                "错误示范：帮我写个请假条",
                "正确示范：你是行政，帮我写请假条",
                "补一句：感冒请 1 天假，语气客气",
                "结果立刻具体、能用",
            ],
            "example": "你是行政专员，写一份 100 字以内的请假条：我感冒请 1 天假，语气客气。",
        },
        {
            "type": "ending",
            "heading": "今天就试一下",
            "summary": "下次问 AI 前先补上这 4 句，结果立刻不一样",
            "cta": "关注我，每天学会一个能马上用的 AI 技巧",
            "question": "你平时最常让 AI 帮你做什么？",
        },
    ],
    "caption": "很多人说 AI 不好用，其实是话没问对。今天教你一个万能提问公式：你是谁、做什么、给谁看、有什么要求。记住这 4 句，写周报、请假条、朋友圈文案都能直接复制。你平时最常让 AI 帮什么忙？",
    "hashtags": ["#AI工具", "#AI教程", "#职场效率", "#普通人学AI", "#干货分享", "#提示词"],
}

_FALLBACK_WEEKLY_REPORT: dict[str, Any] = {
    "topic_key": "fallback_weekly_report",
    "category": "职场效率",
    "topic_title": "用 AI 3 分钟写完周报",
    "title": "周报别硬憋，AI 3 分钟搞定",
    "cards": [
        {
            "type": "cover",
            "eyebrow": "AI 每日一课",
            "title": "用 AI 写周报\n3 分钟交差",
            "subtitle": "把 5 条流水账，变成领导爱看的周报",
            "points": ["一句话提示词", "进展成果计划结构", "真实数据自己补"],
        },
        {
            "type": "content",
            "heading": "第一步：先列流水账",
            "bullets": [
                "今天干了啥，乱七八糟写下来",
                "不用先组织语言",
                "有数字就顺手记上",
                "5 条就够开始",
            ],
            "example": "例：改完推文、对接了 3 个客户、整理了报销单。",
        },
        {
            "type": "content",
            "heading": "第二步：套上提示词",
            "bullets": [
                "告诉 AI 你的岗位",
                "让它按四段结构整理",
                "要求每条不超过两行",
                "语气简洁、别写空话",
            ],
            "example": "你是我的主管，把下面流水账整理成周报：进展、成果、问题、下周计划，简洁一点。",
        },
        {
            "type": "content",
            "heading": "周报就用这四段",
            "bullets": [
                "本周进展：做了什么事",
                "关键成果：带来了什么结果",
                "问题风险：卡在哪里、要谁配合",
                "下周计划：优先做哪几件",
            ],
            "example": "领导最想先看“成果”和“问题”，把这两段放前面。",
        },
        {
            "type": "content",
            "heading": "成果尽量带上数字",
            "bullets": [
                "完成 3 篇推文，阅读量 5000",
                "回复客户咨询 80 条",
                "整理报销单 12 张",
                "没数字就写频率和范围",
            ],
            "example": "没统计数字也没关系：写“本周共处理 4 类报销问题”。",
        },
        {
            "type": "content",
            "heading": "让 AI 帮你改短",
            "bullets": [
                "领导没耐心看长文",
                "删掉尽量、协助、参与",
                "每条控制在一两行",
                "重点放前面",
            ],
            "example": "再让 AI 改一遍：每条不超过 20 字，去掉客套话。",
        },
        {
            "type": "content",
            "heading": "最后一定自己核对",
            "bullets": [
                "事实、数字、人名不能错",
                "AI 可能会顺手编数据",
                "发之前通读一遍",
                "不确定的地方标出来",
            ],
            "example": "核对提示词：标出你没有把握的数字和事实。",
        },
        {
            "type": "ending",
            "heading": "今天就试一下",
            "summary": "把今天的流水账丢给 AI，用四段结构整理一次",
            "cta": "关注我，每天学会一个能马上用的 AI 技巧",
            "question": "你写周报最头疼哪一部分？",
        },
    ],
    "caption": "周报不用从头憋。先写 5 条流水账，再让 AI 帮你套进“进展、成果、问题、下周计划”四段结构，3 分钟就能出一版。记住：数字和事实一定自己核对。你写周报最头疼哪部分？",
    "hashtags": ["#AI工具", "#AI教程", "#职场效率", "#周报", "#普通人学AI", "#干货分享"],
}


def build_fallback_content(cfg: dict[str, Any], date_str: str) -> dict[str, Any]:
    day = datetime.strptime(date_str, "%Y-%m-%d").timetuple().tm_yday
    template = _FALLBACK_PROMPT_FORMULA if day % 2 == 0 else _FALLBACK_WEEKLY_REPORT
    content = json.loads(json.dumps(template, ensure_ascii=False))
    # 用配置里的品牌名覆盖模板中的固定值
    brand_name = cfg["brand"]["name"]
    for card in content["cards"]:
        if card.get("type") == "cover":
            card["eyebrow"] = brand_name
        if card.get("type") == "ending":
            card["cta"] = cfg["brand"].get("footer", card["cta"])
    content["date"] = date_str
    content["generator"] = "fallback"
    return content


def generate_content(
    cfg: dict[str, Any],
    topic: dict[str, str],
    recent: list[str],
    date_str: str,
) -> tuple[dict[str, Any], str, str]:
    """返回 (content, generator, note)。DeepSeek 失败时自动使用备用模板。"""
    api_key = get_api_key(cfg)
    if not api_key:
        note = "未配置 DEEPSEEK_API_KEY，已使用内置备用模板"
        log.warning(note)
        return build_fallback_content(cfg, date_str), "fallback", note
    try:
        content = generate_with_deepseek(cfg, topic, recent, date_str, api_key)
        return content, "deepseek", ""
    except Exception as exc:
        note = f"DeepSeek 生成失败，已使用内置备用模板：{exc}"
        log.exception(note)
        return build_fallback_content(cfg, date_str), "fallback", note
