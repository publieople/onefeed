# 全路由及交互复查（2026-12-29）

受用户反馈驱动，此处不只检查当前截图。浏览器逐项覆盖：
- 信息流 / RSS；
- 关注：动态、关注的人、主题关注、简报；
- 收藏：收藏夹、稍后再看、平台收藏、AI 摘要；
- Agent：对话、发现来源、记忆、插件草稿；
- 设置：订阅、连接、插件、市场、模型与 Agent、外观与偏好、高级与数据；
- 11 个旧链接（sources、market、workbench及其 inbox/memory/drafts、settings auth/plugins/agent/status/collect），以及实际详情宽屏右栏与移动抽屉。
- 顶栏导航和二级状态、全局侧栏设置入口及搜索、搜索草稿、浏览器前进/后退、直接载入、展开/关闭、输入交互命中、脏表单保存/放弃与 composer 不相交。

1440 普通、390 普通、390 减动态及最终构建1440减动态每组62项，计248项全部通过（原始测试脏表单 locator 不识别原生 select 标签，单项修正定位后全部通过）。没有浏览器 JS 错误、非 GET API 写入或横向溢出。测试脚本已纳入仓库 `probes/check_composer_routes.py`；可以对本地隔离演示进行重新验证。

详情进一步检查发现宽屏 pinned 右栏受演示 banner 挤出20px；修正后1440×960 composer 输入底946.26，1920×1080底1066.25，390×844 sheet底826.28，三组全部在视口内、可点击、同一物理节点。与全路由矩阵合计251项通过。

Agent 二级标签真实逐帧：
| 模式 | 对话→发现 | 记忆/草稿浮动→浮动 | 草稿→对话 |
|---|---:|---:|---:|
| 1440普通 | 21帧 | 同位置1帧 | 21帧 |
| 390普通 | 21帧 | 同位置1帧 | 20帧 |
| 390减动态 | 1端点 | 1端点 | 1端点 |

每帧验证原 DOM、可见性与草稿，快速连续点击、历史、Esc收起、发现「交给 Agent」预填与焦点通过，无额外 POST。仅在独立临时 demo 中实际发送一条合成问题，记录单次 /api/agent/runs POST；因 demo 无模型配置而正常使用既有离线 fallback，**不声称完成真实联网模型推理**。使用独立临时 Store 的合成会话记录，通过直接线程链接到记忆→对话，以及从设置重载→对话，历史消息实际恢复。记忆真实新增/编辑/取消删除/确认删除，草稿真实交给 Agent/生成本地离线草稿/静态验证/删除均通过；不使用用户真实数据、不执行草稿JS。

最终 RSS 1440/1024/390 每一帧摘要/筛选/滚动偏差0px，空/已有来源 fixture通过。34套离线回归全通过，另47个 pytest 风格无参数用例手动执行全部通过，TypeScript/Vite成功。1440/390 实际明暗主题的设置/顶栏双向同步及重载持久化、共享侧栏与输入节点均通过。
- [1440/discover](../../docs/images/2026-12-29-composer-1440-discover.webp)
- [1440/memory](../../docs/images/2026-12-29-composer-1440-memory.webp)
- [1440/drafts](../../docs/images/2026-12-29-composer-1440-drafts.webp)
- [1440/settings](../../docs/images/2026-12-29-composer-1440-settings.webp)
- [390/discover](../../docs/images/2026-12-29-composer-390-discover.webp)
- [390/memory](../../docs/images/2026-12-29-composer-390-memory.webp)
- [390/drafts](../../docs/images/2026-12-29-composer-390-drafts.webp)
- [390/settings](../../docs/images/2026-12-29-composer-390-settings.webp)
