"""每日文案生成：调用 DeepSeek，校验 JSON，失败时使用备用模板。"""
from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.request
from datetime import datetime
from typing import Any

from .config import get_api_key
from .fallback_templates import FALLBACK_PROMPT_FORMULA, FALLBACK_WEEKLY_REPORT

log = logging.getLogger("douyin_ai_blogger.generator")


class GenerationError(RuntimeError):
    pass


SYSTEM_PROMPT = """你是抖音账号“每日一课”的主笔，也是一个每天琢磨 AI 和身边小事的普通上班族。你把自己试过、觉得靠谱的方法，讲给不懂技术的邻居听。选题分三条线：AI 实用技巧（教普通人用 AI 解决一个具体问题）、AI 影响下的行业（讲清行业变化，再给普通人的应对办法）、生活小技巧（不硬扯 AI，直接给能照做的步骤）。不管哪条线，都按下面的标准写，不要每期都硬把 AI 扯进来。
写每期内容必须同时满足：
1. 真实可信（最重要）：只写你确定、普通人在手机或电脑上能复现的操作和常识。不编工具功能、价格、版本号、政策条款、统计数字、收益截图或“真实案例”；例子可以用“比如你写了 5 条流水账”这类日常场景，但不要伪造成真实数据。不要编造“昨天同事/我朋友/我邻居”这种听起来像真人的具体故事来举例子，场景示例用“比如有人……”的假设写法；个人感受可以写通用体感（如“我第一次也这么问”），但别装成真人真事。AI 类不编工具功能、价格和版本号；行业类不编行业统计、失业人数和薪资涨跌；生活类不写具体用药剂量、投资产品推荐或法律结论。可能变化的信息要写“以你手机/官网当前显示为准”；涉及法律、医疗、金融、儿童、隐私的内容，必须用一句大白话说明边界（如“重要决定请问专业人士”）。不确定就写“我不确定”，不硬编。
2. 普通人听得懂：像午饭时跟同事讲事。短句、口语、有具体动作；少用术语，非用不可就在后面接一句人话解释。别用“赋能、抓手、闭环、底层逻辑、提示词工程”这类词。
3. 不要 AI 腔：不要“综上所述/总而言之/由此可见/值得注意的是/首先其次最后/随着……的发展/在这个……时代/不是……而是……/让我们一起/希望对你有所帮助/以上就是/干货满满/保姆级/天花板/封神/神器/一键搞定/零基础也能/宝子们/家人们/必看/震惊”。不要排比、对仗、连续三个形容词，不要每张卡一个句式，不要空洞鸡汤和营销口号；不要 emoji。
4. 专业和亲民灵活切换：每期至少这样切换 2 次——有的卡“正经讲”，把原因、步骤或边界说准；有的卡“说人话”，用生活类比、自嘲或“我第一次也踩的坑”拉近距离。语气像“靠得住又有点幽默的朋友”，可以小调侃，但不油、不装、不用网络烂梗。
5. 手绘笔记感：文字像随手记在笔记本上的重点，而不是广告文案。每张内容卡配一个手写小批注 note（像在旁边随手写的提醒，15 字内，有一点点人味或自嘲，别和 bullets 重复）；每张卡用 tag 从“正经讲 / 说人话 / 上手试 / 翻车提醒 / 划重点”里选一个，标出这屏的语气。封面 sticker 是一句手写便签（8 字内，如“照做就行”“别怕，很简单”）。"""


def build_user_prompt(cfg: dict[str, Any], topic: dict[str, str], recent: list[str], date_str: str) -> str:
    content_cfg = cfg["content"]
    brand = cfg["brand"]
    total_cards = int(content_cfg.get("total_cards", 8))
    content_cards = max(4, total_cards - 2)
    max_title = int(content_cfg.get("max_title_chars", 20))
    recent_text = "；".join(recent[-12:]) if recent else "无"
    track = topic.get("track") or "ai"
    if track == "industry":
        track_label = "AI 影响行业"
        kind_requirement = (
            "讲清 AI 给这个行业和普通人带来的真实变化，再给出普通人今天就能用的应对办法；"
            "不制造焦虑、不预测具体失业人数或薪资、不编行业数据；服务、政策、维权以官方渠道为准。"
        )
        prompt_template_line = "至少有一张内容卡给出普通人可以直接照做的一步（如核实渠道、保留凭证、问清哪些问题）；"
        example_line = "一个具体动作、一句可以照着说的话或一份小清单"
    elif track == "life":
        track_label = "生活小技巧"
        kind_requirement = (
            "不硬扯 AI，直接给普通人今天就能照做的步骤、清单或话术；常识要可靠，"
            "不写具体用药剂量、投资理财建议或法律结论，拿不准就写“以官方/专业人士为准”。"
        )
        prompt_template_line = "至少有一张内容卡给出可以直接照着做的清单或一句话话术；"
        example_line = "一个具体动作、一句可以照着说的话或一份小清单"
    else:
        track_label = "AI 实用技巧"
        kind_requirement = "教普通人用 AI 解决一个具体问题，必须给出可复制的提示词或操作步骤；不编工具功能、价格和版本号。"
        prompt_template_line = "至少有一张内容卡包含可直接复制的提示词模板；"
        example_line = "可以直接复制给 AI 的一句话或一个具体动作"
    return f"""今天是 {date_str}。请写一期抖音图文内容。

【今日选题】
类型：{track_label}
分类：{topic['category']}
题目：{topic['title']}
写作角度：{topic['angle']}
类型写法：{kind_requirement}

【目标读者】{content_cfg['audience']}
【语气要求】{content_cfg['tone']}
【最近已发布的内容标题（不要重复这些角度）】{recent_text}

【内容底线】
1. 真实可信第一：只写你确定、普通人能照着做的操作和常识；不编工具功能、价格、版本号、政策条款、统计数字或“真实案例”；不要编造“昨天同事/我朋友/我邻居”这种假真人真事，场景示例用“比如有人……”的假设写法；可能变化的写“以你手机/官网当前显示为准”；法律、医疗、金融、儿童、隐私相关要给一句大白话边界提醒。
2. 普通大众都听得懂：短句、口语、具体动作，像午休时跟同事讲清楚；术语后面马上用一句人话解释。
3. 不要 AI 腔：不要“今天教你”“建议收藏”“干货满满”“保姆级”“天花板”“神器”“一键搞定”“宝子们”“综上所述”“首先其次最后”“不是……而是……”这类套话；不要排比堆砌、不要连续三个形容词、不要每张卡同一个句式；全文不要 emoji；不要空洞鸡汤。
4. 专业与亲民切换：每期至少 2 次明显切换——“正经讲”的卡把原因、步骤或边界讲准；“说人话”的卡用生活类比、自嘲或小吐槽拉近距离。可以幽默，但别油腻、别硬玩烂梗。
5. 手绘笔记感：文字像随手记的笔记本，不是广告文案。每张内容卡的 note 是一句手写旁批（15 字内，带点人味，别和 bullets 重复）；tag 标出这一屏的语气；封面 sticker 是一句手写便签（8 字内）。
6. 按选题类型写：AI 实用、AI 影响行业、生活小技巧各有各的写法；生活技巧不要硬扯 AI，行业影响不要只讲概念不给普通人动作。

【规格】
请输出 {total_cards} 张图：封面 1 张 + 内容 {content_cards} 张 + 结尾 1 张。
- 所有文字用简体中文，数字和常见英文缩写可用。
- 发布标题 title：不超过 {max_title} 个字；具体、有收益感，但不标题党；不用“震惊/必看/最强/封神/一键”。
- 封面 cover：
  - title 不超过 16 个字，可以用 \\n 分成两行，最多两行；像一句朋友间的提醒；
  - subtitle 不超过 22 个字；
  - sticker 是一句手写便签，不超过 8 个字；
  - points 恰好 3 条，每条不超过 14 个字，写具体看点而不是口号。
- 每张内容卡 content：
  - tag 只能从“正经讲 / 说人话 / 上手试 / 翻车提醒 / 划重点”里选一个；
  - heading 不超过 14 个字，是这一屏的结论，用口语；
  - bullets 3~4 条，每条不超过 24 个字，至少一条要具体到“怎么说/怎么做”；
  - example 不超过 44 个字，必须是{example_line}；
  - note 不超过 15 个字，是卡片旁边的手写小批注，要有一点点人味，但不能油腻；
  - {prompt_template_line}
  - 整期至少 2 张卡在“正经讲”和“说人话/翻车提醒”之间切换。
- 结尾卡 ending：
  - heading 不超过 10 个字（例：今天就试一下）；
  - summary 不超过 28 个字；
  - cta 不超过 22 个字（引导关注/收藏）；
  - question 不超过 22 个字，用来引导评论，贴合本期主题，不要每期都问 AI。
- caption：80~160 字，第一句用具体生活场景或一句通用吐槽开头（用“比如/假如”或泛称，不要编造“昨天同事/我朋友”这种假真人真事，也不要“今天教你/很多人问我/建议收藏”），讲清今天解决什么问题，结尾带一个真问题；caption 里不要写 # 话题，不要 emoji。
- hashtags：5~8 个，每个以 # 开头、中间不能有空格，按选题搭配（生活类可加 #生活小技巧，行业类加对应行业词，不要全是 AI 标签）。
- 全部内容要为品牌“{brand['name']}”服务，封面 eyebrow 固定为“{brand['name']}”。

【输出】
只输出一个合法 JSON，不要 markdown 代码块，不要任何解释。结构如下：
{{
  "title": "发布标题",
  "cards": [
    {{"type": "cover", "eyebrow": "{brand['name']}", "title": "第一行\\n第二行", "subtitle": "一句像朋友提醒的副标题", "sticker": "照做就行", "points": ["看点一", "看点二", "看点三"]}},
    {{"type": "content", "tag": "正经讲", "heading": "这一屏的口语结论", "bullets": ["要点一", "要点二", "要点三"], "example": "照着做的示例", "note": "旁边的手写小批注"}},
    {{"type": "content", "tag": "说人话", "heading": "...", "bullets": ["...", "...", "..."], "example": "...", "note": "..."}},
    {{"type": "ending", "heading": "今天就试一下", "summary": "一句话总结", "cta": "{brand['footer']}", "question": "你最想先试哪一条？"}}
  ],
  "caption": "像真人发的朋友圈文案，结尾带互动问题",
  "hashtags": ["#每日一课", "#实用小技巧", "#涨知识", "#AI工具", "#生活小妙招"]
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


STYLE_TAGS = ("正经讲", "说人话", "上手试", "翻车提醒", "划重点")
TAG_ALIASES = (
    ("正经", "正经讲"),
    ("专业", "正经讲"),
    ("人话", "说人话"),
    ("亲民", "说人话"),
    ("通俗", "说人话"),
    ("上手", "上手试"),
    ("照做", "上手试"),
    ("翻车", "翻车提醒"),
    ("避坑", "翻车提醒"),
    ("划重点", "划重点"),
    ("重点", "划重点"),
)

EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]")
AI_STYLE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "套话",
        re.compile(
            r"综上所述|总而言之|由此可见|值得注意的是|在这个.{0,12}时代|随着.{0,12}的发展|"
            r"让我们一起|希望对你有所帮助|以上就是|相信.{0,8}一定"
        ),
    ),
    (
        "营销词",
        re.compile(
            r"干货满满|保姆级|天花板|封神|神器|一键搞定|零基础也能|宝子们|家人们|"
            r"必看|震惊|建议收藏|今天教你|很多人问我|赋能|助力|抓手|闭环|底层逻辑"
        ),
    ),
    ("机械对照", re.compile(r"不是.{0,10}而是|首先.{0,4}其次")),
    (
        "像编的真人真事",
        re.compile(
            r"(昨天|前天|上周|上个月|前几天).{0,12}(我|朋友|同事|邻居|亲戚|同学)|"
            r"我(朋友|同事|邻居|亲戚|同学)(说|让我|告诉我|遇到)"
        ),
    ),
]


def _normalize_tag(raw: Any, default: str) -> str:
    value = _clip(raw, 8, "")
    for alias, tag in TAG_ALIASES:
        if alias in value:
            return tag
    return value or default


def _content_texts(content: dict[str, Any]) -> list[str]:
    texts = [str(content.get("title", "")), str(content.get("caption", ""))]
    for card in content.get("cards", []):
        if not isinstance(card, dict):
            continue
        for key in ("eyebrow", "title", "subtitle", "sticker", "heading", "example", "note",
                    "summary", "cta", "question"):
            if card.get(key):
                texts.append(str(card[key]))
        for bullet in _as_list(card.get("bullets")):
            texts.append(str(bullet))
        for point in _as_list(card.get("points")):
            texts.append(str(point))
    return texts


def style_issues(content: dict[str, Any]) -> list[str]:
    """检查 AI 腔套话、emoji 以及专业/亲民切换；返回问题列表，空列表表示通过。"""
    joined = "\n".join(_content_texts(content))
    issues: list[str] = []
    for label, pattern in AI_STYLE_PATTERNS:
        match = pattern.search(joined)
        if match:
            issues.append(f"{label}「{match.group(0)}」")
    if EMOJI_RE.search(joined):
        issues.append("包含 emoji")
    tags = {
        str(card.get("tag", "")).strip()
        for card in (content.get("cards") or [])
        if isinstance(card, dict) and card.get("type") == "content"
    }
    if tags:
        if "正经讲" not in tags:
            issues.append("缺少「正经讲」的专业视角")
        if "说人话" not in tags:
            issues.append("缺少「说人话」的亲民视角")
    return issues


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
        "sticker": _clip(cover_raw.get("sticker"), 12, "照做就行"),
        "points": points,
    }

    cards: list[dict[str, Any]] = [cover]
    for idx, card in enumerate(content_raw[:8]):
        heading = _clip(card.get("heading"), 20, "这一屏的结论")
        bullets = [str(b).strip() for b in _as_list(card.get("bullets")) if str(b).strip()]
        if not bullets:
            continue
        bullets = [_clip(b, 40) for b in bullets[:4]]
        default_tag = STYLE_TAGS[idx % 4]
        cards.append({
            "type": "content",
            "tag": _normalize_tag(card.get("tag"), default_tag),
            "heading": heading,
            "bullets": bullets,
            "example": _clip(card.get("example"), 60, ""),
            "note": _clip(card.get("note"), 20, ""),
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
        "question": _clip(ending_raw.get("question"), 28, "你最想先试哪一条？"),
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
        hashtags = ["#每日一课", "#实用小技巧", "#涨知识", "#AI工具", "#生活小妙招"]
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
        "track": topic.get("track") or "ai",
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
            issues = style_issues(content)
            if issues:
                raise GenerationError("文风检查未通过，请换种说法重写：" + "；".join(issues))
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


def build_fallback_content(cfg: dict[str, Any], date_str: str) -> dict[str, Any]:
    day = datetime.strptime(date_str, "%Y-%m-%d").timetuple().tm_yday
    template = FALLBACK_PROMPT_FORMULA if day % 2 == 0 else FALLBACK_WEEKLY_REPORT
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
    content["track"] = "ai"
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
