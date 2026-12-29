# OneFeed 0.5.0 预发布说明

状态：独立开发分支，尚未推送、打 tag 或发布。预发布评审后再执行正式发布。

## 新功能

- 原生 RSS/Atom/JSON Feed、RSSHub、OPML（含 Folo 导入/导出），与已有插件共享信息流、检索、详情、收藏和摘要。
- Agent 原生联网发现：根据公开网页或用户配置的 SearXNG 搜索结果发现 RSS，查询 RSSHub 官方目录、自动匹配公开主页参数并验证。只允许用户确认已真实解析的候选；未知路由、错误响应不冒称可订阅。
- 四入口导航（信息流、关注列表、Agent、收藏）和分类设置，旧订阅/工作台/市场 URL 自动跳转；订阅和连接移动至设置，记忆和草稿移动至 Agent。
- 关注中心：创建/编辑/运行/暂停/取消/删除持续关注主题任务；默认本地缓存，明确选择的已有 RSS 可定时刷新。应用内收件箱展示带来源的新动态，持久去重、已读、检查记录与失败状态。可单独明确开启 AI 精炼，失败仍保留本地简报。
- 用户可管理明确保存的记忆，服务端会话历史与有界上下文；持久运行租约、确认只授权单次精确动作，中断不会重放未确认操作。
- 插件助手：生成离线无外部权限的 manifest/CommonJS/RawItem 样例草稿，校验与 ZIP 导出；不安装、不执行来自网页或模型的代码。

## 兼容与安全

- 已有 0.4 系列插件、配置、账号和收藏保持兼容，SQLite schema v14 加法迁移。正式 v0.4.0 为 v11；v11/12/13→14 的 DDL 与版本戳在单事务内写入，错误自动回滚此次新增迁移并释放数据库句柄。升级前仍建议对本地数据库和配置进行离线备份。
- 保持 Pydantic AI 2.70.0 锁定版本，实际使用 Capability 和 ProcessHistory；不存在于该版本的独立 Harness / Planning / Memory / StepPersistence 模块不盲升，继续使用应用自身 SQLite 规划、持久化、确认及调度。
- 原有 OpenAI-compatible 模型网关配置不变；联网搜索需配置 SearXNG JSON 接口，RSSHub 支持私有实例明确授权。自动检索不会发出用户的凭据或私网地址。
- 主动任务仅本地站内通知。用户可选择仅缓存或定时刷新已有明确授权 RSS；更改源地址/私网权限后需重新确认任务。插件定时任务目前仅在缓存中匹配，平台采集仍使用既有手动/Agent 采集机制；无任意插件执行。
- AI 精炼默认关闭，启用后只向已有配置的模型发送新匹配条目的脱敏标题与短摘要，每轮最多一次无工具推理。没有配置、离线、推理失败均降级为本地简报。
- OneFeed 停止时任务不继续运行；再次启动仅补一次到期检查。异常退出时运行租约到期后安全收尾；不能恢复过期确认或自动重放旧写操作。

## 验证结果

- uv lock --check --offline 成功，依赖版本未变；TypeScript/Vite 构建成功。
- uv run --locked python tests/run_all.py --offline：34/34 验收通过。包括 v11/v12/v13→v14 迁移、故障注入后 schema/旧数据/设置逐项保持、解除故障后重试及重复启动幂等、任务去重/取消/授权变化、运行租约、重启恢复、记忆和会话压缩、实际 Agent 确认拒绝/允许、离线 AI 精炼降级、真实宿主清单及 RawItem 验证。可信的固定 fixture 模板经实际 QuickJS worker 验证；HTTP/CLI/browser 权限门禁均拒绝。
- 桌面及 390px 手机视口浏览器端到端：原生 RSS 发现和官方路由、关注任务创建/即时检查/暂停、通知与已读、记忆、草稿及静态验证、重启持久、可选 AI 精炼开关及离线降级；无浏览器错误及页面水平溢出。
- 在 Windows 已有 OneFeed 模型设置所配置的第一 OpenAI-compatible provider 上，使用完全合成内容通过真实 Pydantic AI 工具调用和一次无工具结构化简报；未复制/输出任何密钥，未使用实际用户条目或修改网关。没有已配置的 SearXNG，搜索使用 mock/离线演示验证。
- 实际公共 GitHub Blog RSS：定时任务刷新解析 10 条、产生一条站内通知；RSSHub 官方目录成功获取并匹配路由。通过同日官方目录缓存准确从公开 GitHub Issues 页匹配 `/github/issue/DIYgod/RSSHub`（本次目录实时读取未成功）；默认公开 RSSHub 实际验证返回 HTTP 403，未生成有效 Feed 候选。配置可访问实例后重试。
- **上一次已验收的原生 Windows x64 候选包**：应用源码提交 `1ef5fca`，含 Paper/Expressive 设计、RSS 固定胶囊筛选及原子迁移修复；Python 3.12.12 PyInstaller 生成 68.2 MiB 免安装 ZIP，内置 7 个平台插件（插件快照 bc13b28）。真实 OneFeed.exe 隔离启动、健康和工作台 API/路由冒烟通过，ZIP CRC 检查并解压通过。SHA256: `028a4fc1b5ae817096184783bbef57d410c193393c60013b879301427ac5169e`。
- **实际便携跨版本验收（两次成功）**：从正式 v0.4.0 release 下载 ZIP 并核对官方 SHA256，分别解压旧版和新候选包，在全新临时 Windows 状态目录使用旧 EXE 建 v11；三个虚构条目、收藏备注、稍后再看/已读、四项非默认设置和七个插件版本/启用状态在新 EXE v14 逐项保持，通过真实 Windows Chrome 界面及新 API 冒烟。重复启动数据一致；在独立副本故意制造迁移错误，实际新 EXE 明确报告已回滚，schema、旧行及设置保持，原始 v11 备份 SHA256 不变，恢复备份后正式旧 EXE 能正常打开。详见 [升级验收](../specs/019-atomic-native-upgrade/verification.md) 与 `scripts/verify_upgrade_portable.py`。这不是 Inno 原位安装升级。
- Inno Setup 编译安装器成功（51.3 MiB），SHA256: `7fcee38e075138609ac44d04d11867915eb5c4e83f70dcdef1f511eeaa583ad9`。仅编译安装器；未在用户系统实际安装、升级或卸载。
- 正式 release、tag、远程推送及 CI 发布尚未执行。
- 全局主题切换恢复及全站交互连续性改动已在后续开发树完成，旧候选包不包含这些最新改动；正式发布前必须按最新源码重打并验证 Windows 安装器与便携包。详见 [交互验收](../specs/021-interaction-motion/verification.md)。
- 后续切页横向视差、跨页真实共享 Agent 输入条及页面滚动恢复亦已完成；以最新开发提交为发布候选源码。[浏览器验收](../specs/022-parallax-shared-composer/verification.md) 包含帧级实测与实际录屏。
- 全局工作台在五个主页面常驻，窄屏用统一入口唤出同一个节点，Agent页消除重复历史栏；详见 [验收](../specs/023-global-workbench/verification.md)。Windows 上一候选包仍不包含这些界面改动，需要正式发布批准后按最新源码重新打包。
- 全站 Agent composer 可达性复查，包括 Agent 所有二级标签、设置、各直接链接、历史线程恢复、状态条不遮挡与详情抽屉；详见 [全路由验收](../specs/024-composer-availability/verification.md)，新增可重复只读浏览器探针。正式 Windows 候选需按最新源码重新打包。
