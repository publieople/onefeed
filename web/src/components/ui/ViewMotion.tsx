import { useLayoutEffect, useRef, type ReactNode } from "react";
import { DUR, EASE_CSS } from "../../motion/tokens";

/** Fade a changed subview in place; never remount forms or restart scroll/Agent state. */
export default function ViewMotion({ value, className, children }: {
  value: string; className?: string; children: ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const previous = useRef(value);
  useLayoutEffect(() => {
    const changed = previous.current !== value;
    previous.current = value;
    if (!changed || !ref.current || typeof ref.current.animate !== "function" || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const animation = ref.current.animate([{ opacity: 0.7 }, { opacity: 1 }], {
      duration: DUR.fast * 1000, easing: EASE_CSS,
    });
    return () => animation.cancel();
  }, [value]);
  return <div ref={ref} data-view-motion="" className={className}>{children}</div>;
}
