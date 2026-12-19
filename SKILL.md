---
name: douyin-ai-blogger
description: 抖音博主自动运营 Agent（每日一课）。每天 18:30 自动生成面向普通人的实用图文——AI 实用技巧、AI 影响深刻的行业、生活小技巧三条线轮换，真实可信、听得懂、去 AI 腔、专业与亲民切换的手绘笔记本风 8 张 1080x1440 卡片——打开抖音创作者中心自动选图并填好标题、正文和 5 个话题，到 19:00 自动点击发布；支持扫码登录、演练、状态查询、环境诊断和 Windows 每日计划任务。当用户说“发抖音图文 / 跑今天的每日一课 / 抖音自动发布 / 设置每天 18:30 发布 / 查看抖音发布状态 / 配置抖音博主 / 改博主文案风格或手绘风 / 多发行业或生活小技巧”等时使用。
---

# 抖音 AI 博主 Agent（douyin-ai-blogger-agent）

## 这个技能做什么

在 Windows 本机上完成一条适合普通人的实用图文（不限于 AI），并自动发布到用户的抖音账号：

1. 从 54 个选题里按“AI 实用 / AI 影响行业 / 生活小技巧”三条线均衡轮换一个（避免与近期重复）；
2. 用 DeepSeek 生成真实可信、口语化、无 AI 腔的结构化文案（带语气标签和手写旁批），生成后自动做文风检查与重试；没有 Key 或失败时使用两套内置备用模板；
3. 用 Pillow 按手绘笔记本风格渲染 8 张 1080×1440 图文卡片到 `outputs/<日期>/`；
4. 用 Playwright 驱动本机 Chrome/Edge 的独立用户目录，打开抖音创作者中心，自动上传图片、填写标题（≤20 字）、正文和 5 个话题；
5. 默认 `scheduled` 模式：18:30 启动并填表，等待到 19:00 自动点击“发布”，检测“发布成功/跳转作品管理页”；
6. 写入 `data/history.json`，发送 Windows 气泡通知，记录 `logs/<日期>.log`；
7. 通过 Windows 计划任务 `DouyinAIBloggerDaily` 每天自动运行。

> 重要背景：抖音原生「定时发布」要求至少提前 2 小时，所以 18:30 启动无法原生定时到 19:00。本项目因此采用“18:30 打开并填好 → 保持浏览器窗口打开 → 19:00 自动点击发布”。18:30–19:00 期间电脑需开机、Windows 用户已登录，不要关闭浏览器窗口。

## 何时使用本技能

- 用户要求生成/发布当天的抖音实用知识图文（AI 技巧、AI 影响行业或生活小技巧）；
- 用户要求设置、检查或取消“每天 18:30 自动发布 / 19:00 自动发”的任务；
- 用户要求演练一次发布、检查登录/API Key/依赖/计划任务状态；
- 用户反馈“发布失败 / 没看到按钮 / 登录过期 / 定时任务没跑”。

## 运行前检查

1. 确认当前目录是项目根（包含 `agent.py`、`config.json`）；
2. 运行诊断：

```powershell
.venv\Scripts\python.exe agent.py doctor
```

3. 确认 `.env` 中有 `DEEPSEEK_API_KEY`（不要读取、打印或提交 Key 明文）；
4. 确认 `profile/douyin` 已通过 `agent.py login` 登录（首次需用户扫码）；
5. 确认 18:30–19:00 用户电脑会保持开机并已登录 Windows。

## 标准操作命令

```powershell
# 仅生成今天图文（不打开浏览器）
.venv\Scripts\python.exe agent.py generate

# 演练：自动选图、填表、截图，但绝不点击发布（首次或怀疑抖音改版时必跑）
.venv\Scripts\python.exe agent.py rehearse

# 完整每日流程（默认 scheduled：等待到 config.schedule.publish_time 自动发布）
.venv\Scripts\python.exe agent.py run

# 人工点发布 / 立即自动点发布
.venv\Scripts\python.exe agent.py run --mode semi
.venv\Scripts\python.exe agent.py run --mode auto

# 扫码登录抖音（会打开浏览器等待用户扫码，最长 10 分钟）
.venv\Scripts\python.exe agent.py login

# 查看状态 / 历史 / 计划
.venv\Scripts\python.exe agent.py status
.venv\Scripts\python.exe agent.py schedule status

# 注册 / 移除每天 18:30 自动任务
.venv\Scripts\python.exe agent.py schedule install
.venv\Scripts\python.exe agent.py schedule uninstall
```

其他选项：`--date YYYY-MM-DD`（补做/测试）、`--publish-at HH:MM`（覆盖当天自动点击时间）、`--force`（已发布也重新生成并再次发布，慎用）、`--publish-only`（复用当天内容只重试发布）、`--manual`（不打开浏览器，复制文案并打开图片文件夹）。

## 内容与视觉规范

### 文案五条底线

1. **真实可信**：只写确定、普通人能照做的操作和常识；不编工具功能、价格、版本号、政策条款、统计数字或“真实案例”；可能变化的写“以你手机/官网当前显示为准”；不编造“昨天同事/我朋友”这类假真人真事，场景示例用“比如有人……”的假设写法；
2. **普通人听得懂**：短句、口语、具体动作，术语后面用一句人话解释；
3. **不要 AI 腔**：禁用“综上所述、干货满满、保姆级、神器、一键搞定、宝子们、建议收藏、不是…而是…”等套话，不堆排比，不用 emoji；
4. **专业和亲民灵活切换**：每期至少两次明显切换，“正经讲”把原因/步骤/边界说准，“说人话”用生活类比或自嘲拉近距离；
5. **手绘笔记感**：像随手记的重点；AI 实用类整期至少一张可直接复制的提示词模板，行业类给普通人能直接照做的一步，生活类给可照做的清单或话术，生活类不硬扯 AI。

### 选题三条线

- AI 实用技巧 36 个（`track` 缺省为 `ai`）；
- AI 影响行业 9 个（`track=industry`）：客服、电商、设计、翻译、教育、自媒体、招聘、医疗、金融；
- 生活小技巧 9 个（`track=life`）：快递取证、手机丢失、租房交接、身份证复印件、冰箱、官方客服、手机省电、药箱、押金办卡。

### 字段与检查

- 封面：`title` / `subtitle` / `sticker`（8 字内手写便签，默认“照做就行”）/ `points`（3 条）；
- 内容卡：`tag`（只能是 `正经讲 / 说人话 / 上手试 / 翻车提醒 / 划重点`）、`heading`、`bullets`、`example`、`note`（15 字内手写旁批）；
- 结尾：`heading` / `summary` / `cta` / `question`；
- `app/generator.py` 的 `style_issues()` 会检查套话、营销词、机械对照、emoji、编造的真人故事，以及是否同时出现「正经讲」与「说人话」两种视角；不合格会提示 DeepSeek 重写，最多 `max_retries` 次；缺失或超长的 `tag`/`note`/`sticker` 会被补默认值或截断；
- 备用模板在 `app/fallback_templates.py`（周报 / 提示词公式两套按日期奇偶轮换），新增或改写模板时也要通过 `style_issues()`；
- 相关测试：`tests/test_style.py`、`tests/test_topics.py`、`tests/test_mascot.py`。

### 手绘视觉

- 点阵纸背景、轻微纸张纹理、手绘抖动描边、半透明纸胶带、荧光笔高亮、贴纸标签、楷体/行楷手写批注；
- 固定手绘卡通人物「小课」（橙色卫衣、深棕短发、星星发卡、胸前“课”字工牌）出镜：封面全身指向看点卡并带手绘气泡（文案按 AI/行业/生活三条线切换）；内容卡右上角头肩像并按 tag 换表情（正经讲=认真眼镜、说人话=微笑、上手试=眨眼、翻车提醒=汗滴、划重点=星星）；结尾卡空间够则挥手说“小课：评论区见”，不够则右上角眨眼露头兜底。由 `app/mascot.py` 程序化绘制，无外置图片/生图依赖；
- 正文用微软雅黑/Noto Sans SC，手写点缀用 `STKAITI.TTF`/`STXINGKA.TTF`，缺失时自动回退到中文字体，不影响出图；
- 配色以暖橙、奶油黄、墨黑、纸白为主，不要改成科技感蓝紫或花哨渐变。

## 成功与失败判断

- 成功：退出码 `0`，`logs/<日期>.log` 出现“发布结果：published”，`data/history.json` 对应日期 `status=published`，`outputs/<日期>/published.png` 为发布成功截图；
- 需要人工：退出码 `2`，通知提示需要手动点击“发布”或处理登录/安全验证；此时**不要**尝试绕过验证码，应告知用户在浏览器窗口中手动处理，然后运行 `agent.py publish` 重试；
- 失败：退出码 `1`，查看 `logs/<日期>.log` 与 `outputs/<日期>/publish_error.*`；
- 浏览器打不开/被占用：关闭占用 `profile/douyin` 的旧 Chrome/登录窗口后重试；
- 抖音改版：优先只更新 `app/publisher.py` 顶部的选择器（`TITLE_SELECTOR`、`EDITOR_SELECTOR`、`LOGIN_MARKERS`、`VERIFY_MARKERS`），先跑 `agent.py rehearse` 验证。

## 安全、隐私与边界

- **绝不输出、记录、提交** `.env` 中的 API Key、`profile/`、`outputs/`、`logs/`、`data/` 或任何页面截图/HTML；这些目录已被 `.gitignore` 排除；
- 不要操作与任务无关的抖音内容（删除作品、修改资料、回复私信/评论、批量发布等），不要点击任意验证码/安全验证；
- 不得批量灌水、搬运侵权内容或违反平台规则；AI 生成内容会做文风与事实边界提示，但涉及数字、政策、价格等仍需发布前人工核对；
- 若用户要求“强制重新发布”或使用 `--force`，先提醒可能导致重复投稿，确认后再执行；
- 保留仓库的 `LICENSE`（MIT）与原作者版权声明，不把本项目的第三方参考源码加入仓库。

## 目录约定

- `agent.py`：统一入口；`run_daily.py`：主流程实现；
- `app/`：`config.py`、`topics.py`、`state.py`、`timing.py`、`generator.py`、`fallback_templates.py`、`renderer.py`、`notifier.py`、`publisher.py`；
- `tools/`：安装、登录、计划任务 PowerShell 脚本；
- `tests/`：离线单元测试（`.venv\Scripts\python.exe -m unittest discover -s tests -v`）；
- `config.json`：品牌、内容、模型、抖音与定时配置（`schedule.time=18:30`、`schedule.publish_time=19:00`、`schedule.max_wait_minutes=240`）。
