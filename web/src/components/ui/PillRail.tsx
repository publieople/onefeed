import { useLayoutEffect, useRef, useState, type ReactNode, type Ref } from "react";

type Bounds = { x: number; y: number; w: number; h: number };
const equal = (a: Bounds, b: Bounds) => a.x === b.x && a.y === b.y && a.w === b.w && a.h === b.h;

/**
 * One physical selected pill, independent of item text. Measured before paint
 * and recomputed on real geometry changes. CSS interpolates x/y/width/height,
 * with no remount or reflow of the individual buttons.
 */
export default function PillRail({ as: Tag = "div", label, value, className, children }: {
  as?: "div" | "nav";
  label?: string;
  value: string | null;
  className?: string;
  children: ReactNode;
}) {
  const rail = useRef<HTMLElement>(null);
  const [bounds, setBounds] = useState<Bounds | null>(null);
  const [visible, setVisible] = useState(false);

  useLayoutEffect(() => {
    const root = rail.current;
    if (!root) return;
    let frame = 0;
    const measure = () => {
      const item = Array.from(root.querySelectorAll<HTMLElement>("[data-pill-value]"))
        .find(element => element.dataset.pillValue === value);
      if (!item) {
        setVisible(false);
        return;
      }
      const next = { x: item.offsetLeft, y: item.offsetTop, w: item.offsetWidth, h: item.offsetHeight };
      if (next.w === 0 || next.h === 0) {
        setVisible(false);
        return;
      }
      setBounds(previous => previous && equal(previous, next) ? previous : next);
      setVisible(true);
    };
    measure();
    const schedule = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(measure);
    };
    const observer = new ResizeObserver(schedule);
    observer.observe(root);
    root.querySelectorAll<HTMLElement>("[data-pill-value]").forEach(item => observer.observe(item));
    return () => { observer.disconnect(); cancelAnimationFrame(frame); };
  }, [value]);

  return <Tag
    ref={rail as Ref<HTMLDivElement> & Ref<HTMLElement>}
    aria-label={label}
    className={"of-pill-rail relative isolate " + (className || "")}
    data-pill-rail=""
  >
    {bounds && <span
      aria-hidden
      data-pill-indicator=""
      className="of-pill-indicator pointer-events-none absolute left-0 top-0 z-0 rounded-full bg-selection"
      style={{
        transform: `translate3d(${bounds.x}px,${bounds.y}px,0)`,
        width: bounds.w, height: bounds.h, opacity: visible ? 1 : 0,
      }}
    />}
    {children}
  </Tag>;
}
