# 验收（2026-12-29）

隔离 demo 服务，实际 Chrome 下列 viewport 的固定筛选栏坐标。对“全部 → RSS → OneFeed 示例订阅 → 全部”测量；四条 RSS 变两条，URL source 参数正确写入并在切换清除。菜单打开也不改变任何坐标。

| viewport | 控制栏 Y | 来源行 Y/高度 | 摘要 Y/高度 | 首卡 Y | scrollY | 切换 ΔY |
|---|---:|---:|---:|---:|---:|---:|
|1440×960|89|161/36|213/20|253|0|0|
|1024×768|89|161/36|213/20|253|0|0|
|390×844|113|255/44|315/40|375|0|0|

普通平台 Bilibili → RSS → Bilibili：隔离库只有 RSS，因此通过浏览器测试路由模拟已安装 Bilibili 元数据，实际后端返回空 Bilibili 信息流；三种宽度的控制栏、来源行、摘要和 scrollY 前后全部一致。没有修改真实数据。

普通动效模式在每次切换的 550 ms 内逐 requestAnimationFrame 采样头部、筛选行、摘要和 scrollY，三种宽度每帧偏差均为 0。无横向页面溢出；原平台轨道继续内部横向滚动。

使用独立 `RssSourcePicker` 组件，不是原生 select。实际菜单层遵循 Paper/Expressive 色、边框、圆角及选中态。鼠标、方向键、Home/End、Enter、Escape、外部点击、焦点恢复，深色和 reduced-motion 均已测试；空列表与历史来源由浏览器响应 fixture 验证。

`npm run build` TS/Vite 通过，`uv run --locked python tests/run_all.py --offline` 34/34，包括新增的 RSS 布局/语义静态回归（原有两项联网用例按规则跳过）。本次不推送、发布或重打正式包。

最终构建实测 Tab 与 Shift+Tab 均关闭弹层；后者将焦点回到触发器。确认方向键 Home/End、Escape 焦点恢复与可见菜单。浏览器实拍：[桌面](../../docs/images/2026-12-29-rss-source-picker-desktop.webp)，[手机](../../docs/images/2026-12-29-rss-source-picker-mobile.webp)，[深色](../../docs/images/2026-12-29-rss-source-picker-dark.webp)。Windows localhost:18879 真实 curl 健康 API 0.5.0/demo/ok，预览服务刷新。
