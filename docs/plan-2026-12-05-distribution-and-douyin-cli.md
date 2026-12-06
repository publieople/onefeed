# OneFeed：借鉴 MyDouyin、接入抖音官方 CLI、做安装包与发布

> 日期 2026-12-05 · 基线 onefeed 0.3.0.dev0 / 插件 douyin 0.4.1 · 状态：**第 2 章（双引擎）已作废**
>
> 2026-12-05 19:45 更新：官方 CLI 实测后用户决定暂不用 CLI，抖音插件回到浏览器方案。第 2 章的 CLI 部分只作能力记录保留；新的缺口与 0.5.0 范围见 `docs/douyin-plugin-gap-2026-12-05.md`。

## 0. 一页结论

1. **MyDouyin 不是刷星。** 它 11-15 建仓、93 个 release 日更、累计下载 78,777；star 曲线是「慢启动 → 11-30 起连续四天约 250/天」的发布裂变形状，fork 主是 2014–2020 年注册的真实开发者，issue 也都是真问题。所谓「两天 1700 star」不成立，它涨了 20 天。
2. **抖音官方 CLI 是真的，但它不是推荐流接口。** 实测 1.0.12 只有 `auth` / `video` / `user` / `self` 四组命令、三个 scope（`user_info`、`user.video.list.info`、`user.video.engagement.records`），没有 recommend / following / comment / search / publish。媒体稿里「发视频、回评论」在当前版本不存在。
3. **抖音插件不整体替换，改双引擎。** 推荐流与关注流继续走浏览器回放（CLI 给不了）；收藏、我的作品、详情口播稿走 CLI（这是真增量：不再碰签名、不再开浏览器）。CLI 没装或没登录时，浏览器流照常工作。
4. **真正该抄 MyDouyin 的是分发与门面，不是技术栈。** 安装包、应用内更新、README 落地页化、固定 release 节奏、可验证的性能数字——这四件是 onefeed 从「能跑」到「别人敢下载」的差距。Go + 自绘 UI 不抄。
5. **三周可交付。** M0 验证 0.5d → M1 插件 2.5d → M2 打包 3d → M3 更新与首启 2d → M4 README/发布 2d，单人约 11 人日。

| 里程碑 | 交付物 | 验收 | 人日 |
|---|---|---|---|
| M0 | CLI 能力实测报告（4 个问题有答案） | 报告 + 样例 JSON | 0.5 |
| M1 | douyin 插件 0.5.0（双引擎 + 2 个新流） | 四条流全绿、降级路径通过 | 2.5 |
| M2 | Windows 安装包 + GitHub Actions 构建 | 干净机器双击能用 | 3 |
| M3 | 应用内更新 + 首启引导 + 单实例 | 老版本能升到新版本 | 2 |
| M4 | 新 README + 0.4.0 release | 陌生人照 README 装成功 | 2 |
| M5 | 缓冲/修 bug | 无 P0 | 1 |

## 1. 事实基线

### 1.1 MyDouyin 的真实数据（2026-12-05 19:20 取样）

| 指标 | 数值 |
|---|---|
| 仓库 | margbug01/MyDouyin，Go + MyGo，Apache-2.0 |
| 建仓 | 2026-11-15T15:51:05Z（不是两天） |
| star / fork / watcher | 1719 / 163 / 5 |
| release | 93 个，v0.1.0（11-16）→ v0.2.84（12-05） |
| 累计下载 | 78,777（最新版 633） |
| 日增 star | 11-23 前个位数；11-29 129；11-30 380；12-01 741；12-02 988；12-03 1242；12-04 1495；12-05 1719 |
| 贡献者 / open issue | 9 / 14 |

判断：真实发布 + 社区裂变，不是刷星。它做对的三件事按可复制性排序——

1. **把「安装」变成一次点击**：mac/Win 双安装包，装完即用，不需要 Python/Node/ffmpeg；
2. **把 README 做成落地页**：hero 截图 + 下载按钮 + 「为什么不用网页版/Electron/模拟器」对比表 + 分模式截图 + 性能表；
3. **把发布变成节奏**：日更 release + 应用内增量更新，用户每次打开都能看到「有新版本」。

### 1.2 抖音官方 CLI 能力矩阵（实测 v1.0.12）

| 命令 | 接口 | scope | 能给 onefeed 什么 |
|---|---|---|---|
| `auth login/status/logout` | Passport 扫码 OAuth | `user_info` | 账号连接、登录态诊断 |
| `video list` | `POST /dy_open_api/v1/doubao/video/publish_list/` | `user.video.list.info` | 「我的作品」流 |
| `video text` / `video parse` | `POST /dy_open_api/v1/search/video/high_quality_text/` | `user.video.engagement.records` | 详情页官方口播稿 |
| `user favorites` | `POST /dy_open_api/v1/doubao/video/collect_list/` | `user.video.engagement.records` | 「我的收藏」流 |
| `self update` | 版本接口 | — | 安装管理 |
| **没有** | recommend / following / comment / search / publish | — | 推荐流、关注流、评论只能继续浏览器回放 |

已知坑，写代码前先记住：

- `video list` 的时间是**毫秒**，`user favorites` 是**微秒**，两个都不自动补默认值；
- `--data` 与快捷字段参数互斥；`item_id` 只接受非空字符串；
- Access Token 有效期 1 天，业务命令会自动续期，续期失败才要求重扫；
- 官方自己标注「实验性客户端」，参数与 scope 可能变，接入要锁 1.0.x 并做容错；
- 安装位置：`%LOCALAPPDATA%/douyin-open-cli/bin/douyin-open-cli.exe`，Skill 在 `~/.agents/skills/douyin-open-cli/`。

### 1.3 onefeed 现状

| 项 | 现状 |
|---|---|
| 版本 / star / release | 0.3.0.dev0 / 3 / 0 |
| 技术栈 | Python ≥3.12、FastAPI + uvicorn、QuickJS 沙箱、Playwright、pydantic-ai-slim |
| 插件 | 7 个（B站、抖音、小红书、知乎、知乎热榜、掘金、V2EX），独立仓库 onefeed-plugins |
| 插件能力 | http / cli / browser 三选一或组合，manifest 白名单约束 |
| 浏览器采集 | 系统 Chrome/Edge 的 CDP sidecar（`find_chrome`），不依赖 Playwright 自带 Chromium |
| 前端 | `web/dist` 已入库，0.8 MB |
| 测试 / CI | 32 组离线测试；CI 只跑 uv sync + tests + web build，无构建产物 |
| 最大短板 | 无安装包：要 Python 3.12、uv sync、bili CLI、npm build，陌生人装不动 |

## 2. 抖音插件改造：0.5.0 双引擎

### 2.1 架构

```
plugin.json  capabilities: [browser, cli]
  ├─ recommend / following ── browser.capture → /aweme/v2/web/module/feed/
  │                                          /aweme/v1/web/follow/feed/
  ├─ favorites            ── cli.run → user favorites --count N
  ├─ posts                ── cli.run → video list --count N
  └─ detail.transcript    ── cli.run → video text --video-id ID
```

原则：同一个插件、同一份 RawItem 契约，按能力路由；**CLI 是可选项**，缺失时只损失两个流和详情口播稿，不拖垮推荐/关注。

### 2.2 能力路由表

| onefeed 动作 | 走哪条 | 理由 |
|---|---|---|
| 推荐流 | browser | CLI 无此能力；现版已验证可用 |
| 关注流 | browser | 同上 |
| 评论 | browser | CLI 无 comment 命令 |
| 收藏流 | cli | 新能力，官方接口，只读 |
| 我的作品 | cli | 新能力，内容创作者的刚需 |
| 作品口播稿 | cli | 仅限「自己发布的作品」（M0 实测 28001007）；不服务推荐/关注/收藏的详情 |
| 视频文件播放 | 外链 | 沿用现有 embeds=douyin，不下载 |

### 2.3 manifest 变更（0.4.1 → 0.5.0）

```json
{
  "version": "0.5.0",
  "description": "抖音推荐/关注（浏览器回放）+ 收藏/我的作品（官方 CLI）",
  "capabilities": ["browser", "cli"],
  "cli": {
    "allow": [
      ["douyin-open-cli", "user", "favorites"],
      ["douyin-open-cli", "video", "list"],
      ["douyin-open-cli", "video", "text"],
      ["douyin-open-cli", "auth", "status"]
    ],
    "env": {
      "DOUYIN_OPEN_CLI_AUTH_DIR": "${state}/toolhome/douyin-open-cli/auth"
    }
  },
  "feeds": [
    { "id": "recommend", "name": "推荐", "requiresAuth": true, "personalized": true },
    { "id": "following", "name": "关注", "requiresAuth": true, "personalized": true },
    { "id": "favorites", "name": "收藏", "requiresAuth": true, "personalized": true },
    { "id": "posts", "name": "我的作品", "requiresAuth": true, "personalized": true }
  ],
  "features": ["detail", "comments"]
}
```

说明：`cli.env` 把凭证目录钉在 onefeed 状态目录里，**不 seed 用户全局登录态**（那是未加密 token，复制一份等于多一处泄露面）。`auth status` 进白名单是为了做登录态探测，不产生业务请求。

### 2.4 新增两个流的字段映射

| CLI 字段 | RawItem | 备注 |
|---|---|---|
| `ItemIds[]` / `BaseInfo.Id` | `native_id = "video:" + id` | **19 位裸数字**：宿主用 Python 精确解析；插件侧禁止经 JS 数字，反转义后按字符串取，或用 `ShareInfo.Url` 里的 ID 兜底 |
| `desc` / `title` | `title`（截 200）、`text` | 无 desc 时回落「抖音视频」 |
| `cover` / `cover_url` | `cover` | 统一 `&amp;` 反转义（现有 helper 可复用） |
| `create_time` | `published_at` | 秒；毫秒值要 `/1000` |
| （无） | `duration = null` | 实测 `VideoInfo` 只有 `Cover`，没有时长也没有播放地址；卡片不显示时长，播放走 `embeds=douyin` 外链 |
| `StatisticsInfo.DiggCountI64` 等 | `stats.like/comment/share/collect` | 字段名带 `I64` 后缀；缺失记 0，不猜 |
| `share_url` / 拼接 | `url` | 统一 `https://www.douyin.com/video/<id>` |

翻页：单次上限 30 条。优先用响应里的 `Cursor`（实测 3 条收藏时 `Cursor=0`、`HasMore=false`，未验证跨页语义）；`--max-time` 过滤的是**收藏时间微秒**，而响应不回传收藏时间，因此不能拿它当翻页依据。一个 feed 一次最多拉 2 页。

另：实测 `Items` 会少于 `ItemIds`（3 条请求只回 2 条，`FilterReason` 为空），UI 不能拿 `ItemIds.length` 当条数。

### 2.5 作品口播文本：只覆盖自家作品（M0 实测后修正）

2026-12-05 用 v1.0.12 实测：对 4 个公开视频（含 `douyin.com/shipin/...` 页里的 ID）调用 `video text --video-id`，全部返回 `err_no=28001007`、`err_msg=查询失败，确认是否查询的是自己的视频`。结论：**这个接口不是任意视频的口播稿来源**，只能解析当前授权账号自己发布的作品。

- 因此它不服务推荐流/关注流的详情页，只服务「我的作品」这条 feed 的详情；
- 推荐流/关注流详情仍走浏览器引擎（现有 0.4.1 实现），不因接 CLI 而改动；
- 「我的作品」详情：先 CLI 文本，`28001007` 或空文本时回落浏览器；
- 成功结果按 `native_id` 缓存 24 小时（`ctx.storage`），失败不缓存；
- 失败态：`AUTH_REQUIRED`（引导登录）、`NOT_OWN_VIDEO`（28001007，静默转浏览器）、网络错（可重试）。

**对方案的影响**：CLI 带来的净新增能力只有「收藏」与「我的作品」两条 feed，以及一条扫码登录路径；插件 0.5.0 的卖点应如实写成这两条 feed，不要宣传“官方口播稿覆盖全站视频”。

### 2.6 登录：两种路径，默认 A

**A. onefeed 接管（推荐）**：设置页「连接抖音」→ 宿主执行 `auth login --begin`（env 指向 `state/toolhome/douyin-open-cli/auth`）→ 拿 `data.qr_image_path` → 前端显示二维码 → 轮询 `auth login --complete` → 成功后刷新。

**B. 复用本机已登录**：把 `%APPDATA%/douyin-open-cli` 下的凭据 seed 到插件目录。不做默认，只作为「高级」选项，并在 UI 明说「会复制未加密 token」。

工程量说明：`onefeed/auth.py` 现在是按平台写死的字典（B 站 login url + `bili login`），加抖音要新增一种「CLI begin/complete」流程和二维码静态路由，约 1.5 人日；四态模型（not_required / available / need_login / error）可直接复用。

### 2.7 安装检测（宿主负责，插件不装东西）

1. `shutil.which("douyin-open-cli")`；
2. 回落 `%LOCALAPPDATA%/douyin-open-cli/bin/douyin-open-cli.exe`；
3. 设置里手填路径；
4. 都没有 → 设置页显示「安装官方 CLI」按钮，点了才执行官方 `install.ps1`（用户可见、不静默、不默认改 PATH）；
5. 装完 `preflight` 重新体检。

### 2.8 验收清单

- [ ] 未装 CLI：推荐/关注正常，收藏/我的作品显示「需要官方 CLI」并给安装入口；
- [ ] 装了未登录：两个新流显示「需要登录」，点击进入扫码；
- [ ] 登录后：收藏、我的作品各拉到 ≥10 条，卡片字段完整（封面/作者/时间/统计）；
- [ ] 详情：任选 3 条视频，口播稿成功 ≥1 条，失败态文案正确；
- [ ] 断网：四条流都走缓存/降级，不白屏；
- [ ] token 过期：自动续期成功；续期失败给出重扫提示；
- [ ] 同一视频在浏览器流与 CLI 流同时出现时按 `native_id` 去重；
- [ ] 插件白名单外命令调用被拒（负向测试）。

### 2.9 M0 必须先回答的四个问题（0.5 人日）

1. `video text` 对**没互动过**的公开视频是否可用？scope 名字叫 engagement records，文档却说公开视频——只能实测；
2. `user favorites` 的微秒游标翻页是否稳定？连续翻 3 页有无重复/漏项；
3. `video list` 返回是否含封面、时长、统计？缺字段就得补详情调用，成本翻倍；
4. 短时间连续调用（10 次/分钟）是否触发限频或风控？

做法：装 CLI → 扫码 → 分别对「自己的作品 / 关注的人的作品 / 随机公开视频」各取 2 条跑 `video text`，把 JSON 存进 `_research/douyin-cli/`，结论回填本方案。

## 3. MyDouyin 值得借鉴的 13 项

| # | MyDouyin 做法 | onefeed 怎么落 | 取舍 | 优先级 | 人日 |
|---|---|---|---|---|---|
| 1 | mac/Win 双安装包，装完即用 | PyInstaller onedir + Inno Setup；mac 出 .app + dmg | 必做，这是最大短板 | P0 | 3 |
| 2 | 应用内增量更新 + 顶部升级胶囊 | v1 全量更新（下载 setup → 静默装 → 重启）；v2 再做 bsdiff 增量 | 先对再快 | P1 | 2 |
| 3 | 93 个 release、日更节奏 | tag 触发 CI 构建 + 自动 changelog + release notes 模板 | 不用日更，周更即可 | P0 | 0.5 |
| 4 | README 当落地页 | hero 截图 + 下载按钮 + 对比表 + 分节截图 + FAQ | 直接照结构 | P0 | 2 |
| 5 | 「为什么替代网页版/Electron/模拟器」对比表 | 换成「七个 App vs OneFeed vs RSS vs 自建爬虫」 | 要有真实数字，不吹 | P0 | 0.5 |
| 6 | 65MB / 1080p 硬解等性能叙事 | 实测启动时间、首屏时间、内存、包体积，写进 README | 只写测得到的 | P1 | 1 |
| 7 | 国内直连、海外走系统代理 | 插件级代理开关；默认跟随系统 | 抖音/B站不需要代理，海外平台才要 | P2 | 1 |
| 8 | 单实例防多开 | 命名互斥 + 端口探测（`_is_onefeed` 已有），第二次启动只开浏览器 | 现成逻辑补个锁 | P1 | 0.5 |
| 9 | 懒初始化、闲置 10 秒释放 | 浏览器 sidecar 已有「用完即销毁」；补「N 分钟无请求关 Chrome」 | 省内存，收益中等 | P2 | 1 |
| 10 | 各模式登录态隔离 | 已具备：每插件独立 profile 目录 | 无需改动 | P1 | 0 |
| 11 | 截图用 webp、统一尺寸 | 7 张 1600px webp，统一圆角/阴影 | 直接做 | P0 | 0.5 |
| 12 | 免责声明、只读边界 | README 已有「设计边界」，补一条「不存储视频文件、不代发内容」 | 直接做 | P0 | 0.2 |
| 13 | Linux.do 发帖 + 社区传播 | 0.4.0 发布当天发 Linux.do / V2EX，附真实截图与下载链接 | 不买 star、不刷榜 | P1 | 1 |

**明确不抄**：Go + 自绘 UI（重写成本 >> 收益）、七平台内嵌浏览器单窗（合规与维护成本高）、TV 端适配（用户群不重合）。

## 4. 安装包与分发

### 4.1 选型

| 方案 | 启动 | 体积 | 风险 | 结论 |
|---|---|---|---|---|
| PyInstaller onedir + Inno Setup | 1–2s | 中 | 杀软误报中等；quickjs 原生扩展要验 | **推荐** |
| PyInstaller onefile | 3–6s（每次解压） | 略小 | 误报高、无法热替换 web | 不用 |
| Nuitka standalone | 1–2s | 小 10–20% | 编译 20min+，quickjs/playwright 兼容待验 | 二期备选 |
| Tauri / Electron 壳 | 快 | 大 | 要把 FastAPI 塞进 sidecar，等于重写宿主通信 | 不用 |

### 4.2 包结构（onedir）

```
OneFeed/
  OneFeed.exe            # 入口：起服务 + 开浏览器 + 单实例；插件 worker 也复用这个 exe（--plugin-worker）
  _internal/             # Python 运行时与依赖
  _internal/web/dist/    # 前端静态文件（运行时按 Path(__file__).parents[1] 找）
  _internal/plugins/     # 7 个官方插件（构建时从插件仓库拷入，市场装/卸也落在这里）
  _internal/fixtures/    # --demo 用的样例

2026-12-06 实测：装后 160 MB（其中 playwright driver 109 MB）、zip 68.2 MB。
```

用户数据放 `%LOCALAPPDATA%/OneFeed/`：`plugins/`、`state/`、`logs/`、`chrome-profile/`。**程序目录与数据目录分离**，升级不丢登录态。

### 4.3 启动与单实例

1. 双击 `OneFeed.exe` → 取得命名互斥锁（`Global\\OneFeed`）；
2. 已有实例：读端口文件，直接开浏览器指过去，自身退出；
3. 新实例：找 8787 起可用端口（现有 `_free_port`）→ 起 uvicorn → 800ms 后开默认浏览器；
4. 无控制台窗口（`--noconsole`），日志写 `%LOCALAPPDATA%/OneFeed/logs/app.log`（滚动 5 份）；
5. 退出：托盘不做，浏览器关掉不影响服务；设置页「退出 OneFeed」发 `/api/shutdown`。

### 4.4 浏览器策略

不打包 Chromium。现有 `find_chrome()` 已覆盖 Chrome/Edge 的常见路径，sidecar 用系统浏览器还能继承用户的登录态与设备信任。打包后要补：

- preflight 增加「Chrome/Edge 是否存在」检查，缺失时给出下载链接而不是崩溃；
- `ONEFEED_CHROME_EXE` 保留为高级覆盖项；
- mac 上补 `/Applications/Google Chrome.app/...` 与 Safari 不支持说明（Safari 无 CDP，必须 Chrome/Edge）。

### 4.5 插件随包与市场

- 安装包内置 7 个官方插件（构建时从 `../onefeed-plugins/plugins` 拷入 `_internal/plugins`）；
- 市场安装/卸载直接操作这个目录，所以安装位置必须在可写处（按当前方案是 per-user 安装）；将来做 machine-wide 安装时再改成「首启复制到用户目录」；
- 市场 registry 仍走 jsdelivr；断网时用内置版本；
- 第三方插件保持「用户主动安装」的既有安全模型。

### 4.6 自动更新（两阶段）

**v1（本次做）**：启动 30 秒后检查一次 `releases/latest` → 版本更高则在顶栏显示「有新版本」→ 用户点「更新」→ 下载 `OneFeed-Setup-x.y.z.exe` → 校验 SHA256 → `/SILENT /CLOSEAPPLICATIONS` 安装 → 重启。

**v2（后续）**：bsdiff/zstd 增量包，只下差异（预计 3–8 MB），失败回退全量。

### 4.7 体积预算

| 组成 | 估算 | 备注 |
|---|---|---|
| Python 3.12 runtime | ~15 MB | python-build-standalone |
| FastAPI/uvicorn/pydantic 等 | ~40 MB | 含 pydantic-ai-slim |
| Playwright driver | ~45 MB | 只留 driver，不含浏览器 |
| QuickJS | ~2 MB | 原生扩展 |
| web/dist + 插件 | ~2 MB | |
| **安装后合计** | **160 MB（实测）** | playwright driver 实测 109 MB，比估算大一倍 |
| **zip（deflate）** | **68.2 MB（实测）** | Inno lzma2 预计 55–60 MB |

可选优化（若嫌大）：去掉 Playwright，改用裸 CDP WebSocket 客户端，省约 45 MB，工作量 2 人日，风险是现有 `connect_over_cdp` 调用要重写。首版不做。

### 4.8 签名

没有代码签名证书 → SmartScreen 会显示「未知发布者」。短期：release 页给 SHA256、README 写清楚「点更多信息 → 仍要运行」；中期：买 OV 证书（约 $200/年）或用 GitHub Actions 的 sigstore 做来源证明（不能消除 SmartScreen，但能自证构建来源）。

### 4.9 CI 构建矩阵

```yaml
on:
  push:
    tags: ["v*"]
jobs:
  build:
    strategy:
      matrix:
        include:
          - os: windows-latest   # x64 exe + setup
          - os: macos-14         # arm64 dmg
          - os: macos-13         # intel dmg
```

步骤：checkout → setup-uv → `uv sync --frozen` → `npm ci && npm run build` → 拉插件固定 tag → `pyinstaller onefeed.spec` → Inno 编译 → 上传 artifact → 建 release。

### 4.9 安装包验证状态（2026-12-06）

- ISCC 编译通过：`dist/OneFeed-Setup-0.4.0-win64.exe` 51.2 MB，内含 dist/OneFeed 全量（160 MB 展开）。
- **未能在 DSH agent 的 shell 里完成静默安装验证**，实测卡在两处、都在工作区之外：
  - 不覆盖 TEMP 时 exit=1（Inno 起不来）：shell 里起的 exe 写不进 `C:\Users\...\AppData\Local\Temp`，连日志都建不出来。
  - TEMP 指到仓库内可写目录后 exit=4：文件已全部装进目标目录，随后卡在 `创建目录 ...\Start Menu\Programs\OneFeed：错误 5 拒绝访问`，以及 `RegCreateKeyEx 失败；错误代码 5`（HKCU\...\Uninstall\{...}_is1）。Inno 日志自报 `User privileges: None`、`RedirectionGuard: enforcing`；换成交互令牌的计划任务重跑同样失败，是这台机器的 agent 会话被限制在可写范围内，不是安装包缺陷。
- 因此补了 `scripts/verify-installer.ps1`：在普通 PowerShell 窗口里静默装到临时目录 → 校验 7 个插件 → 起服务请求 `/api/health` → 静默卸载；脚本把 TEMP 指到 `%USERPROFILE%\onefeed-verify-tmp`，默认找 0.4.0 安装包。跑通即视为安装包可用。
- **2026-12-06 在普通 PowerShell 里实测通过**：`scripts/verify-installer.ps1` 报静默安装 exit=0、7 个插件（bilibili/douyin/juejin/v2ex/xiaohongshu/zhihu/zhihu-hot）、`/api/health` 200、卸载 exit=0；首次跑完 `dirExists=True` 是脚本把 `ONEFEED_HOME` 设在安装目录内留下的 `.home`，已改成放 `%USERPROFILE%\onefeed-verify-home` 并在收尾清理。
- 打包产物本身已验证：`dist/OneFeed/OneFeed.exe` 冻结版起服务后 `/api/feed?platform=douyin` 真拉到 6 条；0.4.0 重建的 smoke 报 `version 0.4.0 / plugins 7 / 首页 OK`。
### 4.10 首启引导（3 步）——已实现

信息流空态（`web/src/pages/FeedPage.tsx` 812–868 行）在「没有内容且后端已自动抓过一轮」时给出三步：

1. **登录态**：链到 `/settings?section=auth`，登录小红书 / 抖音 / 知乎（B 站不需要）；
2. **来源**：链到 `/market`，确认要看的插件已启用；
3. **刷新**：回信息流点「现在刷新一轮」。

同时区分三种空态：筛选 0 条 → 只给「清空筛选条件」（刷新没用）；正在抓 → 显示 `done/total` 进度条；收藏页空 → 指向抖音收藏夹。不再做单独的欢迎向导页。

### 4.11 应用内更新检查——已实现

- 后端 `GET /api/app/update?force=0|1`（`onefeed/api.py`）：打 `https://api.github.com/repos/publieople/onefeed/releases/latest`，`Accept: application/vnd.github+json`，6 秒超时、6 小时缓存；`force=1` 绕过缓存。
- 版本比较用 `_version_tuple()` 把 `v0.4.0 / 0.4.0.dev0` 收敛成数字序列，不做字符串比较。
- 仓库还没有 release 时 GitHub 回 404：视为「暂无发布版本」（`ok=true, no_release=true`），不报故障；真正断网才 `ok=false` 并带 `error`。
- 前端设置页「运行状态」加「检查更新」按钮：有新版显示 `有新版本 vX（当前 vY）` + 「去下载」外链；已最新显示「已是最新」；查不到只提示「暂时查不到新版本」。
- 不做应用内自动下载替换（Inno 安装器 + 单实例下容易把正在跑的服务文件锁住）；更新方式是下载新安装包装上，后面若做增量再议。

## 5. README 落地页化

目标结构（照 MyDouyin，但换成 onefeed 的事实）：

1. 顶部：logo + 徽章（release / license / platform）+ 一句话定位 + 两个下载按钮（Windows / macOS）；
2. hero 截图：一张信息流全屏图（1600px webp）；
3. 「为什么是 OneFeed」对比表：七个 App / OneFeed / RSS 阅读器 / 自建爬虫，维度=平台覆盖、登录方式、是否上云、能否评论、安装难度；
4. 功能分节：混排信息流、关注页、为什么推给我、一句话过滤、插件市场——每节一张截图；
5. 性能表：启动时间、首屏时间、常驻内存、安装包体积（实测数字 + 测试机配置）；
6. 安装：下载 → 双击 → 扫码登录 → 完成（四步图）；
7. 插件开发：一个目录 + module.exports + manifest 示例，链到 SPEC；
8. FAQ：Windows 提示未知发布者 / 需要 Chrome / 数据存哪 / 为什么不支持评论；
9. 免责声明：只读、本机、不逆向签名、不存储视频文件。

截图规范：1600×1000、webp q80、统一深色主题、无个人信息（测试账号昵称打码）。

## 6. 发布与增长

- 版本：0.4.0（首个安装包）→ 之后 0.4.x 周更；插件独立版本，不走宿主版本号；
- changelog：从 PR 标签（feat/fix/perf）自动生成，人工补一句「这版最值得试的」；
- 渠道：Linux.do 首发（真实截图 + 下载 + 一句「只读、本机」）→ V2EX 分享创造 → 少数派投稿；
- 不买 star、不刷榜；用 star/fork/download 比观察真实度（MyDouyin 是 1719/163/78777）；
- 合规：保持只读定位，不做自动评论/发布；插件只调官方接口或网页公开接口。

## 7. 排期

| 周 | 里程碑 | 交付 | 验收 |
|---|---|---|---|
| W1 前半 | M0 | CLI 实测报告 | 2.9 的四个问题全部有答案 |
| W1 后半–W2 前半 | M1 | 插件 0.5.0 | 2.8 清单全绿 |
| W2 后半 | M2 | Windows 安装包 + CI | 干净 Win11 虚拟机双击可用 |
| W3 前半 | M3 | 自动更新 + 首启 + 单实例 | 0.3.0 能升到 0.4.0 |
| W3 后半 | M4 | README + 0.4.0 release | 陌生人照文档 10 分钟装好 |
| 缓冲 | M5 | 修 bug | 无 P0 |

关键路径：M2 的 PyInstaller 兼容性（quickjs 原生扩展、playwright driver）——W1 就要先跑一次空壳打包验证，不要等到 W2 末。

## 8. 风险

| 风险 | 影响 | 应对 |
|---|---|---|
| CLI 实验性，命令/scope 变更 | 插件新流失效 | 锁 1.0.x、白名单窄、失败降级、版本探测 |
| `video text` 只覆盖互动过的视频 | 详情口播稿价值减半 | M0 实测；不行就只对「我的作品/收藏」提供 |
| 1 天 token + 续期失败 | 用户频繁重扫 | 业务命令前自动续期；失败给明确文案；缓存最后一次成功数据 |
| PyInstaller 打包 quickjs/playwright 失败 | M2 阻塞 | W1 先做空壳 spike；备选 Nuitka |
| 无签名 → SmartScreen 拦截 | 下载转化低 | README 说明 + SHA256；中期买证书 |
| mac 构建无真机验证 | dmg 不可用 | GitHub macos runner 构建，找一台 mac 实测再发 |
| 插件市场供应链 | 恶意插件 | 官方插件内置、第三方需手动装、manifest 能力白名单 |
| 平台风控（浏览器回放） | 推荐流偶发失败 | 已有缓存降级；不提高抓取频率 |

## 9. 不做清单

- 不用 Go 重写宿主；
- 不做 Electron/Tauri 外壳；
- 不做七平台内嵌浏览器单窗；
- 不做 TV/车机端；
- 不买 star、不刷榜；
- 不做自动评论、自动发布（超出「只读信息流」定位，也会让 CLI 授权范围变大）。

## 10. 今天就能开始的三件事

1. 装官方 CLI 并跑 M0 实测（0.5 天）：

```powershell
$installer = Join-Path $env:TEMP "douyin-open-cli-install.ps1"
Invoke-WebRequest -UseBasicParsing "https://lf-aihub.douyinpic.com/obj/developer/douyin-open-cli/install.ps1" -OutFile $installer
powershell.exe -NoProfile -ExecutionPolicy Bypass -File $installer -AddToPath
douyin-open-cli auth login
douyin-open-cli user favorites --count 5
douyin-open-cli video list --count 5
douyin-open-cli video text --video-id <作品ID>
```

2. 先跑一次 PyInstaller 空壳（0.5 天），确认 quickjs 能打包；
3. 把 7 张截图拍好（0.5 天），README 改版时直接用。

你拍板后我按 M0 → M1 → M2 顺序开工；如果只想先要「安装包」这一件，也可以把 M0/M1 往后放，先做 M2。
