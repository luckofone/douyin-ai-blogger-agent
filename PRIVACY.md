# 隐私与数据使用说明

本项目是一个**完全在本地运行**的个人自动化工具。作者不运营任何服务器，不收集、不上传、不出售任何用户数据，也没有统计/埋点/遥测。

## 仓库里不包含什么

Git 仓库只包含程序代码、模板配置和文档，**不包含**以下任何内容：

- 你的 DeepSeek API Key（只存在本机 `.env`，`.env` 已被 `.gitignore` 排除）；
- 抖音/浏览器登录态（`profile/douyin/`，已被 `.gitignore` 排除）；
- 你生成或发布的笔记文案、图片、截图（`outputs/`，已被 `.gitignore` 排除）；
- 运行历史（`data/`，已被 `.gitignore` 排除）；
- 运行日志（`logs/`，已被 `.gitignore` 排除）；
- 任何个人账号名、头像、粉丝数据或页面 DOM 快照。

## 本机产生的数据

| 路径 | 内容 | 是否入库 | 建议 |
| --- | --- | --- | --- |
| `.env` | `DEEPSEEK_API_KEY` 等环境变量 | 否 | 仅本机保存，不要发给他人 |
| `profile/douyin/` | Chrome 用户目录与抖音登录 Cookie | 否 | 视同账号密码，不要打包分享 |
| `outputs/<日期>/` | 生成的图文卡片、预览页、发布页截图、出错 HTML | 否 | 截图可能含账号名、作品信息，不要上传 |
| `data/history.json` | 每日选题、标题、发布状态、时间 | 否 | 可随时删除（仅影响去重和跳过判断） |
| `data/tmp/` | Playwright 临时文件 | 否 | 可删除 |
| `logs/` | 运行日志（含标题、错误信息） | 否 | 可删除 |
| `.venv/` | 本地 Python 依赖环境 | 否 | 可重建 |

## 运行时的外部通信

只有在执行生成/发布时，本工具才会访问以下第三方服务，且均使用你自己的账号与密钥：

1. **DeepSeek API**（`https://api.deepseek.com`）：发送给模型的内容只有 `config.json` 中的账号定位、语气要求、选题名称、近期已发标题列表和日期，不包含你的抖音账号、密码、Cookie 或其他个人身份信息；
2. **抖音创作者中心**（`https://creator.douyin.com`）：通过本机 Chrome/Edge 浏览器访问，使用你扫码登录后的会话；图片和文案直接从本机上传，不经过作者的服务器；
3. **GitHub**：仅在你执行 `git push` 时，将代码与文档同步到你自己的仓库。

本工具不提供验证码识别/绕过功能；遇到登录失效、短信验证或安全验证时，只弹出通知等待你本人处理。

## 使用与分享时的注意事项

- 不要把 `.env`、`profile/`、`outputs/`、`logs/`、`data/` 上传或提交到公开仓库（`.gitignore` 已默认排除；提交前请再运行 `git status` 核对）；
- API Key 建议在 DeepSeek 控制台设置用量上限，泄露后立即吊销重发；
- 在公共电脑上使用后，用 `agent.py schedule uninstall` 移除计划任务，并删除 `.venv`、`profile`、`outputs`、`logs`、`data`、`.env`。

## 删除数据

按以下步骤即可彻底清理：

```powershell
.venv\Scripts\python.exe agent.py schedule uninstall
# 然后删除 .env、profile、outputs、logs、data 目录或文件
```

删除本机数据不会影响你的抖音账号或已发布作品。

## 第三方与许可

- 本项目代码采用 MIT License（见 [LICENSE](LICENSE)），版权归 luckofone 所有；
- 页面自动化选择器参考了社区公开经验，但仓库**不包含**任何第三方项目源码；开发过程中用于研究的外部代码文件已从仓库与发布内容中移除；
- 使用本工具即表示你自行确认符合抖音平台规则与所在地法律法规。
