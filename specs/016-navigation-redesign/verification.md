# 验收记录（2026-12-29）

- `npm run build`：TypeScript、Vite 均通过，已更新受版本控制的 Web dist。
- `ONEFEED_HOME=<临时目录> uv run --locked python tests/run_all.py --offline`：34/34，通过（联网 store/e2e 两项依原规则跳过）。
- 实际 Chrome 1440×960：四主入口、关注任务/简报、Agent 对话/发现/记忆/草稿、收藏/平台收藏/摘要、设置四分类及其子页均加载；旧 /sources、/market、/workbench?tab=memory、/workbench?tab=inbox 跳转正确。
- 浏览器实测设置表单更改排序，切换分类再返回保留更改，放弃恢复默认；明暗主题切换；RSS 新增及删除一条虚构验收记录；OPML 预览和取消；发现来源交给 Agent 后确实跳到对话并填充输入框，不自动发送。
- Chrome 390×844：关注、关注任务、收藏、Agent、发现来源、订阅、外观、AI、高级、连接全部无横向溢出；实际检查 RSS 来源列表布局，手机端按钮与来源名称分行；无 JS 页面异常。
- 隔离演示预览，保留用户现有演示记录，不连接真实账号，不发送外部查询。笔记本及 Windows localhost:18879 的 /api/health 返回 ok / 0.5.0 / demo。旧 Windows 候选安装包需重新打包才反映此次改动。
- 本次不重新做真实模型/搜索供应商的联网验证，也不发布或推送。
