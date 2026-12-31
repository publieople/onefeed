# OneFeed 设计规范 · Paper / Expressive

**定位**：用户每天打开的阅读器与信息 Agent，而非管理后台。延续已由用户选择的 T1「纸上」主题（[原主题记录](theme-t1-2026-11-21.md)）；用 Material 3 Expressive 的容器、形状和视觉分组原则完善交互，不采用 Android 默认品牌色，也不引入组件库或复制移动端系统界面。

## 依据
- 对照 `origin/main` `2248686` 的实际浏览器页面、原 `TopBar` 圆角选择组、`theme.css` 色板、Feed 筛选胶囊和详情排版。旧版内容卡 6px 是有意的纸质编辑排版；今后以 14px 温和圆角维持密度。
- [Material 3 Shape](https://m3.material.io/styles/shape/overview-principles)：让形状表达状态、重要性与层级，避免无意义地同时使用大量形状。
- [Material 3 Button groups](https://m3.material.io/components/button-groups/specs)、[Buttons](https://m3.material.io/components/buttons/overview/)：以圆润的按钮选择组表达互斥视图；分离主操作、次级操作和筛选。
- [Google Design: Expressive Design research](https://design.google/library/expressive-material-design-google-research)：以视觉包含和分组提升任务识别，不牺牲核心操作。

## Token
实现统一在 `web/src/theme.css` 与 `web/tailwind.config.js`。亮／暗主题使用同语义 token；不直接写十六进制颜色、不把平台品牌色用于主导航。

| 语义 | Light | Dark | 用法 |
|---|---|---|---|
| paper | #FDFBF7 | #14120F | 全局暖纸 |
| card | #FFFEFB | #1A1815 | 阅读/独立操作容器 |
| wash | #F4EFE4 | #1F1D19 | 分组底、弱按钮、轻层次 |
| ink | #1A1A1A | #ECE7DC | 正文 |
| muted | #57534B | #B3AB9D | 次级 |
| fade | #726B5E | #9D9588 | 日期、数值、说明，可读 |
| selection | #EEE2CD | #4A3521 | 选中胶囊 |
| selection-fg | #583314 | #FADCB4 | 选中标签 |
| accent | #B45309 | #E0A45C | 收藏、关注、焦点、状态 |
| solid / solid-fg | #1C1C1C / #FFFFFF | #ECE7DC / #14120F | 每个区域的核心 CTA |

纸面正文对比度约 16.84:1 / 15.16:1；次级时间颜色 5.10:1 / 6.31:1；选择态文字 8.64:1 / 8.76:1（WCAG 相对亮度计算）。避免用淡色承担关键文字。

## 形状、容器与控件
- **满圆角**：主导航、二级视图/排序/筛选选择组、独立命令按钮、状态标签、检索栏、单行输入和 Agent composer。用 `of-segmented` + `of-choice`，以色调和形状表示选中且提供 `aria-current`；主 CTA 用 `of-primary`，普通动作 `of-button`，单行输入 `of-field`。
- **14px 卡片**（`rounded-card`）：内容条目、弹出组件；媒体剪裁约 10px。内容密度比装饰重要。
- **20px 分组**（`rounded-group`、`of-group`）：列表行集合，细分隔线放在内部，不给每行独立描边；小型选项卡。
- **26px 面板**（`rounded-panel`、`of-panel`）：对话、独立设置组、表单/状态，不为每个段落套面板。可聚合、应聚合的设置用清晰的标题和分组列表。
- 外观侧栏 `of-setting-nav`：使用一致的选中胶囊与图标；移动端采用相同的两列分组而非隐藏。
- 控件之间 4–8px，内容内 12–20px，页面区块 20–28px；高度不一致的控件不要堆成复杂栅格。页面主标题 26–30px、区块标题 17–20px、常用标签/说明 12–14px、正文 14px 起。阅读文章的宋体标题与无衬线正文延续 T1。
- 色差/描边优先于投影，只在必须强调浮层时使用 `shadow-pop`。禁止重复的大边框、每组动作全部主色、无意义渐变、纯黑背景和任意硬编码圆角。
- 一屏的核心操作清晰可辨。其他操作使用低权重的胶囊/分组按钮；删除等从现有确认流程进入。选择状态需同时有可访问语义，不能只靠颜色。
- 桌面/390px 皆支持键盘焦点、触控（主控件至少 40–44px、已有紧凑工具图标 `hit-44`）、对比度、高 DPI 和 reduced-motion；动效只强化反馈，保持既有渐入/主题过渡，避免引起无必要回流。

## 页面规则
- 仍只有 4 个主入口；主导航四项共同胶囊，设置齿轮独立。二级视图不再画贯穿页面的厚边框，选中项以暖色胶囊显示。
- 信息流保留原信息密度、原始筛选组合及编辑式内容标题。
- 关注与收藏用相同视图选择组、列表与卡片；对话以 Agent 为中心，有快捷指令/历史，功能页不用重复浮动入口。
- 设置以四个分类归纳：订阅与来源、模型与 Agent、外观与偏好、高级与数据；分类和二级标签统一选中胶囊，订阅集中成分组列表，辅助动作色调一致。

## 实际浏览器设计证据

这些截屏取自隔离演示数据，而非设计稿或生产账号。

- [原版信息流与新版（真实 UI）](images/2026-12-29-feed-expressive-before-after.webp)
- [上一次设置重设计与本次视觉修正版](images/2026-12-29-settings-expressive-before-after.webp)
- [手机 Agent 和首屏输入条](images/2026-12-29-expressive-390-light-agent.webp)
- [手机深色设置](images/2026-12-29-expressive-390-dark-settings.webp)
- [桌面深色外观设置](images/2026-12-29-expressive-1440-dark-appearance.webp)

- 信息流来源筛选采用独立 `RssSourcePicker`：与平台轨道同一固定高度，右侧固定宽度胶囊；自绘 listbox 浮层复用主题而非原生 select。打开、关闭或平台切换不应改变下方内容的布局位置。长名称在触发器截断、在菜单可折行；保留键盘操作与焦点回归。

## 交互连续性（项目硬性要求）

所有用户交互都应有即时、可识别的动效或反馈；**禁止画面硬跳**。动效不是等待：快速连续操作、可取消交互、输入、焦点和滚动位置优先；原生文字输入与系统文件选择保留系统行为。内容变化不能避免时，以固定槽位、平滑高度、FLIP 或清楚的加载态保持连续，而非骤然插行或整页闪白。减动态模式取消大位置/缩放和不必要动画，状态仍明确。

| token | 时长 | 适用 |
|---|---:|---|
| micro | 140ms | hover、按下、图标和颜色 |
| fast | 160ms | 小视图过渡、菜单 |
| base | 240ms | 滑动胶囊、面板及折叠 |
| page | 260ms | 路由页面 |
| list | 340ms | 列表项入场/布局变化 |

统一快起慢收曲线 cubic-bezier(0.22,1,0.36,1)，取 `motion/tokens.ts` 及 `theme.css` 对应变量。使用 `PillRail` 共享真实 x/y/宽高插值；`ViewMotion` 不重挂载子树；`AnimatedDisclosure`/ `AnimatedDetails` 处理高度和退出；通用 `of-popover` 与 `AnimatePresence` 管理浮层离场及焦点。用有限运动的媒介查询和全局 MotionConfig 尊重系统偏好。顶栏全局亮暗胶囊与设置主题选项同步，不增加主导航入口。

[全站审计与实测](../specs/021-interaction-motion/verification.md)；以下为实际浏览器隔离演示截图：
- [1440-theme-dark](images/2026-12-29-motion-1440-theme-dark.webp)
- [390-theme-control-final](images/2026-12-29-motion-390-theme-control-final.webp)
- [1440-rss-final-motion](images/2026-12-29-motion-1440-rss-final-motion.webp)
- [source-confirm](images/2026-12-29-motion-source-confirm.webp)
- [task-created](images/2026-12-29-motion-task-created.webp)
- [discovery-result](images/2026-12-29-motion-discovery-result.webp)

## 横向分层与共享输入对象

参考项目自己的 [视差词条](https://publieople.github.io/design-museum/entry/parallax/) 与 [视图过渡词条](https://publieople.github.io/design-museum/entry/view-transitions/)；这里采用**切页驱动**的视差，而不是滚动驱动。主导航按顺序确定方向；标题 16px/260ms、控件 26px/300ms、正文 42px/360ms，移动端 55% 并受实际边界约束。不要锁住用户点击，不在整个主容器上加 transform，不留下屏宽溢出。原有详情共享媒体优先。

信息流、关注、收藏和 Agent 的输入条是同一份真实 DOM、同一输入和会话状态：页面/抽屉/右栏只保留布局插槽；独立 composer 通过实际 x/y/width/height 按帧补间移动、缩放和展开，快速切换从当前几何连续接续。不依赖截图叠层，不重发请求，减动态直接定位。详见 [专项验收](../specs/022-parallax-shared-composer/verification.md)。

### 全局工作台

工作台与顶栏同属 Shell：所有主页面（含设置）共享同一真实左栏，不根据路由隐藏、重挂载、闪动或突然改变正文占宽。桌面64/240px 图标轨/展开状态跟随设备偏好，用户显式展开/收起才补间。Agent 页面不再另画一列会话历史，直接复用工作台；设置链接和当前会话提供当前态。小于960px 时在所有页面使用一致左上角入口，展开同一工作台的窄屏抽屉，不挤正文，键盘关闭和焦点可返回；hidden/inert 禁止不可见控件接收焦点。

### 输入条可达性门禁

不要再用一级路由名称判断某控件能否出现，应以实际视图是否拥有内嵌插槽为准。仅 Agent 对话内嵌；发现来源、记忆、插件草稿、设置和其他普通页面使用同一浮动输入。预留表单底部空间，保存/放弃、提示与顶层 modal 分层明确。详情可选右栏未开启时不得藏掉角落入口。新增或调整二级路由必须运行 [全路由浏览器矩阵](../specs/024-composer-availability/verification.md)，证明单一 DOM、命中、实际可见、无溢出及状态连续；测试仅在本地 demo 使用，禁止未经安排的写入。
