# 实施
1. 以 PillRail 共享测量式选择指示器；ViewMotion 保持现有内容树的轻过渡。
2. AnimatedDisclosure、AnimatedDetails、AnimatePresence 和 FLIP 处理动态区域、列表、异步状态；已有卡片、路由、确认弹窗机制保留。
3. 自定义下拉菜单淡入淡出，退出时不可再触发，关闭后恢复焦点。流式 Agent 仅在接近底部时跟随滚动。
4. 按 [设计规范](../../docs/design-system.md) 统一 token、键盘、明暗主题、减动态。
5. 1440/390 实测动画帧、筛选几何不变、表单和确认业务、主题双向同步以及全套离线回归；用户预览和发布候选隔离。
