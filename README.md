<p align="center">
  <img src="docs/submission/screenshots/01-feed.png" alt="OneFeed 信息流" width="880" />
</p>

<h1 align="center">OneFeed</h1>

<p align="center">一屏刷完七个平台：B 站、抖音、小红书、知乎、知乎热榜、掘金、V2EX。</p>

<p align="center">
  <a href="https://github.com/publieople/onefeed/releases/latest"><img alt="release" src="https://img.shields.io/github/v/release/publieople/onefeed?display_name=tag&sort=semver" /></a>
  <img alt="platform" src="https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-0078D4" />
  <img alt="python" src="https://img.shields.io/badge/python-3.12-3776AB" />
  <a href="LICENSE"><img alt="license" src="https://img.shields.io/badge/license-MIT-green" /></a>
</p>

<p align="center">
  <a href="https://github.com/publieople/onefeed/releases/latest"><b>下载 Windows 安装包</b></a>
  &nbsp;·&nbsp;
  <a href="docs/plan-2026-12-05-distribution-and-douyin-cli.md">设计与发布方案</a>
  &nbsp;·&nbsp;
  <a href="https://github.com/publieople/onefeed-plugins">插件仓库</a>
</p>

> 只读、本机、可卸载：不点赞、不评论、不发帖，数据只存在你自己电脑上。

## 为什么是 OneFeed

同一个人每天要开七个 App、来回切换，才能看完自己真正关心的内容。OneFeed 把七个平台的**个人信息流**拉到一个本地面板里，不用来回切，也不把你的账号数据送上线。

| | 七个 App 来回切 | RSS 阅读器 | 自建爬虫 | **OneFeed** |
|---|---|---|---|---|
| 平台覆盖 | 全，但要一个个开 | 只有开放 RSS 的站 | 自己写，平台一改就挂 | 7 个平台，插件化 |
| 登录方式 | 各自登录 | 多数不用登录 | 自己处理 cookie | 扫一次码，cookie 存本机 |
| 是否上云 | 内容在云上 | 取决于服务 | 取决于你 | **纯本机** |
| 能看评论 | 能 | 不能 | 自己写 | 能（可翻页） |
| 安装难度 | 装 7 个 | 装 1 个 | 写代码 | 装 1 个 |

## 现在能做什么

**一条时间线混排七平台**：卡片标出来源、类型、时间、作者与互动数；缺封面走占位块，不硬拉图。

**关注页**：顶栏切「关注」，只看你关注的人，支持列表 / 按作者时间线 / 紧凑三种布局；B 站能同步全部关注名单（实测 602 个）并从平台补作者历史作品。

**收藏页**：抖音收藏夹单独一条通道，登录后抓一轮，与信息流刷新互不影响。

**详情页**：正文、可翻页的评论区、三档 AI 总结（一句话 / 摘要 / 长文）、右栏追问；B 站视频能在卡片里直接播。

**AI 与 Agent**：左栏 Agent 工作台支持「只看 AI 和上海相关的」这类一句话过滤、打开条目、批量总结、停止；跑完把过程折成一行，只留结果。

**插件市场**：装 / 卸 / 更新插件，sha256 校验，可订阅远程清单；插件崩了只影响自己那张卡。

**本机运行**：`127.0.0.1` 起一个本地服务，浏览器打开即用；V2EX 等站点需要代理时可单独配置。

## 安装

1. 到 [Releases](https://github.com/publieople/onefeed/releases/latest) 下载 `OneFeed-Setup-*-win64.exe`；
2. 双击安装（per-user，装到 `%LOCALAPPDATA%\Programs\OneFeed`，不需要管理员）；
3. 启动后浏览器自动打开；到「设置 → 登录态」扫码登录想看的平台，回信息流点「现在刷新一轮」。

不想装安装包也可以直接跑目录版：解压 `OneFeed-*-win64.zip`，双击 `OneFeed.exe`。

**系统要求**：Windows 10 / 11 x64；需要本机有 Chrome 或 Edge（插件用系统浏览器抓登录态，不额外打包 Chromium）。

## 截图

| 信息流 | 插件市场 |
|---|---|
| ![信息流](docs/submission/screenshots/01-feed.png) | ![插件市场](docs/submission/screenshots/02-market.png) |
| **关注名单** | **详情页 Agent** |
| ![关注](docs/submission/screenshots/03-following.png) | ![详情](docs/submission/screenshots/04-item-agent.png) |

## 它是怎么拼起来的

主仓库只放**宿主**（运行时、数据契约、呈现、调度），一个平台的代码都不留。每个平台是独立插件，放在 [`publieople/onefeed-plugins`](https://github.com/publieople/onefeed-plugins)。

```
插件（plugin.json + index.js）
        ↓ pull(ctx, {limit, cursor})
宿主：QuickJS 沙箱子进程 → 能力层（http / cli / browser）→ RawItem → 统一 Item → 卡片
```

插件引擎三选一：`http`（直接请求公开接口）、`cli`（调平台 CLI，如 `bili`）、`browser`（复用系统 Chrome 的登录态截接口响应）。插件只能调 manifest 里声明的能力，碰不到宿主数据库和凭证。

插件规范见 [`specs/002-plugin-arch/spec.md`](specs/002-plugin-arch/spec.md)，插件市场清单：

```
https://cdn.jsdelivr.net/gh/publieople/onefeed-plugins@main/registry.json
```

## 从源码跑

```bash
uv sync                                  # Python 3.12，读 .python-version
uv tool install bili-agent               # 只有 B 站插件需要
cd web && npm install && npm run build && cd ..   # 改了前端才需要；dist 已入库
uv run python -m onefeed                 # 起服务并打开浏览器
uv run python -m onefeed --preflight     # 只做现场自检
uv run python -m onefeed --demo          # 零网络演示模式
```

跑验收：

```bash
uv run python tests/run_all.py --offline
```

打 Windows 安装包（需要 PyInstaller 与 Inno Setup 6）：

```bash
uv run python scripts/build_windows.py
```

产物在 `dist/`：onedir 目录、zip、`OneFeed-Setup-*-win64.exe`。安装包整包验证用 `scripts/verify-installer.ps1`（静默安装 → 查 7 个插件 → 起服务访问 `/api/health` → 静默卸载）。

## 常见问题

**Windows 提示「未知发布者」？** 安装包暂未做代码签名，SmartScreen 会拦一次；点「更多信息 → 仍要运行」。
**需要额外装 Chrome 吗？** 系统里有 Chrome 或 Edge 就行，不打包 Chromium；插件通过 CDP 连本机浏览器。
**数据存在哪？** 默认 `~/.onefeed`（数据库、浏览器档案、cookie），可用 `ONEFEED_HOME` 改到别处；卸载不会自动删这个目录。
**为什么不能点赞/评论/发帖？** 只读是本项目的边界：写操作要被平台风控，也会把「本机只读」变成「云端代操作」。
**抖音为什么有时抓不到？** 抖音未登录时 `/follow` 会兜底返回推荐流，插件现在会先判活再抓，未登录直接提示去扫码，不再把推荐当关注。
**macOS 有吗？** 目前只出 Windows 包；宿主是 Python + 本地 Web，macOS 包在计划里。

## 边界与免责

- 只读自己的账号，数据只在本机；不上云、不做多用户；
- 复用平台网页端公开接口或官方 CLI，不逆向签名、不接第三方付费接口；
- 不做自动评论 / 发布 / 私信；
- 平台改接口导致抓不到时，会降级（缓存 / 演示快照）并在界面上说清楚原因；
- 本项目与各内容平台无隶属关系；请遵守各平台用户协议，风险自负。

## 文档

- 分发、打包、抖音插件路线图：[`docs/plan-2026-12-05-distribution-and-douyin-cli.md`](docs/plan-2026-12-05-distribution-and-douyin-cli.md)
- 抖音插件缺口与 0.5.0 范围：[`docs/douyin-plugin-gap-2026-12-05.md`](docs/douyin-plugin-gap-2026-12-05.md)
- 关注流 / 关注名单 / 灯箱 / Agent 自动刷新：`docs/following-*.md`、`docs/lightbox-zoom-2026-11-25.md`、`docs/agent-auto-refresh-2026-11-25.md`
- 比赛材料与截图：`docs/submission/`

MIT License © 2026 OneFeed contributors
### 原生 RSS 订阅（开发版）
设置 → 订阅与来源 → RSS 订阅可配置 RSS、Atom 或 JSON Feed 地址；RSSHub 支持 `rsshub://路由`（实例可自定义）。
支持 Folo 等阅读器的 OPML 预览、导入及导出，保留分组和去重；导入或添加后需手动刷新。
订阅条目与平台插件共享信息流、详细阅读、收藏、搜索和已有 AI 摘要功能。Agent 可列出订阅、按源/时间检索、定位、整理内容；指定源刷新和收藏/标记需要逐目标确认。
私人订阅 URL 可能含访问凭据，请勿分享导出的 OPML。默认禁止访问非公网地址；自建服务需要在订阅页授权确切 URL。

#### Agent 联网发现订阅（开发版）
Agent → 发现来源可直接输入网站 URL，或配置 SearXNG JSON Search API 后搜索公开平台/博主。
系统检查网页声明的 RSS / Atom / JSON Feed；没有原生 Feed 时，可用 RSSHub 官方路由目录匹配公开主页并验证。
Agent 可执行同一发现工作流，展示搜索与路由证据；已解析验证的候选经确认即可直接添加到订阅列表，不自动再次刷新。
搜索与 RSSHub 地址在设置 → 订阅与来源 → 连接配置；搜索需实例启用 JSON 支持。默认不使用未配置的公共搜索服务，不接触账号 Cookie 或私钥。
复杂或未取得准确参数的 RSSHub 路由不会盲试；公共实例可能限制访问，自建实例可按需要配置。

### 关注列表与 Agent（v0.5.0）
顶栏保留信息流、关注列表、Agent、收藏四个入口；齿轮打开分类设置。关注列表整合动态、关注的人、主题关注和简报；Agent 内可管理记忆及插件草稿；收藏统一收藏夹、稍后再看、平台收藏及 AI 摘要。
- **持续关注**：选择关键词、平台/指定 RSS 来源、频率（至少 15 分钟）及通知开关。默认只检查本地缓存；可明确启用刷新已有 RSS 源。应用必须运行，退出后不执行，重启后只补一次到期检查，不补发所有错过的历史通知。
- **收件箱**：匹配到未见过的新条目才产生本地简报，显示来源、命中内容及可打开的原始条目。可标记已读；不发送外部消息，也不需要模型。可让 Agent 对现有简报进一步整理；也可逐任务明确开启 AI 精炼，仅在新匹配条目时向已配置模型发送脱敏标题/短摘要，单轮一次无工具调用，可能消耗额度，失败仍保留本地简报。
- **记忆与会话**：用户明确保存并可随时关闭、修改或删除；服务端持久化会话及压缩上下文。运行中断后旧确认失效，不会自动重放；过期运行租约最长约两分钟自动闭合。当前锁定 Pydantic AI 2.70.0，使用稳定 Capability 和 ProcessHistory，计划、事件流水、确认和后台任务由本地 SQLite 驱动，不引入未经验证的 Harness 依赖。
- **插件草稿**：为公开网站生成无权限的离线 manifest、CommonJS 模板与 RawItem fixture，真实宿主清单和数据映射验证，可下载 ZIP。此草稿不会采集真实网站内容，不会安装或执行代码；开发后需人工审查、权限确认和 QuickJS 隔离测试。
- Agent 的关注任务、记忆、刷新、收藏、插件草稿等写操作均需确认具体目标；当前版本不从网页内容自动创建任务或记忆。
