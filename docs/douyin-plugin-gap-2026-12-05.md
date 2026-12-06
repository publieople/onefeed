# 抖音插件：登录态借鉴 MyDouyin 与功能缺口清单

> 日期 2026-12-05 · 基线 onefeed 0.3.0.dev0 / 插件 douyin 0.4.1 / MyDouyin HEAD 030225b（0.2.84）
> 起因：官方 CLI 实测只覆盖收藏与自家作品，用户决定弃用 CLI、回到浏览器插件，并要求「参考 MyDouyin 的登录态管理，列出我们缺什么」。

## 0. 三句结论

1. MyDouyin 的登录态是「WebView 管登录、cookie 落盘、原生签名请求」三层，浏览器只用来过一次登录和刷一次 cookie；我们能抄的是它的**存活探测与失效分级**，抄不了也不需要抄它的 a_bogus 签名。
2. onefeed 现在的登录态是「专用 Chrome 档案常驻 + 按 cookie 名判活」，登录本身没问题，问题在**判活太浅**（cookie 在 ≠ 登录有效）和**失效后报错不可读**（统一说「没抓到推荐流」）。
3. 功能缺口按优先级分三档：P0 是「翻页、判活、错误分级、单实例」四项可用性修复（约 1.5 人日）；P1 是收藏、作者主页、搜索三条新流（各 0.5 人日）；P2 是直播、弹幕、私信、写操作，明确不做。

## 1. MyDouyin 的登录态是怎么实现的

### 1.1 四层结构

| 层 | 做什么 | 代码位置 |
|---|---|---|
| L1 登录容器 | 原生 WebView（mygo 框架）里的一个 **Session**，cookie 存在 WebView 自己的数据目录 | `internal/app/dy_accounts.go:18` `douyinSession()`；默认 session 用 `mygo.DefaultSession()`，指定 session 走 `mygo.NewSession(session)` |
| L2 抽 cookie | 登录成功后把 WebView 的 cookie 拼成 cookie 头，连同 msToken 写进 `cookies.json`（每个账号一个目录） | `internal/dy/client.go:685` `cookieFile()` = `<configDir>/cookies.json`；`SaveCookies` / `ReloadCookies`；内存里一份 `login atomic.Pointer[login]` |
| L3 用 cookie | 不再开浏览器，直接对 `www.douyin.com` 发 HTTP，请求带 `a_bogus` 签名（`internal/sign`）与固定 UA/query | `internal/dy/client.go:1-2` 包注释；`client.go:816` `q += "&a_bogus=" + ...`；UA 是 Chrome 130，query 里 `version_code=190500`、`browser_version=130.0.0.0` 与 UA 对齐 |
| L4 判活与风控 | 在 WebView 里 fetch `/aweme/v1/web/user/profile/self/`，按 status_code 判 valid/invalid；DOM 层同时识别二维码、验证码、二次验证 | `internal/dy/web_login.go:71` `if (r.status_code === 8 ...) return "invalid"`；`web_login.go:6-7` captcha 选择器 |

### 1.2 判活的具体判据

`LoginCheckJS`（`internal/dy/web_login.go`）在页面里发一次请求：

- `status_code === 0 && user.sec_uid` → `valid`
- `status_code === 8`，或 `status_code === 0` 但没有 `sec_uid` → `invalid`
- 其他（网络错、风控拦截页）→ `unknown`

这个判据比「cookie 里有没有 sessionid」强一档：cookie 过期、被风控踢下线、账号被限制，都能落到 `invalid`，而不是误报已登录。

### 1.3 登录过程中的风控处理

- 二维码图：读页面里的 `img[src^="data:image/"]`；扫码头像出现即视为已扫。
- 二维码失效：自动点页面上的「刷新」按钮重新出码，不等用户自己发现。
- 滑块/验证码：检测 `iframe[src*='/verifycenter/captcha/']`、`#vc_captcha_wrapper`、`.captcha_verify_container` 等，命中就停下来提示用户手动过验证，不硬刷。
- 二次验证：`#uc-second-verify` 一类容器出现即判 `verify`，暂停自动化。
- 明确注释「不 patch fetch/XHR」，避免被 `uc-secure-tool-detect` 标记为自动化浏览器——这条对我们同样成立：**不要在抖音页面里注入脚本改 fetch/XHR**。

### 1.4 多账号

`dy_accounts.go` 里每个账号一个 session 标识；切号先 `clearDouyinSession()`（非默认 session 用 `ClearData(mygo.SiteDataAll)`，默认 session 只删 douyin.com 的 cookie），再 `resetAccount()` 清空内存列表。cookie 文件按账号目录分开，切换时 `UseLogin(cs)` 换掉内存里的 cookie 头。

## 2. onefeed 现在的登录态

| 层 | 现状 | 代码位置 |
|---|---|---|
| 登录容器 | 专用 Chrome sidecar，`user-data-dir` = `<状态目录>/chrome-profile`；用户在里面登录一次，登录态留在该档案 | `plugin_runtime/browser_cdp.py:40` `profile_dir()`；`browser_cdp.py:91` `_launch()` 带 `--user-data-dir` |
| 登录窗口 | CDP 模式下就是 sidecar 里的一个新标签页（`_run_cdp`）；不开 CDP 时按插件各自的 persistent context 起窗口 | `onefeed/auth.py:280` `_run_cdp()`；`onefeed/auth.py:243` `launch_persistent_context` |
| 判活 | **只看 cookie 名**：抖音认 `sessionid` / `sessionid_ss` | `onefeed/auth.py:37-44` SPECS["douyin"] |
| 落盘 | 抓到目标 cookie 后写 `<状态目录>/cookies/douyin.json`，设置页据此显示状态 | `onefeed/auth.py:88` `_cookie_path()` |
| 失败提示 | 采集失败统一抛「没抓到抖音推荐流：确认本机浏览器档案已登录抖音…或网页结构变了」 | `onefeed-plugins/plugins/douyin/index.js:188-190` |

结论：**登录能力本身够用**（用户登录一次就能长期用），缺的是「登录是否真的有效」和「失效了怎么告诉用户」。

## 3. 能抄什么、不能抄什么

### 3.1 值得抄（4 项，都是低成本高收益）

1. **服务端判活**：用 `/aweme/v1/web/user/profile/self/` 替代 cookie 名判据，输出 `valid / invalid / captcha / unknown` 四态。
2. **失效分级文案**：`invalid` → 「登录已失效，点这里重新登录」；`captcha` → 「抖音要求人机验证，请在窗口里手动完成」；`unknown` → 「网络或风控异常，稍后重试」。
3. **cookie 快照**：登录成功后把 cookie 另存一份带时间戳的快照（`cookies/douyin.<ts>.json`），档案损坏时能回滚；也方便换机迁移。
4. **档案独占**：sidecar 启动前检查 9223 端口与 lockfile，避免两个 onefeed 进程共用一个 user-data-dir 把档案写坏。

### 3.2 不抄（3 项，理由明确）

1. **a_bogus 签名**：要逆向抖音前端签名器并跟着版本维护；插件沙箱里虽然有 QuickJS，但这是持续对抗成本，不是一次性工程。onefeed 的定位是阅读器，不是抖音客户端。
2. **写操作全家桶**：点赞、收藏、关注、评论、发弹幕、私信、发布作品——MyDouyin 有，我们只读，不做。
3. **直播/短剧/IM 的房间态**：需要长连接与礼物、抽奖状态机，与「订阅源聚合」无关。

## 4. 功能缺口总表

### P0 可用性（不做这些，新流加得再多也不稳）

| 编号 | 缺口 | 现状证据 | 方案 | 预估 |
|---|---|---|---|---|
| P0-1 | 不翻页 | `index.js:170` `next: null`、`index.js:196` `next: null`；只滚 3 次（`index.js:151`、`184`），宿主 `scroll.times` 上限 10（`plugin_runtime/capabilities.py:531`） | 滚满 10 次 + 按 `aweme_id` 去重 + 读响应里的 `has_more` / `max_cursor` 存成 `next`；本次拿不满就明确返回 `next` 让前端「继续加载」 | 0.5 人日 |
| P0-2 | 判活太浅 | `auth.py:37-44` 只看 cookie 名；cookie 过期仍显示已登录 | `auth.check("douyin")` 里用 Playwright 打开一次 `douyin.com` 并 `page.evaluate` 调 `profile/self`（宿主内部执行，不进插件沙箱），按 status_code 出四态 | 0.5 人日 |
| P0-3 | 报错不可读 | `index.js:188-190` 三种失败共用一句话 | 采集失败时读页面 URL/标题/是否存在二维码或验证码容器，分「未登录 / 登录失效 / 需要验证 / 页面结构变了」四类抛错 | 0.3 人日 |
| P0-4 | 档案无独占 | `browser_cdp.py:128` `ensure()` 只探端口存活 | 启动前写 lockfile（含 pid + 启动时间），检测到别的进程占用就提示「已有 OneFeed 在跑」；异常退出时按 pid 校验后清理 | 0.3 人日 |

### P1 内容面（按 MyDouyin 的接口清单挑与「阅读」相关的）

| 编号 | 能力 | 对应接口 | 落地方式 | 预估 |
|---|---|---|---|---|
| P1-1 | 收藏 feed | `/aweme/v1/web/aweme/collect/`、`/aweme/v1/web/collects/list/` | capture 打开 `douyin.com/user/self?showTab=collect`，抓收藏列表响应；我的作品同页 `showTab=post`（`/aweme/v1/web/aweme/post/`） | 0.5 人日 |
| P1-2 | 作者主页作品 | `/aweme/v1/web/aweme/post/` | 打开 `douyin.com/user/<sec_uid>`，抓首屏作品；给 `author_posts` feature | 0.5 人日 |
| P1-3 | 搜索 feed | `/aweme/v1/web/search/item/`、`/aweme/v1/web/discover/search/` | 打开 `douyin.com/search/<q>?type=video` 抓结果页；搜索词进 feed 参数 | 0.5 人日 |
| P1-4 | 朋友/合集 | `/aweme/v1/web/familiar/feed/`、`/aweme/v1/web/mix/aweme/` | 朋友流同关注流；合集当「系列」条目 | 0.5 人日 |
| P1-5 | 弹幕 | `/aweme/v1/web/danmaku/get_v2/` | 详情页追加弹幕列表（只读） | 0.5 人日 |

### P2 明确不做

直播（`live/*`）、私信（`im/*`）、通知（`notice/*`）、点赞/收藏/关注/评论/发布/追剧（`commit/*`、`comment/publish`、`history/*`）。理由：写操作要处理风控与账号安全，且与阅读器定位不符。

## 5. 0.5.0 范围建议（替换原双引擎方案）

原 M1 是「浏览器 + CLI 双引擎」，CLI 作废后重排为：

1. **P0 四项全做**：翻页、判活、错误分级、单实例锁。（1.6 人日）
2. **P1-1 收藏 feed**：这是用户「自己的内容」入口，比搜索更常用。（0.5 人日）
3. **P1-2 作者主页作品**：顺手把 `author_posts` feature 补上。（0.5 人日）
4. 搜索（P1-3）放 0.5.1，看 0.5.0 的采集稳定性再决定。

版本号：0.5.0（feeds 从 2 条变 3 条，`features` 加 `author_posts`，属于 minor）。

## 6. 验收清单

1. 未登录状态打开抖音流：提示「未登录，点这里登录」，不抛技术错误。
2. 连续 pull 推荐流 3 次：每次条数不超过 limit，条目 id 无重复。（宿主按本地库分页，插件不返回 next；2026-12-06 实测确认这一点，原「next 非空」的判据作废。）
3. 登录态失效后 pull 前能报「登录已失效」，而不是「没抓到推荐流」。2026-12-06 实测：注销清态后 `login_gate` 0.0s 返回人话、不开浏览器，符合预期；但「手动把档案里的 `sessionid` 改坏」这条路**测不出来**——改坏 cookie 文件、甚至清掉插件 profile 的 25 个 cookie 后，探测仍返回有效（会话从 profile 的 localStorage/IndexedDB 恢复）。已知限制：probe 对「文件被改坏」不敏感，只对真实服务端失效（status_code=8 / captcha）敏感。
4. 同时在两个终端起 onefeed：第二个实例提示已有实例在跑，不写坏档案。
5. 收藏 feed 能拉到用户真实收藏，条数与网页收藏页一致（抖音自身会过滤不可见项）。2026-12-06 实测：18.1s 拉到 3 条（毕导 1、漫士沉思录 2），与网页收藏页一致；该账号收藏本来只有 3 条，所以原写「前 20 条」不成立，按实际收藏数验收。页面从顶栏「收藏」进，未登录时只报一句人话、不抛技术错误（已验）。修复记录：收藏标签是 `showTab=favorite_collection`，列表接口是 `/aweme/v1/web/aweme/listcollection/`；原来写成 `showTab=collect` + `aweme/collect`（写接口），所以一条都抓不到。
6. 作者主页 feed 对 3 个不同账号能拉到首屏作品。

## 7. 风险与待定

- **收藏页可能需要登录且分页由前端 XHR 触发**：先用 capture 试 `showTab=collect`；若首屏不触发请求，退化方案是滚屏触发。
- **探测会被 profile 里的旧会话兜底**：cookie 文件被改坏时 probe 仍可能报有效（localStorage 恢复），所以「文件损坏」不等于「登录失效」；产品上以服务端返回 status_code=8 / captcha 为准。
- **`profile/self` 探测可能被风控注意**：只在用户点「检查登录」或 pull 失败后探测，不每次启动都打。
- **cookie 快照含敏感凭据**：落盘目录权限保持仅当前用户可读；不写进日志。
- **待确认**：0.5.0 是否要同时把 `web/` 前端的「继续加载」按钮接上（需要前端配合，约 0.3 人日）。
