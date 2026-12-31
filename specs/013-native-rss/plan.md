1. SQLite v12 订阅表 + 统一 source 查询；实现解析、限额网络、刷新与 OPML。
2. 本地 API 与 Agent action 工具，复用 Item 阅读、摘要及记录系统。
3. 订阅页与筛选入口，使用现有 UI/Agent 交互。
4. Fixtures、离线验收、隔离 demo 预览。

## 当前实现与限制
- 新增 /sources 页面及 /api/rss/*，原数据源插件 API 兼容，不需要跨应用 Cookie。
- RSSHub 通过用户填写的实例 URL 和 rsshub:// route 接入；Folo 采用 OPML 本地迁移，不对接账号私有 API。
- 订阅页单源刷新；顶栏手动刷新加入 RSS（单轮最多 8 源，优先最久未尝试的源）。滚动自动检查和 Agent 自动抓取不接触 RSS；Agent 只刷新经用户逐目标批准的既有订阅。
- RSS URL 只存于本地数据库和显式导出的 OPML；Agent 只获取来源 id、名称、状态，不接触订阅 URL。用户可在订阅页勾选信任确切私网 URL，仍禁止 loopback、link-local、保留/组播地址、私网重定向。
- 历史条目按原项目保留周期清理，已收藏和稍后再看 RSS 条目豁免；手动删除订阅不立即删除历史内容。
- Agent 复用原摘要能力及用户模型配置；没有配置模型时不请求模型，不替换供应商。
- DEMO=1 订阅翻页和刷新使用本地 RSS fixture，不对外请求；部署与发布另行授权。
