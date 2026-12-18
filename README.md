# douyin-ai-blogger-agent

一个可交给 AI Agent 直接运行的**抖音 AI 博主自动运营工具**：每天 18:30 自动打开抖音创作者中心，把一条“普通人用得上的 AI 技巧”生成 8 张图文卡片并填入发布页，到 19:00 自动点击发布；发布失败、登录失效或弹出验证时，会通知你人工处理。

> 仓库地址：<https://github.com/luckofone/douyin-ai-blogger-agent>  
> 许可证：MIT（见 [LICENSE](LICENSE)）· 隐私说明：[PRIVACY.md](PRIVACY.md) · Agent Skill：[SKILL.md](SKILL.md)

---

## 功能一览

- **自动选题**：36 个面向普通人的 AI 实用选题轮换，优先没用过的，避免重复；
- **AI 写文案**：调用 DeepSeek API 生成口语化、有步骤、能照做的图文文案；没有 API Key 或调用失败时自动改用内置备用模板；
- **自动做图**：Pillow 渲染 8 张 1080×1440（3:4）卡片：封面 + 6 张要点卡 + 结尾互动卡，含自动字号适配、排版和预览页；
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
│  ├─ topics.py              # 36 个选题库
│  ├─ state.py               # data/history.json 历史记录与选题去重
│  ├─ timing.py              # 日期与 19:00 发布时间解析
│  ├─ generator.py           # DeepSeek 文案生成 + 结构校验 + 备用模板
│  ├─ renderer.py            # 图文卡片渲染 + preview.html
│  ├─ notifier.py            # Windows 气泡通知
│  └─ publisher.py           # 抖音创作者中心 scheduled/semi/auto 发布（Playwright）
├─ tools/
│  ├─ setup.ps1              # 一键建虚拟环境、装依赖、检查浏览器、生成 .env
│  ├─ login_douyin.py        # 扫码登录抖音，保存登录状态
│  ├─ run_scheduled.ps1      # 计划任务调用的包装脚本
│  ├─ install_schedule.ps1   # 注册每天 18:30 的 Windows 计划任务
│  └─ uninstall_schedule.ps1 # 删除计划任务
├─ tests/                    # 离线单元测试（发布时间解析、话题截断、等待/自动点击逻辑）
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
2. 选一个主题，调用 DeepSeek 生成 JSON 文案（失败或无 Key 时自动切换备用模板并记录原因）；
3. 渲染 8 张卡片到 `outputs/<日期>/`，保存当天记录；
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

## 作为 AI Agent Skill 使用

仓库根目录的 [SKILL.md](SKILL.md) 遵循通用 Agent Skill 约定（YAML frontmatter + 操作说明）。把本仓库复制到你的 Agent 技能目录（例如 `~/.dsh/skills/douyin-ai-blogger-agent/`）后，Agent 即可根据“发抖音图文 / 今天的 AI 每日一课 / 设置 18:30 自动发布”等指令，按 SKILL.md 的步骤调用 `agent.py`。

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
自动改用内置备用模板（一篇“用 AI 写周报”的完整卡片），文案能用但每天重复；日志会记录原因。配置 Key 后自动使用 DeepSeek 生成。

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

当前覆盖：发布时间解析、话题上限 5 个与描述 1000 字截断、定时等待的浏览器关闭/验证提示处理、到点自动点击的去重与失败重试通知。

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
