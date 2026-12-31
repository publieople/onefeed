/**
 * 全站动效的唯一真源。
 *
 * 之前时长散在各处（0.16 / 0.18 / 0.22 / 0.24 / 0.34 / 0.42 混用），
 * 同一个「面板展开」在三个页面是三个速度，看起来像三个人写的。
 * 现在 JS 从这里取，CSS 侧对应 --dur-* / --ease-out 变量，改一处就是改全站。
 */

/** 主曲线：快起慢收，收得干净 */
export const EASE: [number, number, number, number] = [0.22, 1, 0.36, 1];

/** 同上，给 CSS 用 */
export const EASE_CSS = "cubic-bezier(0.22, 1, 0.36, 1)";

/** 秒。命名按「用在哪」分，不按数值分。 */
export const DUR = {
  /** 按下、hover、图标切换这类即时反馈 */
  micro: 0.14,
  /** 图标、小元素切换 */
  fast: 0.16,
  /** 面板、浮层进出 */
  base: 0.24,
  /** 切页 */
  page: 0.26,
  /** 列表逐项进场 */
  list: 0.34,
} as const;

/** DUR 的短别名，新代码用这个 */
export const D = { fast: 0.16, base: 0.24, slow: 0.38, page: 0.42 } as const;

export const SPRING = { type: "spring" as const, stiffness: 420, damping: 34, mass: 0.7 };

/** 面板、抽屉：起手轻，收尾不弹 */
export const SPRING_SOFT = { type: "spring" as const, stiffness: 320, damping: 34 };

/** 胶囊、分段控件这类小控件：跟手、回位快 */
export const SPRING_SNAPPY = { type: "spring" as const, stiffness: 460, damping: 38 };

/** 列表进场：卡片按顺序错开一点点 */
export const listItem = (index: number) => ({
  initial: { opacity: 0, y: 10 },
  animate: { opacity: 1, y: 0 },
  transition: { duration: DUR.list, ease: EASE, delay: Math.min(index, 11) * 0.022 },
});

/**
 * 刷新演出（清场 → 逐个登场）。
 *
 * 数字与 docs/refresh-ux-2026-11-22.md §5.3 的时间轴一一对应，改这里就是改演出；
 * 组件里不要再写 200 / 18 / 45 这类魔法数，否则调一次要翻四个文件。
 * cap 是阶梯上限：第 13 张起不再加延迟，否则 30 张要飘 2.5s。
 */
export const REVEAL = {
  /** 单张旧卡收场时长 */
  collapse: 200,
  /** 逆序收场的间隔 */
  gap: 18,
  /** 收完到立新之间的留白；没有这 60ms，收→立会像闪屏 */
  hold: 60,
  /** 老卡整组淡入（不逐个、不计入阶梯） */
  base: 160,
  /** 单张新卡弹出时长 */
  pop: 300,
  /** 新卡逐个登场的间隔 */
  step: 45,
  /** 阶梯上限 */
  cap: 12,
  /** 少于此数走轻量档：只为 1–2 张把整屏收掉是失衡的 */
  min: 3,
} as const;

/** 收场相位要等多久（含留白），与 CSS 里的 collapse/gap 对齐 */
export const revealCollapseMs = (count: number) =>
  REVEAL.collapse + REVEAL.hold + Math.min(REVEAL.cap, Math.max(0, count)) * REVEAL.gap;

/** 登场相位要等多久 */
export const revealPopMs = (count: number) =>
  REVEAL.pop + Math.min(REVEAL.cap, Math.max(0, count)) * REVEAL.step;

/** 切页：进来的一页从行进方向偏一点再归位，退出的反向淡出。 */
export const pageVariants = (dir: 1 | -1) => ({
  initial: { opacity: 0.65, y: 6 * dir, scale: 0.998 },
  animate: { opacity: 1, y: 0, scale: 1 },
  exit: { opacity: 0, y: -10 * dir, scale: 0.995 },
});

/** 顶栏顺序与真实导航一致；作者/详情是更深一层，返程向左。 */
const ROUTES = ["/", "/following", "/agent", "/collect", "/settings"];
function routeRank(path: string): number {
  const root = "/" + path.split("/")[1];
  const normalized = root === "/sources" || root === "/market" ? "/settings" :
    root === "/workbench" ? "/following" : root;
  const index = ROUTES.indexOf(normalized);
  return index < 0 ? ROUTES.length : index;
}
export function routeDirection(from: string, to: string): -1 | 0 | 1 {
  if (from === to) return 0;
  return routeRank(to) >= routeRank(from) ? 1 : -1;
}

/** 路由视差：标题先到，操作栏其次，主要内容稍远、稍慢。小屏统一缩短行程。 */
export const ROUTE_PARALLAX = {
  heading: { distance: 16, duration: DUR.page },
  controls: { distance: 26, duration: DUR.page + 0.04 },
  content: { distance: 42, duration: DUR.page + 0.10 },
  narrowScale: 0.55,
} as const;
