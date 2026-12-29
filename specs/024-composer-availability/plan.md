# 实施
1. agentView.ts 单一判断 chat 与其他视图。Provider 的 modal scope、会话动作、Surface 的 slot 选择共同使用。
2. 保留唯一真实输入 DOM；非内嵌视图常驻浮动（信息流/详情原本滚动显隐仍保留）；Agent 非对话和设置预留底部操作空间，设置状态条避开 composer。
3. 恢复持久线程时区分未水合空会话、已缓存/正在流式会话，合并同线程读取，过期恢复不覆盖新操作，发送落库标识及客户端启动门禁；明确离线演示不代表真实模型已验证。
4. 检查真实详情入口与插槽，修复演示 banner 下右栏底部超出视口。
5. 在 `probes/check_composer_routes.py` 固定可重复的只读回归：仅本地 demo backend，截获并禁止所有非 GET API；独立临时 demo 数据完成有明确确认的合成记忆/草稿操作。
