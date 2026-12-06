# OneFeed 0.4.0

首个带 Windows 安装包的版本。核心变化是「别人能装上了」，外加抖音插件的可用性修复与一条新的收藏通道。

## 下载

- `OneFeed-Setup-0.4.0-win64.exe`：per-user 安装，装到 `%LOCALAPPDATA%\Programs\OneFeed`，不需要管理员；
- `OneFeed-0.4.0-win64.zip`：解压即用的目录版。

系统要求：Windows 10 / 11 x64，本机有 Chrome 或 Edge。

## 新增

**Windows 安装包与 CI 构建**

- PyInstaller onedir（160 MB 展开：Playwright 109 MB、插件、前端 dist）打包成 51.2 MB 的 Inno Setup 安装器；
- 安装器自带 7 个官方插件，装完即用，不需要 Python / Node / uv；
- GitHub Actions 在打 `v*` tag 时自动构建并挂到 release；
- `scripts/verify-installer.ps1`：静默安装 → 校验插件 → 起服务访问 `/api/health` → 静默卸载。

**抖音收藏通道**

- 顶栏新增「收藏」页，走抖音收藏夹（`/aweme/v1/web/aweme/listcollection/`），与信息流、关注流互不干扰；
- 支持列表 / 时间线 / 紧凑三种布局与平台筛选；空收藏时说明是「收藏夹空」还是「没打开成功」。

**应用内检查更新**

- 设置页「运行状态 → 检查更新」拉 GitHub Releases，6 小时缓存；
- 仓库还没有 release 时显示「暂无发布版本」，断网只显示「暂时查不到」，不误报故障。

## 修复（抖音插件 0.5.0）

- **未登录不再混推荐**：抓取前先判活，未登录直接提示去设置页扫码，而不是把 `/follow` 的游客推荐当成关注流；
- **登录态四态**：有效 / 失效 / 需人机验证 / 探测失败（放行），失效时给出可执行的下一步；
- **翻页去重**：宿主本地分页，连续 pull 不重复（实测推荐流 3×12 条无重复）；
- **浏览器档案独占**：lockfile + cookie 快照，避免两个 OneFeed 同时开同一个档案把登录态弄坏；
- **作者主页作品**：抖音作者页能补历史作品（3 个账号实测各 3 条）。

## 已知限制

- 安装包未做代码签名，首次运行 SmartScreen 会提示「未知发布者」；
- 抖音收藏依赖登录态；cookie 过期后需要重新扫码；
- 抖音的「口播稿 / 文本查询」只能查自己发布的作品（官方接口限制），所以没做全站视频转文字；
- macOS 包尚未提供。

## 验收

- `uv run python tests/run_all.py --offline` 全过；
- 冻结版 `dist/OneFeed/OneFeed.exe` 起服务后 `/api/feed?platform=douyin` 返回 6 条真实数据；
- 安装包在普通 PowerShell 里跑 `scripts/verify-installer.ps1` 通过：静默安装 exit=0、7 个插件齐全、`/api/health` 200、静默卸载 exit=0（沙箱 shell 里写开始菜单与卸载键会被拒，原因见 `docs/plan-2026-12-05-distribution-and-douyin-cli.md` §4.9）。
