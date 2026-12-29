import { History, Sparkles, X } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useLocation } from "react-router-dom";
import FilterBox from "../components/FilterBox";
import { useLauncherReveal } from "../motion/useLauncherReveal";
import { useModalScope } from "../motion/useModalScope";
import { usePresence } from "../motion/usePresence";
import { useAgentActions, useAgentHistory, useAgentSession, useAgentSurface } from "./AgentProvider";
import AgentComposer from "./AgentComposer";
import AgentHistory from "./AgentHistory";
import AgentThread from "./AgentThread";

const FOCUSABLE =
  'a[href], button:not([disabled]), textarea, input, select, [tabindex]:not([tabindex="-1"])';



/** 唤起器：没打开时只剩这一条。信息流上是底部胶囊，其他页是右下角圆钮。 */
export function AgentLauncher() {
  const { onItemPage, pinned, turns } = { ...useAgentSurface(), ...useAgentSession() };
  const { openWith } = useAgentActions();
  // 滚动感应：往下翻时它收起来让出内容，往回滚一点、或指针贴到底边再出来。
  // 收起用的是位移 + 透明（节点还在），所以还要把 tabIndex 和 pointer-events 一起关掉。
  const { shown, hold } = useLauncherReveal();
  useEffect(()=>{const sync=()=>{const el=document.getElementById("onefeed-shared-composer");hold(Boolean(el&&(el.matches(":hover")||el.contains(document.activeElement))));};window.addEventListener("onefeed:composer-hold",sync);sync();return()=>window.removeEventListener("onefeed:composer-hold",sync);},[hold]);
  const lift = shown ? "translate-y-0 opacity-100" : "translate-y-[130%] opacity-0";
  const reach = shown ? "pointer-events-auto" : "pointer-events-none";
  // ≥1800 右栏常驻，详情页再挂个圆钮就是两个入口打架
  if (onItemPage && pinned) return null;
  // 入口贴内容栏的右沿，不贴屏幕右沿：页面主体有 1240 上限，贴屏幕会在宽屏上飘到空白里去，
  // 视觉上跟内容脱节。代位盒子（motion/ghost.ts）算的是同一组边距，两边必须一起改。
  if (onItemPage) {
    return (
      <div
        data-agent-launcher-wrap="corner"
        // 夹在内容列里（外壳把两栏宽度写成 CSS 变量）：只铺视口会在宽屏上飘到空白里
        style={{ left: "var(--shell-left-w, 0px)", right: "var(--shell-right-w, 0px)" }}
        className={
          "shell-inset-x shell-lift pointer-events-none fixed bottom-0 z-30 px-6 pb-[calc(1.25rem+env(safe-area-inset-bottom))] " + lift
        }
      >
        <div className="mx-auto flex w-full max-w-[1400px] justify-end">
          <button
            onClick={() => openWith()}
            onPointerEnter={() => hold(true)}
            onPointerLeave={() => hold(false)}
            onFocus={() => hold(true)}
            onBlur={() => hold(false)}
            data-agent-launcher="corner"
            tabIndex={shown ? 0 : -1}
            className={
              "flex h-10 items-center gap-2 rounded-full border border-line/70 bg-paper/85 pl-2.5 pr-4 text-[12.5px] text-muted shadow-[0_4px_14px_rgba(26,22,14,0.08)] transition duration-200 hover:-translate-y-0.5 hover:border-ink/25 hover:bg-paper hover:text-ink " +
              reach
            }
            aria-label="打开 AI 助手"
            title="问 OneFeed（/ 或 ⌘K）"
          >
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-solid text-solid-fg">
              <Sparkles size={12} />
            </span>
            AI 助手
            {turns.length ? <span className="h-1.5 w-1.5 rounded-full bg-ink" aria-hidden /> : null}
          </button>
        </div>
      </div>
    );
  }
  return (
    <div
      data-agent-launcher-wrap="pill"
      style={{ left: "var(--shell-left-w, 0px)", right: "var(--shell-right-w, 0px)" }}
      className={"shell-inset-x shell-lift pointer-events-none fixed bottom-0 z-30 px-6 pb-[calc(1rem+env(safe-area-inset-bottom))] " + lift}
    >
      <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 h-28 bg-gradient-to-t from-paper via-paper/85 to-transparent"/>
      <div className="relative mx-auto flex w-full max-w-[1400px] justify-center">
        <div data-agent-launcher="pill" data-agent-composer-slot="launcher" data-revealed={shown} className="h-11 w-full max-w-[760px]" aria-hidden/>
      </div>
    </div>
  );
}

/**
 * 底部抽屉：窄屏、非详情页，以及详情页但不够宽的时候。
 *
 * shown / named 由外层给：关闭时 mode 立刻变成 closed，但面板得先滑下去再卸载，
 * 所以挂载与展示分成两件事（motion/usePresence）。
 * named=false 用于「抽屉正在退场、右栏已经接管」的那一帧 —— 同一时刻只能有一个
 * of-agent，两个同名会让浏览器直接取消整段转场。
 */
export function AgentSheet({ shown = true, named = true }: { shown?: boolean; named?: boolean }) {
  const { open } = useAgentSurface();
  const { open: historyOpen } = useAgentHistory();
  const { close, toggleHistory } = useAgentActions();
  const sheetRef = useRef<HTMLDivElement | null>(null);
  const [manual, setManual] = useState(false);
  // 抽屉自己也是一层弹窗：键盘得压栈（外层 Provider 压的那层是给整个 Agent 面板的，
  // 抽屉收起时它还在，得各自计数才不会互相掀栈）
  useModalScope(shown);

  // Tab 在抽屉里循环
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Tab") return;
      const root = sheetRef.current;
      if (!root) return;
      const nodes = [...Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)), ...Array.from(document.getElementById("onefeed-shared-composer")?.querySelectorAll<HTMLElement>(FOCUSABLE)??[])].filter(
        (el) => el.offsetParent !== null,
      );
      if (!nodes.length) return;
      const first = nodes[0];
      const last = nodes[nodes.length - 1];
      const active = document.activeElement;
      if (!e.shiftKey && active === last) {
        e.preventDefault();
        first.focus();
      } else if (e.shiftKey && (active === first || !root.contains(active) && !document.getElementById("onefeed-shared-composer")?.contains(active))) {
        e.preventDefault();
        last.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  // 挂到 body：切页动画会给页面容器加 transform，fixed 元素留在里面会跟着跑。
  // data-vt="agent" + 常驻名字：抽屉和详情页右栏是同一个东西换了位置，
  // 浏览器靠这个把两端插成一段「从底部滑到右侧」的位移。
  return createPortal(
    <div
      data-agent-surface="sheet"
      role="dialog"
      aria-modal="true"
      aria-owns="onefeed-shared-composer"
      aria-label="找内容"
      ref={sheetRef}
      style={{ left: "var(--shell-left-w, 0px)", right: "var(--shell-right-w, 0px)" }}
      className={
        "shell-inset-x shell-lift-sheet sheet-in fixed bottom-0 z-40 flex justify-center px-6 pb-[calc(1rem+env(safe-area-inset-bottom))] " +
        (shown ? "translate-y-0 opacity-100" : "translate-y-6 opacity-0")
      }
    >
      <div className="flex w-full max-w-[760px] flex-col gap-3">
        {/* 名字挂在面板本身，不挂外层那条通栏容器：外层是 1270 宽，
            插值出来的盒子会横着铺满整屏，看不出「从唤起器长出来」。 */}
        <div
          data-vt="agent"
          style={named ? { viewTransitionName: "of-agent" } : undefined}
          className="flex max-h-[62vh] min-h-[200px] flex-col overflow-hidden rounded-card border border-line bg-paper shadow-[0_18px_50px_rgba(26,22,14,0.14)]"
        >
          <div className="flex items-center gap-2 border-b border-line px-4 py-2.5">
            <Sparkles size={14} className="text-ink" />
            <span className="text-[13px] font-medium">找内容</span>
            <button
              onClick={() => void toggleHistory()}
              className="ml-auto rounded p-1 text-fade transition hover:bg-wash hover:text-ink"
              aria-label="最近的对话"
              title="最近的对话"
            >
              <History size={15} />
            </button>
            <button
              onClick={close}
              className="rounded p-1 text-fade transition hover:bg-wash hover:text-ink"
              aria-label="收起"
              title="收起（Esc）"
            >
              <X size={15} />
            </button>
          </div>
          {/* 这层滚动容器必须跟着历史开关一起装卸：历史收起时它是个空的 flex-1，
              会把整块高度占满，把下面的话往底下一挤 —— 顶上空一大片，内容还被裁掉 */}
          {historyOpen ? (
            <div className="min-h-0 flex-1 overflow-y-auto">
              <AgentHistory />
            </div>
          ) : null}
          <AgentThread />
          <div className="border-t border-line px-4 py-2.5">
            <button
              onClick={() => setManual((v) => !v)}
              className="text-[12px] text-fade transition hover:text-ink"
            >
              {manual ? "收起手动筛选" : "手动筛选"}
            </button>
            {manual ? (
              <FilterBox
                value=""
                parsed={null}
                onSubmit={(q) => {
                  window.dispatchEvent(new CustomEvent("onefeed:filter", { detail: { keyword: q } }));
                  close();
                }}
              />
            ) : null}
          </div>
        </div>
        <div data-agent-composer-slot="sheet" className="h-12 w-full shrink-0" aria-hidden/>
      </div>
    </div>,
    document.body,
  );
}

/**
 * One mounted form/input across routes, fixed to the viewport slot. The slots
 * reserve actual layout space; only this live DOM node flies between them.
 * Rect interpolation starts from the last rendered geometry, including rapid
 * interruption, rather than replaying an old origin or cloning the input.
 */
function SharedComposer({slot}:{slot:string}) {
  const ref=useRef<HTMLDivElement>(null);
  const geom=useRef<{x:number;y:number;w:number;h:number}|null>(null);
  const targetRef=useRef<Element|null>(null);
  const {openWith}=useAgentActions();
  useLayoutEffect(()=>{
    const el=ref.current;
    if(!el)return;
    let frame=0, until=0, trackUntil=performance.now()+650, start=geom.current;
    let observed:Element|null=null;
    const observeSize=new ResizeObserver(()=>wake(450));
    const wake=(duration=420)=>{trackUntil=Math.max(trackUntil,performance.now()+duration);if(!frame)frame=requestAnimationFrame(render);};
    let currentTarget=targetRef.current;
    const reduced=window.matchMedia("(prefers-reduced-motion: reduce)");
    const render=(time:number)=>{
      frame=0;
      const rail=(slot==="hidden"||slot==="launcher")?document.querySelector<HTMLElement>("[data-agent-composer-slot=rail]"):null;
      const target=rail??document.querySelector<HTMLElement>('[data-agent-composer-slot="'+slot+'"]');
      if(target && target.getClientRects().length) {
        const r=target.getBoundingClientRect();
        const next={x:r.left,y:r.top,w:r.width,h:r.height};
        if(currentTarget!==target){ start=geom.current;currentTarget=target;targetRef.current=target;until=time+340;trackUntil=Math.max(trackUntil,until+100); }
        if(observed!==target){observeSize.disconnect();observeSize.observe(target);observed=target;}
        const t=reduced.matches||!start?1:Math.max(0,Math.min(1,1-(until-time)/340));
        const ease=1-Math.pow(1-t,3);
        const from=start??next;
        const g=t===1?next:{x:from.x+(next.x-from.x)*ease,y:from.y+(next.y-from.y)*ease,w:from.w+(next.w-from.w)*ease,h:from.h+(next.h-from.h)*ease};
        if(!geom.current||Math.abs(geom.current.x-g.x)+Math.abs(geom.current.y-g.y)+Math.abs(geom.current.w-g.w)+Math.abs(geom.current.h-g.h)>.05){
          el.style.transform='translate3d('+g.x+'px,'+g.y+'px,0)';
          el.style.width=g.w+'px';el.style.height=g.h+'px';geom.current=g;
        }
        const visible=target.dataset.agentComposerSlot==="page"?g.y+g.h>57&&g.y<window.innerHeight:target.dataset.agentComposerSlot!=="launcher"||g.y<window.innerHeight||el.contains(document.activeElement);
        el.style.visibility=visible?"visible":"hidden";el.style.pointerEvents=visible?"auto":"none";
        el.inert=!visible;
      } else if(slot==="hidden") {
        el.style.visibility="hidden";el.style.pointerEvents="none";el.inert=true;targetRef.current=null;currentTarget=null;
      }
      if(time<trackUntil)frame=requestAnimationFrame(render);
    };
    const onLayout=()=>wake(450);
    const mutations=new MutationObserver(records=>{if(records.some(record=>!el.contains(record.target)))wake(450);});
    mutations.observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:["data-revealed"]});
    window.addEventListener("resize",onLayout);window.addEventListener("scroll",onLayout,true);
    document.addEventListener("transitionrun",onLayout,true);
    // The old geometry remains visible while a lazily loaded destination mounts.
    render(performance.now());
    return ()=>{cancelAnimationFrame(frame);observeSize.disconnect();mutations.disconnect();window.removeEventListener("resize",onLayout);window.removeEventListener("scroll",onLayout,true);document.removeEventListener("transitionrun",onLayout,true);};
  },[slot]);
  return createPortal(<div ref={ref} id="onefeed-shared-composer" data-composer-mode={slot}
    onPointerEnter={()=>window.dispatchEvent(new Event("onefeed:composer-hold"))} onPointerLeave={()=>window.dispatchEvent(new Event("onefeed:composer-hold"))}
    onFocus={()=>window.dispatchEvent(new Event("onefeed:composer-hold"))} onBlur={()=>requestAnimationFrame(()=>window.dispatchEvent(new Event("onefeed:composer-hold")))}
    className="fixed left-0 top-0 z-[45] min-w-0" style={{visibility:"hidden",pointerEvents:"none"}}>
    <AgentComposer launcher={slot==="launcher"} onLaunch={()=>openWith()}/>
  </div>,document.body);
}

export default function AgentSurface() {
  const { mode, onAgentPage,onItemPage } = useAgentSurface();
  const { pathname,search } = useLocation();
  const chat=onAgentPage && !["discover","memory","drafts"].includes(new URLSearchParams(search).get("view")||"");
  const sheet = usePresence(!onAgentPage && mode === "sheet", 220);
  const floating=!onAgentPage&&pathname!=="/settings";
  const slot=chat?"page":onAgentPage?"hidden":mode==="rail"?"rail":mode==="sheet"&&sheet.mounted?"sheet":floating&&!onItemPage?"launcher":"hidden";
  return (
    <>
      {floating && mode==="closed" ? <AgentLauncher /> : null}
      {!onAgentPage && sheet.mounted ? <AgentSheet shown={sheet.shown} named={mode === "sheet"} /> : null}
      <SharedComposer slot={slot}/>
    </>
  );
}
