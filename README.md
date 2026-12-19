# douyin-ai-blogger-agent

一个可交给 AI Agent 直接运行的**抖音 AI 博主自动运营工具**：每天 18:30 自动打开抖音创作者中心，把一条“普通人用得上小知识”生成 8 张手绘笔记本风格的图文卡片并填入发布页，到 19:00 自动点击发布；发布失败、登录失效或弹出验证时，会通知你人工处理。内容三条线轮换：AI 实用技巧、被 AI 深刻影响的行业、不硬扯 AI 的生活小技巧。

> 仓库地址：<https://github.com/luckofone/douyin-ai-blogger-agent>  
> 许可证：MIT（见 [LICENSE](LICENSE)）· 隐私说明：[PRIVACY.md](PRIVACY.md) · Agent Skill：[SKILL.md](SKILL.md)

---

## 功能一览

- **自动选题**：54 个面向普通人的常青选题，三条线均衡轮换——36 个 AI 实用技巧、9 个 AI 影响行业（客服/电商/设计/翻译/教育/自媒体/招聘/医疗/金融）、9 个生活小技巧（快递取证/手机丢失/租房交接/身份证复印件/冰箱收纳/官方客服/手机省电/药箱清理/押金凭证）；优先没用过的，避免重复；
- **AI 写文案（有人味、可信）**：调用 DeepSeek API 生成图文文案，每期必须同时满足五条：真实可信、普通人听得懂、不要 AI 腔、专业与亲民灵活切换、手绘笔记感；生成后自动做文风检查（套话/营销词/emoji/编造的“昨天同事”等假真人真事），不合格会提示重写；没有 API Key 或调用失败时自动改用两套内置备用模板（周报/提示词公式轮换）；
- **手绘风做图 + 固定人物「小课」**：Pillow 渲染 8 张 1080×1440（3:4）卡片：封面 + 6 张要点卡 + 结尾互动卡，采用手绘笔记本视觉——点阵纸底、抖动描边、纸胶带、荧光笔高亮、楷体/行楷手写批注、语气贴纸和“照着做”便签；每张卡都有手绘卡通人物「小课」（橙色卫衣、胸前“课”字工牌）出镜：封面在副标题和看点卡之间全身指向要点，内容卡在右上角按 `tag` 换表情（正经讲=认真眼镜、说人话=微笑、上手试=眨眼、翻车提醒=汗滴、划重点=星星），结尾卡在空白处挥手或右上角兜底眨眼；人物用 Pillow 程序化绘制（`app/mascot.py`），不依赖外置素材或生图 API；每张内容卡带 `tag`（正经讲/说人话/上手试/翻车提醒/划重点）、`note` 手写旁批和 `example` 示例，封面带手写便签 `sticker`；含自动字号适配和预览页；
- **18:30 填表、19:00 自动发布**：浏览器自动化（Playwright + 本机 Chrome/Edge）打开抖音创作者中心，自动选图、填标题/正文/话题、检查上传完成，等到 19:00 自动点击“发布”并检测结果；
- **人工兜底**：自动点击失败、未登录、超时或页面出现安全验证时，系统通知 + 复制文案 + 打开图片文件夹，不会尝试绕过验证码；
- **每天定时**：Windows 任务计划程序每天 18:30 触发；当天已发布则自动跳过，避免重复；
- **一个入口 Agent**：`agent.py` 统一管理生成、演练、发布、登录、状态、诊断和定时任务；
- **隐私友好**：密钥、登录态、生成结果、截图、日志都只保存在本机且不入库。

### 为什么是“18:30 打开 + 19:00 自动点击”而不是抖音原生定时？

抖音创作者中心的原生「定时发布」要求**至少提前 2 小时**（且最长 14 天）。如果任务在 18:30 启动，原生定时最早只能选到 20:30 左右，无法定时到 19:00。

因此本项目实现了 `scheduled` 模式：

1. 18:30 任务启动 → 生成/复用当天图文 → 打开浏览器 → 选图上传 → 填好标题、正文和话题；
2. 保持页面打开并等待（默认等到当天 19:00，可用 `--publish-at` 或 `schedule.publish_time` 调整）；
3. 到点后自动点击“发布”，检测到跳转作品管理页或“发布成功”提示后结束并弹通知。

> 这意味着 18:30–19:00 期间电脑需保持开机、当前 Windows 用户已登录，且不要关闭浏览器窗口。到点时如果电脑刚好在睡眠，唤醒后会立即补点发布（页面还在的话）；若浏览器被关闭，脚本会通知你手动发布。

---

## 目录结构

```
douyin-ai-blogger-agent/
├─ agent.py                  # 统一 Agent 入口（run/generate/rehearse/publish/login/status/doctor/schedule）
├─ run_daily.py              # 每日主流程（生成 + 渲染 + 发布）
├─ config.json               # 品牌、内容、模型、抖音、定时配置
├─ SKILL.md                  # 供支持 SKILL.md 的 AI Agent 直接加载的技能说明
├─ LICENSE                   # MIT
├─ PRIVACY.md                # 隐私与数据使用说明
├─ requirements.txt
├─ .env.example              # 环境变量模板（复制为 .env 并填 Key）
├─ app/
│  ├─ config.py              # 读取 config.json / .env
│  ├─ topics.py              # 54 个选题库（AI 实用 / AI 影响行业 / 生活小技巧）
│  ├─ state.py               # data/history.json 历史记录与选题去重
│  ├─ timing.py              # 日期与 19:00 发布时间解析
│  ├─ generator.py           # DeepSeek 文案生成 + 结构校验 + 文风检查 + 备用模板
│  ├─ fallback_templates.py  # 两套离线备用文案（真实口语、带 tag/note/sticker）
│  ├─ renderer.py            # 手绘笔记本风图文卡片渲染 + preview.html
│  ├─ mascot.py              # 固定卡通人物「小课」：5 种表情，全身/头肩/露头姿态，气泡
│  ├─ notifier.py            # Windows 气泡通知
│  └─ publisher.py           # 抖音创作者中心 scheduled/semi/auto 发布（Playwright）
├─ tools/
│  ├─ setup.ps1              # 一键建虚拟环境、装依赖、检查浏览器、生成 .env
│  ├─ login_douyin.py        # 扫码登录抖音，保存登录状态
│  ├─ run_scheduled.ps1      # 计划任务调用的包装脚本
│  ├─ install_schedule.ps1   # 注册每天 18:30 的 Windows 计划任务
│  └─ uninstall_schedule.ps1 # 删除计划任务
├─ tests/                    # 离线单元测试（选题轮换、时间解析、话题截断、等待/自动点击、文风与手绘字段、小课人物与气泡）
├─ outputs/                  # 本机生成物：outputs/<日期>/01_cover.png ... + preview.html（不入库）
├─ profile/douyin/           # 本机浏览器登录态（不入库，勿提交）
├─ data/                     # history.json、临时文件（不入库）
└─ logs/                     # 运行日志 logs/<日期>.log、logs/task_scheduler.log（不入库）
```

---

## 快速开始

前置条件：Windows 10/11、Python 3.10+、已安装 Chrome 或 Edge、一个抖音创作者账号、一个 DeepSeek API Key（[获取地址](https://platform.deepseek.com/api_keys)）。

```powershell
git clone https://github.com/luckofone/douyin-ai-blogger-agent.git
cd douyin-ai-blogger-agent
```

### 1. 安装环境

```powershell
powershell -ExecutionPolicy Bypass -File tools\setup.ps1 -ApiKey sk-你的key
```

脚本会创建 `.venv`、安装 Pillow 和 Playwright、检查 Chrome/Edge，生成 `.env` 并写入 Key。也可以不加 `-ApiKey`，稍后手动编辑 `.env`：

```
DEEPSEEK_API_KEY=sk-你的key
```

> `.env`、`.venv`、`profile/`、`outputs/`、`logs/`、`data/` 都不要提交到 Git，`.gitignore` 已经排除。

### 2. 扫码登录抖音（首次，只需一次）

```powershell
.venv\Scripts\python.exe agent.py login
```

会弹出 Chrome 窗口打开抖音创作者中心，用抖音 App 扫码登录即可。登录状态保存在 `profile/douyin`，之后不用重复扫码。

- 默认等待 10 分钟（`config.json` → `douyin.login_timeout_minutes`）。
- 不要同时用另一个程序打开同一个 `profile/douyin` 目录，否则会提示浏览器已被占用。

### 3. 先只生成不发布，看看效果

```powershell
.venv\Scripts\python.exe agent.py generate
```

生成文件在 `outputs\<今天日期>\`，打开 `preview.html` 可以一次看全套图片 + 文案 + 话题。

### 4. 演练发布（填表但不点发布）

```powershell
.venv\Scripts\python.exe agent.py rehearse
```

自动选图、填标题/正文/话题并截图（`outputs\<日期>\publish_ready.png`），**绝不点击“发布”**。首次使用或感觉抖音改版时先跑这一步。

### 5. 现在手动走一次全流程

```powershell
.venv\Scripts\python.exe agent.py run --mode semi
```

`semi`：填好后通知你核对，你点“发布”，脚本检测结果；
`auto`：填好后立即自己点“发布”；
`scheduled`（默认）：填好后等到 19:00 自动点“发布”。

### 6. 注册每天 18:30 的自动任务

```powershell
.venv\Scripts\python.exe agent.py schedule install
.venv\Scripts\python.exe agent.py schedule status
.venv\Scripts\python.exe agent.py doctor
```

等价 PowerShell：

```powershell
powershell -ExecutionPolicy Bypass -File tools\install_schedule.ps1
```

> 如果 `agent.py schedule install/uninstall` 在受限终端（如低完整性沙箱、某些代理/远程执行工具）里报“拒绝访问”或“系统找不到指定的路径”，说明该终端启动的 Python 子进程拿不到 Windows 计划任务接口。请直接打开普通 PowerShell 窗口，进入项目目录运行上面的等价 PowerShell 命令。`agent.py schedule status` / `agent.py doctor` 遇到这种情况会自动回退读取 `C:\Windows\System32\Tasks\<任务名>` 的任务定义 XML 来报告状态。

说明：

- 注册名为 `DouyinAIBloggerDaily` 的 Windows 计划任务，每天 18:30（`schedule.time`）触发，以当前 Windows 用户**交互式登录**方式运行，工作目录为项目根目录；
- 脚本会执行 `agent.py run`：18:30 开始生成并填表，等到 19:00（`schedule.publish_time`）自动点击发布；
- `StartWhenAvailable`：错过触发时间（如电脑关机/休眠）时，开机后尽快补跑一次；
- 如果补跑时距离 19:00 超过 `schedule.max_wait_minutes`（默认 240 分钟），只生成图文不打开浏览器并记录待发布，等当天 18:30 正常任务（会复用已生成内容）或手动运行 `agent.py publish`；
- 到 18:30–19:00 之间请保持开机、Windows 已登录且不要手动关闭 Chrome 窗口；如果出现扫码/短信验证，按通知提示手动完成即可，脚本不会绕过。

---

## 每天运行时会做什么

`agent.py run` 对当天日期：

1. 检查 `data/history.json`：当天已 `published` 则直接跳过（除非加 `--force`）；
2. 选一个主题，调用 DeepSeek 生成 JSON 文案（失败或无 Key 时自动切换备用模板并记录原因），并检查是否含 AI 腔、emoji 或编造的真人真事，不合格自动重试；
3. 渲染 8 张手绘风卡片到 `outputs/<日期>/`，保存当天记录；
4. 按 `douyin.publish_mode` 发布：
   - `scheduled`（默认）：填好 → 等到 19:00 → 自动点发布 → 等待结果；
   - `semi`：填好 → 通知你 → 等你点发布 → 等待结果；
   - `auto`：填好 → 立即自动点发布 → 等待结果；
5. 如果未确认发布成功：把文案复制到剪贴板、打开图片文件夹、弹通知并写日志；
6. 退出码：`0` 成功/跳过；`2` 已生成但未确认发布（含“还没到发布窗口”）；`1` 运行失败。详细日志在 `logs/<日期>.log`，计划任务日志在 `logs/task_scheduler.log`。

---

## 常用命令

```powershell
# 统一 Agent 入口
.venv\Scripts\python.exe agent.py run                 # 默认 scheduled：18:30 填表，19:00 自动发布
.venv\Scripts\python.exe agent.py generate            # 只生成，不发布
.venv\Scripts\python.exe agent.py rehearse            # 演练：填好并截图，不点发布
.venv\Scripts\python.exe agent.py publish             # 复用当天已生成内容，只走发布
.venv\Scripts\python.exe agent.py login               # 扫码登录
.venv\Scripts\python.exe agent.py status              # 查看最近记录和当前计划
.venv\Scripts\python.exe agent.py doctor              # 环境诊断
.venv\Scripts\python.exe agent.py schedule install    # 注册 18:30 计划任务
.venv\Scripts\python.exe agent.py schedule status     # 查看计划任务状态
.venv\Scripts\python.exe agent.py schedule uninstall  # 移除计划任务

# 常用选项
.venv\Scripts\python.exe agent.py run --publish-at 19:00     # 指定自动点击发布时间（HH:MM）
.venv\Scripts\python.exe agent.py run --mode semi            # 改为人工点发布 / auto 立即自动发布
.venv\Scripts\python.exe agent.py generate --date 2026-12-20 # 指定日期（补做/测试）
.venv\Scripts\python.exe agent.py run --force                # 强制重新生成并再次发布（慎用！）
.venv\Scripts\python.exe agent.py run --manual               # 不启动浏览器：复制文案 + 打开图片文件夹

# 兼容旧入口（等价）
.venv\Scripts\python.exe run_daily.py --no-publish
.venv\Scripts\python.exe run_daily.py --rehearse
.venv\Scripts\python.exe run_daily.py --publish-only
```

---

## 配置说明（config.json）

| 字段 | 说明 |
| --- | --- |
| `brand.name` / `tagline` / `footer` / `handle` | 卡片上显示的品牌名、口号、结尾引导语 |
| `content.audience` / `tone` | 写给谁看、语气风格，会进入 DeepSeek 提示词 |
| `content.total_cards` | 目标卡片数（实际根据模型输出 6–10 张，默认 8） |
| `content.max_title_chars` | 标题建议长度（最多 20 字，抖音图文标题上限 20 字） |
| `content.image_width` / `image_height` | 输出图片尺寸，默认 1080×1440 |
| `deepseek.base_url` / `model` / `temperature` / `max_tokens` / `timeout_seconds` / `max_retries` | DeepSeek 调用参数，可用 `.env` 中 `DEEPSEEK_MODEL`、`DEEPSEEK_BASE_URL` 覆盖 |
| `douyin.user_data_dir` | 浏览器用户数据目录，保存抖音登录态 |
| `douyin.browser_channel` | 优先使用的浏览器通道，默认 `chrome`，失败自动尝试 `msedge` |
| `douyin.publish_mode` | `scheduled`（默认：等 `schedule.publish_time` 自动点发布）、`semi`（人工点发布）或 `auto`（立即自动点发布） |
| `douyin.login_timeout_minutes` | 扫二维码等待分钟数 |
| `douyin.confirm_timeout_minutes` | 等待发布成功的最长分钟数 |
| `schedule.time` | 每天启动时间，24 小时制 `HH:mm`，默认 18:30 |
| `schedule.publish_time` | scheduled 模式下自动点击发布的时间，默认 19:00 |
| `schedule.max_wait_minutes` | 任务启动时距离发布时间超过多少分钟就只生成不等待，默认 240 |
| `schedule.task_name` | Windows 计划任务名称 |

`.env` 可选变量：

```
DEEPSEEK_API_KEY=sk-...
DEEPSEEK_MODEL=deepseek-chat
DEEPSEEK_BASE_URL=https://api.deepseek.com
```

> 修改计划时间：编辑 `config.json` 的 `schedule.time` / `schedule.publish_time` 后，重新运行 `agent.py schedule install`。

---

## 内容与视觉规范

### 文案五条底线

1. **真实可信**：只写确定、普通人能照着做的操作和常识；不编工具功能、价格、版本号、政策条款、统计数字或“真实案例”；可能变化的写“以你手机/官网当前显示为准”；法律、医疗、金融、儿童、隐私相关用大白话说明边界；不编造“昨天同事/我朋友”这类假真人真事。
2. **普通人听得懂**：短句、口语、具体动作，术语后面接一句人话解释。
3. **不要 AI 腔**：禁用“综上所述、干货满满、保姆级、神器、一键搞定、宝子们、建议收藏、不是…而是…”等套话，不堆排比，不用 emoji。
4. **专业和亲民灵活切换**：每期至少两次明显切换，有的卡“正经讲”把原因/步骤/边界说准，有的卡“说人话”用生活类比或自嘲拉近距离。
5. **手绘笔记感**：像随手记在笔记本上的重点，不是广告文案；每张卡有手写旁批 `note`。AI 实用类选题整期至少一张可直接复制的提示词模板，行业类给普通人能直接照做的一步，生活类给可直接照着做的清单或话术。

### 选题范围（三条线）

- **AI 实用技巧（36 个）**：职场效率、求职、学习成长、家庭教育、生活实用、安全防骗、AI 入门、副业/小生意等；
- **AI 影响行业（9 个）**：客服、电商、设计、翻译、教育、自媒体、招聘、医疗、金融，从普通人视角讲变化 + 应对动作，不制造焦虑、不编行业数据；
- **生活小技巧（9 个）**：快递破损取证、手机丢失、租房交接、身份证复印件签注、冰箱生熟分开、找官方客服、手机省电、药箱清理、押金办卡凭证；这类选题不硬扯 AI。

账号卡片品牌已从“AI 每日一课”放宽为“每日一课”（`config.json` 的 `brand` 可改回或自定义）；抖音账号昵称需要你在抖音 App 里自行修改。

### 卡片字段

| 卡片 | 字段 | 说明 |
| --- | --- | --- |
| 封面 cover | `title` / `subtitle` / `sticker` / `points` | 标题 1–2 行；`sticker` 是 8 字内手写便签（如“照做就行”）；`points` 固定 3 条看点 |
| 内容 content | `tag` / `heading` / `bullets` / `example` / `note` | `tag` 只能是“正经讲 / 说人话 / 上手试 / 翻车提醒 / 划重点”；`note` 是 15 字内手写批注；`example` 是“照着做”里的可复制句子或具体动作 |
| 结尾 ending | `heading` / `summary` / `cta` / `question` | 一句话总结 + 关注引导 + 评论区问题 |

DeepSeek 偶发不合规时，`app/generator.py` 会截断超长字段、给缺失的 `tag`/`note`/`sticker` 补默认值；`style_issues()` 检查出的文风问题会让生成自动重试；备用模板（`app/fallback_templates.py`）也按同一套规范维护。

### 视觉风格

- 暖色点阵纸背景 + 轻微纸张纹理、手绘抖动描边、半透明纸胶带、荧光笔高亮、贴纸标签、行楷/楷体手写点缀；
- **固定人物「小课」**：橙色卫衣、深棕短发、星星发卡、胸前黄色“课”字工牌的手绘卡通人物，随卡片一起出现：
  - 封面：副标题下方、看点卡旁全身站着指向左下方，配手绘气泡（按选题线切换“今天学一招 / 这事跟咱有关 / 生活小提醒”）；空间不足时只露头；
  - 内容卡：右上角头肩像，按 `tag` 自动换表情——正经讲=戴眼镜认真脸、说人话=微笑、上手试=眨眼、翻车提醒=皱眉+汗滴、划重点=星星+张嘴，未知标签时轮换；
  - 结尾卡：问题卡和关注按钮之间空白够大时全身挥手 + “小课：评论区见”，空间不够时在右上角眨眼露头兜底；
  - 所有姿态/表情由 `app/mascot.py` 用 Pillow 直接画，不调用生图模型，不改变 8 张卡结构、发布流程和定时任务；
- 主要字体使用 Windows 自带的微软雅黑/Noto Sans SC（正文）与楷体/行楷（`STKAITI.TTF`、`STXINGKA.TTF`，用于手写标签和旁批）；缺失时会自动回退到其他中文字体，不会报错，只是手写感会弱一些；
- 配色集中在暖橙、奶油黄、墨黑和纸白，避免花哨的渐变或科技感蓝紫。

---

## 作为 AI Agent Skill 使用

仓库根目录的 [SKILL.md](SKILL.md) 遵循通用 Agent Skill 约定（YAML frontmatter + 操作说明）。把本仓库复制到你的 Agent 技能目录（例如 `~/.dsh/skills/douyin-ai-blogger-agent/`）后，Agent 即可根据“发抖音图文 / 今天的每日一课 / 设置 18:30 自动发布”等指令，按 SKILL.md 的步骤调用 `agent.py`。

---

## 常见问题

**Q：提示浏览器窗口已经打开 / `ProcessSingleton`？**
发布用的 Chrome 用户目录同一时间只能被一个进程使用。请关掉之前等待发布的窗口，或正在使用该目录的登录窗口，再重新运行。

**Q：怎么知道发布成功了？**
脚本检测页面跳转到 `/creator-micro/content/manage` 或出现“发布成功/作品已发布/发布完成”等提示；成功后也会弹系统通知。也可以打开抖音创作者中心 → 内容管理人工确认。

**Q：18:30 电脑还没开机 / 在睡觉怎么办？**
`StartWhenAvailable` 会在开机后尽快补跑：如果还在 19:00 前，会等到 19:00 自动发布；如果已过 19:00（同一天），会立即自动点击发布；如果补跑时间太早（例如隔天上午，距离 19:00 超过 4 小时），则只生成图文不打开浏览器，等当天 18:30 的正常任务复用内容并发布。18:30–19:00 之间如果电脑睡眠，唤醒后只要页面还在，也会立即点击发布。

**Q：自动点“发布”失败怎么办？**
查看 `outputs\<日期>\publish_error.png`、`publish_error.html` 和 `logs\<日期>.log`。脚本会弹通知提示你手动点击“发布”，并继续等待最多 `confirm_timeout_minutes` 分钟；失败时文案已复制到剪贴板、图片文件夹已打开，可手动发布。修好后用 `agent.py publish`（或 `agent.py run --publish-only`）重试。

**Q：登录过期了？**
运行 `.venv\Scripts\python.exe agent.py login` 扫码；下次定时任务运行时如发现未登录，也会弹通知并等待最多 `login_timeout_minutes` 分钟让你扫码。

**Q：定时任务没有运行？**
1. 运行 `agent.py schedule status` / `agent.py doctor` 检查任务状态；
2. 确认到点时 Windows 已登录当前用户且电脑没休眠（任务计划是交互式运行）；
3. 查看 `logs\task_scheduler.log` 和 `logs\<日期>.log`；
4. 可运行 `Start-ScheduledTask -TaskName DouyinAIBloggerDaily` 立即测试。
5. 若状态显示 `SOURCE=task_xml`，说明当前终端无法调用计划任务 API，已改读任务 XML；需要修改/重装任务时请用普通 PowerShell 运行 `tools\install_schedule.ps1` 或 `tools\uninstall_schedule.ps1`。

**Q：DeepSeek 没配置 Key 会怎样？**
自动改用内置备用模板（“用 AI 写周报”和“跟 AI 说话记住 4 句话”两套按日期奇偶轮换的完整卡片），文案同样按真实口语和手绘字段维护，但角度会循环；日志会记录原因。配置 Key 后自动使用 DeepSeek 生成。

**Q：怎样保证内容真实、不像 AI 写的、还有手绘感？**
三层保证：① 系统提示词与用户提示词都写明五条底线（真实/易懂/去 AI 腔/正经与说人话切换/手绘笔记感），禁止编造具体价格数字和“昨天同事/我朋友”这类假真人真事；② 生成后用 `style_issues()` 检查套话、营销词、机械对照、emoji 和假真人故事，不通过会自动重写（最多 `max_retries` 次）；③ 渲染器本身是手绘笔记本风：纸胶带、荧光笔、手写 tag/note/贴纸。运营者仍建议偶发内容发前人工扫一眼。

**Q：手写风字体一定要装吗？**
不需要额外下载。Windows 10/11 中文系统通常自带楷体和行楷；如果缺失，渲染器会自动回退到微软雅黑/黑体，图片仍能正常生成，只是手写标签会变成常规字体。

**Q：图片格式与数量限制？**
抖音图文需要 2–35 张图片，不支持 WebP/GIF；本工具每天输出 8 张 PNG。

**Q：能同步发到其他平台吗？**
当前只做抖音。后续可以在 `app/publisher.py` 旁增加其他平台发布器，在 `run_daily.py` 里依次调用。

**Q：费用与合规？**
DeepSeek API 每天一篇的调用量很小、费用很低。本工具通过浏览器自动化操作抖音创作者中心，平台页面/规则可能变化，使用前请自行确认符合抖音平台规则；脚本不提供验证码/风控绕过能力。

---

## 开发与测试

```powershell
# 离线单元测试（不启动浏览器、不调用网络）
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

当前覆盖：发布时间解析、话题上限 5 个与描述 1000 字截断、定时等待的浏览器关闭/验证提示处理、到点自动点击的去重与失败重试通知；`tests/test_style.py` 还覆盖文风检查（套话/营销词/emoji/假真人故事/正经讲与说人话切换）、`tag`/`note`/`sticker` 默认值、内容卡数量校验和两套备用模板的风格合规。

平台改版时，通常只需更新 `app/publisher.py` 顶部的选择器（`TITLE_SELECTOR`、`EDITOR_SELECTOR`、`LOGIN_MARKERS`、`VERIFY_MARKERS` 等），并先跑 `agent.py rehearse` 验证。

---

## 卸载 / 清理

```powershell
.venv\Scripts\python.exe agent.py schedule uninstall
```

然后按需删除 `.venv`、`profile`、`outputs`、`logs`、`data`、`.env` 即可；不会影响你的抖音账号和已发布作品。

---

## 许可证与免责声明

本项目采用 MIT 许可证（见 [LICENSE](LICENSE)），可自由用于个人与商业项目，但请保留版权与许可声明，并自行承担使用风险。数据与隐私说明见 [PRIVACY.md](PRIVACY.md)。

本项目仅用于个人内容创作的辅助与学习。自动发布依赖抖音网页版及浏览器自动化，抖音随时可能调整页面或限制自动化操作，导致发布失败或需要人工介入；请勿用于批量灌水、搬运或违反平台规则的行为。AI 生成的文案和图片可能包含错误，发布前请自行核对事实与数据。
