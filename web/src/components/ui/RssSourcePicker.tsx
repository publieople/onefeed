import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { Check, ChevronDown, Rss } from "lucide-react";
import { popScope, pushScope } from "../../motion/useHotkeys";
import { usePresence } from "../../motion/usePresence";
import { useReducedMotion } from "framer-motion";
import { DUR } from "../../motion/tokens";

export interface RssSourceOption {
  id: string;
  title: string;
  group_name: string;
}

/**
 * 始终占用同一个筛选栏位置，来源过长也只截断标签。弹层使用 listbox，
 * 选择会立即更新 RSS 过滤，不把浏览器原生菜单或新增行塞进网格。
 */
export default function RssSourcePicker({
  active, value, sources, onChange,
}: {
  active: boolean;
  value: string;
  sources: RssSourceOption[];
  onChange: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const reduce = useReducedMotion();
  const presence = usePresence(open, reduce ? 0 : DUR.fast * 1000);
  const popup = useRef<HTMLDivElement>(null);
  useEffect(() => { if (popup.current) popup.current.inert = !open; }, [open]);
  const [focusIndex, setFocusIndex] = useState(0);
  const wrap = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const id = useId();
  const options = [
    { id: "", title: "全部 RSS", group_name: "" },
    ...sources,
    ...(value && !sources.some((s) => s.id === value)
      ? [{ id: value, title: "指定订阅（历史记录）", group_name: "" }]
      : []),
  ];
  const selected = active ? options.findIndex((option) => option.id === value) : -1;
  const label = selected >= 0 ? options[selected].title : "RSS 来源";

  const close = (restoreFocus = false) => {
    setOpen(false);
    if (restoreFocus) trigger.current?.focus({ preventScroll: true });
  };
  const show = (index = Math.max(0, selected)) => {
    setFocusIndex(index);
    setOpen(true);
  };

  useEffect(() => {
    if (!open) return;
    pushScope("dialog");
    const outside = (event: PointerEvent) => {
      if (!wrap.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    return () => {
      document.removeEventListener("pointerdown", outside);
      popScope("dialog");
    };
  }, [open]);

  useEffect(() => {
    if (!open || !list.current) return;
    const container = list.current;
    const option = container.querySelectorAll<HTMLElement>('[role="option"]')[focusIndex];
    if (!option) return;
    option.focus({ preventScroll: true });
    // 只滚动菜单内部，而非页面，避免打开下拉时整页跟着移动。
    const optionBox = option.getBoundingClientRect();
    const containerBox = container.getBoundingClientRect();
    if (optionBox.top < containerBox.top) container.scrollTop -= containerBox.top - optionBox.top;
    else if (optionBox.bottom > containerBox.bottom) container.scrollTop += optionBox.bottom - containerBox.bottom;
  }, [open, focusIndex]);

  function step(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      close(true);
      return;
    }
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    event.stopPropagation();
    setFocusIndex((n) => event.key === "Home" ? 0
      : event.key === "End" ? options.length - 1
      : event.key === "ArrowDown" ? (n + 1) % options.length
      : (n - 1 + options.length) % options.length);
  }

  return (
    <div
      ref={wrap}
      data-rss-source-picker=""
      className="relative w-[132px] shrink-0 sm:w-[196px]"
      onBlur={(event) => {
        if (event.relatedTarget === trigger.current ||
            (event.relatedTarget && !wrap.current?.contains(event.relatedTarget))) close();
      }}
    >
      <button
        ref={trigger}
        type="button"
        aria-label={'订阅来源：' + label}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        title={label}
        onClick={() => open ? close() : show()}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            event.stopPropagation();
            if (!open) show(event.key === "ArrowUp" && selected < 0 ? options.length - 1 : Math.max(0, selected));
          } else if (event.key === "Escape" && open) {
            event.preventDefault();
            event.stopPropagation();
            close(true);
          }
        }}
        className={"of-choice h-11 w-full gap-1.5 px-2.5 text-[12px] sm:h-9 sm:px-3 " +
          (active || open ? "bg-selection text-selection-fg hover:bg-selection hover:text-selection-fg" : "border border-line bg-paper")}
      >
        <Rss size={14} className="shrink-0" aria-hidden />
        <span className="min-w-0 flex-1 truncate text-left">{label}</span>
        <ChevronDown size={14} className={"shrink-0 transition-transform motion-reduce:transition-none " + (open ? "rotate-180" : "")} aria-hidden />
      </button>
      {presence.mounted && (
        <div ref={popup} aria-hidden={open ? undefined : true} data-popover-state={open?"open":"closed"} className={"of-popover absolute right-0 top-full z-40 mt-2 w-[min(18rem,calc(100vw-48px))] rounded-group border border-line bg-card p-1.5 shadow-pop "+(open?"":"pointer-events-none")}>
          <div
            ref={list}
            id={id}
            role={open ? "listbox" : undefined}
            aria-label="订阅来源"
            onKeyDown={step}
            className="max-h-[min(18rem,50vh)] space-y-0.5 overflow-y-auto overscroll-contain"
          >
            {options.map((option, index) => {
              const on = index === selected;
              return (
                <button
                  key={option.id}
                  type="button"
                  role="option"
                  aria-selected={on}
                  tabIndex={-1}
                  onFocus={() => setFocusIndex(index)}
                  onClick={() => { onChange(option.id); close(true); }}
                  className={"flex min-h-10 w-full items-center gap-2 rounded-full px-3 py-2 text-left text-[13px] transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-accent " +
                    (on ? "bg-selection text-selection-fg" : "text-ink hover:bg-wash")}
                >
                  <span className="flex w-4 shrink-0 justify-center">{on ? <Check size={14} aria-hidden /> : null}</span>
                  <span className="min-w-0 flex-1 [overflow-wrap:anywhere]" title={option.group_name ? option.group_name + " / " + option.title : option.title}>
                    {option.group_name && <span className="text-xs text-muted">{option.group_name} / </span>}
                    {option.title}
                  </span>
                </button>
              );
            })}
          </div>
          {sources.length === 0 && <p className="px-3 py-2 text-xs text-muted">暂无 RSS 订阅，可在设置中添加。</p>}
        </div>
      )}
    </div>
  );
}
