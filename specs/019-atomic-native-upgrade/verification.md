# 0.4.0 → 0.5.0 预发布真实兼容验收（2026-12-29）

## 原子迁移修复

- 使用 v0.4.0 tag 的实际旧 Store 建 v11 数据库并创建合成条目/收藏；故意预置结构不完整的 watch_tasks 表，旧实现实际在后续索引 DDL 报错后留下 rss_sources，而 user_version 仍为 11。修复提交 `1ef5fca`，将 v11/12/13→14 所有新增 schema DDL、字段、版本戳放入单事务，启动失败时回滚、关闭句柄，报明确提示。
- 离线回归覆盖 v11、v12、v13 的故障注入（v13 在第二个 ALTER 故意失败），schema、所有旧行的 SQLite dump 和 settings.json 字节逐项等于失败前。解除故障后同库重试、完整升级至 v14、integrity_check=ok、连续重启两次幂等。历史 v1–10 迁移仍通过原有回归。
- `uv lock --check --offline` 46 项，TypeScript/Vite 产物已通过，`uv run --locked python tests/run_all.py --offline` 34/34。

## 真实 Windows 便携包（两次独立运行通过）

1. 通过 GitHub 官方 [v0.4.0 release](https://github.com/publieople/onefeed/releases/tag/v0.4.0) 下载 `OneFeed-0.4.0-win64.zip` 71,251,933 B；官方 digest 为 `e1a0d256819012c8eae89081ae6f2629788829079a2fcea3f5c035e4437de70b`，下载后及传到 Windows 后 SHA256 两次相符，ZIP CRC 测试通过。
2. 旧正式 ZIP 和基于 `1ef5fca` 的新候选 ZIP 分别解压，调用实际原生 OneFeed.exe，各次使用新建的专用临时 ONEFEED_HOME、分配独立 localhost 端口、DEMO、测试本地 registry；不读用户原本的数据目录/账号、不联网抓取/调用模型。旧 EXE 建 v11。旧发行包内的演示条目已超过保留期，故在其新建数据库里插入 3 条当日时间戳的合成条目，再经旧 EXE 的真实收藏、稍后再看、已读、设置及插件 API 保存合成备注与非默认配置。无任何真实用户记录。
3. 关闭旧进程，SQLite backup API 生成独立 v11 数据库备份、复制 settings.json；启动新候选 EXE 指向同一曾被旧 EXE 使用的临时目录。新健康 API 版本 0.5.0，SQLite v14 和 integrity_check=ok；3 条旧 items、item_favorites、item_marks 的每行内容完全一致；settings.json 字节相同且 API 返回非默认配置（17条/轮、13条评论、按热度、关注紧凑双列）。
4. 7 个插件 ID、版本、enabled 全部一致：bilibili 0.6.1、douyin 0.5.0、juejin 0.2.0、v2ex 0.2.0、xiaohongshu 0.4.1、zhihu 0.2.1、zhihu-hot 0.2.0（刻意禁用，升级后仍禁用）。新 RSS/关注任务/记忆/插件草稿 API 正常；用独立无用户 profile 的 Windows Chrome 实际打开打包版，4 主导航、RSS 自绘下拉、收藏备注和非默认设置可见；非 localhost 浏览器请求全部拦截。见 [收藏实拍](../../docs/images/2026-12-29-upgrade-collection.webp) 与 [设置实拍](../../docs/images/2026-12-29-upgrade-settings.webp)。
5. 关闭、重启新 EXE，逐项保持；数据库 dump 完全相同。独立 v11 备份克隆预置不完整 watch_tasks，真实新 EXE 退出并准确报告“数据库 v11 → v14 升级失败，已撤销本次新增迁移；请保留数据库和备份，修复后重新启动。原因：no such column: enabled”。失败库 schema/数据/dump、设置逐项不变；原始备份 SHA256 相同；将备份复制到另一新目录后正式旧 EXE 能正常启动并读取相同收藏、插件和设置，数据库 dump 与原始旧版相同。
6. 第二次从零执行 `scripts/verify_upgrade_portable.py` 走完全套成功（非首次调试结果），所有 EXE 子进程退出。证据仅合成数据。

## 候选包与限制

当前候选应用源码 `1ef5fca`（后续仅验收脚本与说明），原生 Windows x64 CPython 3.12.12 / PyInstaller / Inno Setup 编译，7 个内置插件。
- `OneFeed-0.5.0-win64.zip` 68.2 MiB，SHA256 `028a4fc1b5ae817096184783bbef57d410c193393c60013b879301427ac5169e`。CRC 测试、独立实际解压/启动/升级/失败回滚已测。
- `OneFeed-Setup-0.5.0-win64.exe` 51.3 MiB，SHA256 `7fcee38e075138609ac44d04d11867915eb5c4e83f70dcdef1f511eeaa583ad9`。**仅编译成功，未运行安装程序或执行 Inno 原位安装升级**；未修改用户注册表、快捷方式、真实安装、卸载或默认应用。需要安装器回归时另用授权的独立 Windows Sandbox/VM。
- 实际公开 `https://github.com/DIYgod/RSSHub/issues` 原生 Feed 发现未找到网页声明。当前即时读取官方 RSSHub 目录失败，复用同日官方缓存（版本 b6dbde3107d49593，约116分钟）定位 `/github/issue/:user/:repo/:state?/:labels?`、自动参数 DIYgod/RSSHub，派生 `/github/issue/DIYgod/RSSHub`，实际 `rsshub.app` 返回 HTTP 403，未解析 Feed 或生成候选。SearXNG 预览未配置，未使用未授权实例或凭据；此前公开 GitHub Blog 原生 RSS 解析验证仍成立。
- 不推送、不打 tag、不发布，不升级真实用户应用；候选包仍待用户批准。
