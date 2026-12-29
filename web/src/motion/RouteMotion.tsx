import { useLayoutEffect, useRef, type ReactNode } from "react";
import { EASE_CSS, ROUTE_PARALLAX } from "./tokens";

type Layer = keyof Pick<typeof ROUTE_PARALLAX, "heading" | "controls" | "content">;

/**
 * 只给实际标题/控件/内容分层进场，不移动 page-shell（其子树含 fixed/ sticky
 * 浮层）。用独立 translate 属性，不会覆盖卡片 FLIP 或共享元素的 transform。
 * 无退出 DOM、副本或点击遮罩：连续点击时上一次动画直接取消。
 */
export default function RouteMotion({ direction, path, children }: {
  path: string; direction: -1 | 0 | 1; children: ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  // 本组件以 pathname 为 key。不能因同一路由里的 query/state 变化（例如返回详情后
  // 第一次选择 RSS 来源）让旧的路由动画重新播放。
  const initialDirection = useRef(direction).current;
  useLayoutEffect(() => {
    const root = ref.current?.firstElementChild;
    if (!initialDirection || !(root instanceof HTMLElement) || !root.animate) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (reduced.matches || document.documentElement.classList.contains("vt-running")) return;
    const scale = window.matchMedia("(max-width: 639px)").matches ? ROUTE_PARALLAX.narrowScale : 1;
    const animations: Animation[] = [];
    const elements = Array.from(root.children).filter((node): node is HTMLElement => {
      if (!(node instanceof HTMLElement)) return false;
      const style = getComputedStyle(node);
      return style.position !== "fixed" && style.position !== "sticky" && style.display !== "none";
    });
    const title = elements.find(node => node.matches("h1, header, [data-feed-controls]") || node.querySelector("h1"));
    for (const node of elements) {
      const layer: Layer = node === title ? "heading" :
        node.matches("nav, [data-feed-source-row], [role=tablist]") ||
        (title && node === title.nextElementSibling && elements.length > 2) ? "controls" : "content";
      const { distance, duration } = ROUTE_PARALLAX[layer];
      // Clamp to the real available margin. On a narrow screen, keep the viewport from growing a
      // horizontal scrollbar even for a full-width element. Avoid overflow:hidden on the shell,
      // which would clip menus and alter sticky positioning.
      const box = node.getBoundingClientRect();
      const available = initialDirection > 0 ? document.documentElement.clientWidth - box.right : box.left;
      const travel = Math.min(distance * scale, Math.max(0, available - 1));
      if (box.width <= 0 || box.height <= 0 || travel <= 0) continue;
      const animation = node.animate([
        { translate: `${travel * initialDirection}px 0`, opacity: layer === "heading" ? 0.76 : 0.64 },
        { translate: "0px 0", opacity: 1 },
      ], { duration: duration * 1000, easing: EASE_CSS });
      animations.push(animation);
    }
    const cancel = () => animations.forEach(animation => animation.cancel());
    const preferenceChanged = () => { if (reduced.matches) cancel(); };
    reduced.addEventListener("change", preferenceChanged);
    return () => {
      reduced.removeEventListener("change", preferenceChanged);
      cancel();
    };
  }, [initialDirection]);

  return <div ref={ref} data-route-motion={path}>{children}</div>;
}
