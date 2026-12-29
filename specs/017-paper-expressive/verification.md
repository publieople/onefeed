# 验收记录（2026-12-29 17:05 CST）

- 对照 origin/main 2248686 的实际预构建资产和隔离 demo API（不修改主分支、不访问生产账号）；检查历史 T1 主题文档、原主导航、Feed 选择组和官方 M3 Expressive 规范。前后证据存放在 docs/design-system.md 的真实浏览器截图。
- Web TypeScript / Vite build 成功；ONEFEED_HOME 临时目录执行 `uv run --locked python tests/run_all.py --offline`，34/34，两个原有联网用例依规则跳过。
- Chrome 1440×960 和 390×844，明亮/深色各验证信息流、关注列表、任务、Agent、收藏、设置、外观、模型共 32 张实际截图。四入口在视口内，全部无横向溢出、无页面 JS 错误。两尺寸两主题 Agent 输入框均在首屏。实测 reduced-motion、键盘焦点和 Enter 路由、发现 → Agent 对话预填、设置明暗切换。
- 本轮前一版验收脚本复跑：设置分类切换与放弃恢复、RSS虚构记录的新增/删除、旧路由和手机子页等实测通过；没有真实账号或模型调用。
- 预览服务与 Windows localhost 隧道重启、有效期延长约两小时；实际 Windows curl /api/health 验证 0.5.0/demo/ok。正式 Windows 候选包仍需基于新提交重新打包与验证，不推送发布。
