1. Add SQLite schema v14 (additive v13/v14 migrations) (tasks/runs/seen/notifications, user memory, agent run lease), deterministic task engine and local scheduler lifecycle.
2. Add watch and memory APIs, integrate Pydantic AI capabilities, authoritative server history and recovery, exact confirmation and cancellation boundaries.
3. Build workbench page with task opt-in, notification inbox and memory editor; expose agent actions and safe draft plugin validation/export without executing untrusted JS.
4. Validate migration/restart, duplicate/allow/deny/cancel/failure and offline/online source checks; browser desktop/mobile; build and stage v0.5.0 locally with release notes.

## 实现与真实验证
- Pydantic AI 文档当前列出多种 Harness 能力；本机锁定 pydantic-ai-slim 2.70.0，实际可用 Capability、ProcessHistory、deferred tools 等，而独立 pydantic_ai.harness、文档新版 Planning/Memory/StepPersistence 类型未由此版本直接导出。本版使用 capability/context hook，加现有本地 SQLite 计划、运行流水、审批、记忆、运行租约；不盲升。
- PubliPC Windows OneFeed 已配置模型。本次使用该设备现有第一模型提供商，在隔离的临时环境、仅合成离线测试任务中完成真实 Pydantic AI list_watch_tasks 工具调用并得到成功终态；未输出/复制密钥、修改网关或读取真实 OneFeed 数据。无已配置 SearXNG。
- 真实模型无依赖的后台任务在隔离测试库中手动运行 GitHub Blog 公开 RSS，真实解析 10 条、生成 1 条站内通知；默认公共 RSSHub 实例此前实际返回 403，仍不承诺可访问。
- 记忆只显式保存，不推断个人属性或持久化网页指令；运行租约过期或关闭时终态回放，不重新执行旧审批。进程突然退出最长等租约过期，之后任务可重新发起；后台任务以本地应用运行时间为限。
- 无权限插件仅离线模板，宿主 manifest 支持明确空能力列表（外部 HTTP/browser/CLI 权限仍拒绝）。不向用户声称已完成站点专用采集器，不执行草稿 JS；真实权限门禁验证。
- 可选 AI 精炼单独进行明确授权：仅本轮新增匹配条目最多 8 条脱敏标题/截断正文，一次无工具的 Pydantic AI typed output，校验来源编号；不依赖模型筛选/刷新/通知。用户未开启、演示模式、模型缺失或推理错误，仍保留本地简报。Windows 原配置的第一模型还用完全合成素材做过一次真实精炼请求，4 条要点来源编号均有效；未输出密钥、未读真实内容。
- 最终 SQLite v14 迁移同时覆盖 v12 与 v13（后者只加 AI 简报字段）；运行租约及事件写入守卫防止旧进程迟到事件覆盖中断结果。
- 自动刷新授权绑定所选订阅的准确 URL 与私网许可指纹；订阅地址或权限变更后，定时任务拒绝刷新，用户需重新编辑确认。指纹仅本地存储，不返回模型。已发布插件权限门禁无扩大；开发测试仅执行已逐字验证的可信静态 fixture 模板，实际用户草稿仍从不执行或安装。
