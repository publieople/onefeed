import { useEffect, useState, useSyncExternalStore } from "react";
import { flushSync } from "react-dom";
import { Moon, RefreshCw, Settings, Sun, PanelLeftOpen } from "lucide-react";
import { NavLink, useLocation } from "react-router-dom";
import { getJSON, type Health, type RunState } from "../api";
import { DEMO } from "../demo";
import { applyTheme, currentTheme, runThemeTransition, subscribeTheme, type Theme } from "../theme";
import CollectPill from "./CollectPill";
import RefreshProgress from "./RefreshProgress";
import PillRail from "./ui/PillRail";

interface Props {
  health: Health | null;
  progress: RunState | null;
  onRefresh: () => void;
  /** 「重试失败」要把平台列表递回去 */
  onRetry: (platforms: string[]) => void;
  mobileSidebar?:boolean;sidebarOpen?:boolean;onSidebar?:()=>void;
}

export default function TopBar({ health, progress, onRefresh, onRetry,mobileSidebar,sidebarOpen,onSidebar }: Props) {
  const pathname = useLocation().pathname;
  const activePill = pathname === "/" ? "/" : ["/following", "/agent", "/collect"].find(path =>
    pathname === path || pathname.startsWith(path + "/")) ?? null;
  const running = Boolean(progress?.running);
  const done = progress?.done ?? 0;
  const total = progress?.total ?? 0;
  // 正在抓哪个平台、抓完了几个：只转圈看不出「它还在动」还是「卡住了」
  const runningRow = Object.entries(progress?.plugins ?? {}).find(([, p]) => p.status === "running");
  const runningLabel = runningRow ? runningRow[1].label || runningRow[0] : "";
  const refreshTitle = running
    ? (runningLabel ? "正在抓 " + runningLabel + "，" : "正在抓取，") + "已完成 " + done + "/" + total
    : "刷新全部平台";

  // 运行中不再把按钮禁用掉：点了没反应比转圈更糟。
  // 进度就贴在按钮左边，所以不必再把人送到别处 —— 把进度件重新亮一下就行。
  const [hint, setHint] = useState(0);
  const clickRefresh = () => {
    if (!running) {
      onRefresh();
      return;
    }
    setHint((n) => n + 1);
  };

  const [unread,setUnread]=useState(0);
  useEffect(()=>{if(DEMO)return;const refresh=()=>void getJSON<{unread:number}>("/api/watch/notifications?summary=true").then(r=>setUnread(r.unread)).catch(()=>{});refresh();const timer=window.setInterval(refresh,10000);window.addEventListener("onefeed:watch-notifications",refresh);return()=>{clearInterval(timer);window.removeEventListener("onefeed:watch-notifications",refresh);};},[]);
  const theme = useSyncExternalStore(subscribeTheme, currentTheme);

  const flipTheme = () => {
    const next: Theme = currentTheme() === "dark" ? "light" : "dark";
    // 换色和图标都要在同一帧里换掉，View Transition 抓到的「新页面」才是目标主题
    runThemeTransition(() => {
      flushSync(() => applyTheme(next));
    });
  };

  // 「t」键换主题；外观设置也提供同样的操作。
  useEffect(() => {
    const onTheme = () => flipTheme();
    window.addEventListener("onefeed:theme", onTheme);
    return () => window.removeEventListener("onefeed:theme", onTheme);
    // flipTheme 读取当前 DOM 中的主题，不依赖渲染时的旧值。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    // 顶栏独立成一层转场元素：整页在飞，导航不能跟着抖
    <header
      data-vt="topbar"
      style={{ viewTransitionName: "of-topbar" }}
      className="sticky top-0 z-30 border-b border-line bg-paper"
    >
      {/* 通栏：品牌贴左缘、操作贴右缘，和下面两栏同一条边线对齐 */}
      <div className="relative flex h-14 w-full items-center gap-1 px-2 max-[359px]:h-auto max-[359px]:flex-wrap max-[359px]:py-1 sm:gap-4 sm:px-6">
        {mobileSidebar?<button type="button" onClick={onSidebar} aria-label="打开 Agent 工作台"
          aria-expanded={sidebarOpen} aria-controls="onefeed-left-workbench"
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-wash text-ink transition hover:bg-selection focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent">
          <PanelLeftOpen size={16}/>
        </button>:<NavLink to="/" className="flex items-baseline gap-2">
          <span className="flex h-6 w-6 items-center justify-center rounded-md bg-solid text-[13px] font-semibold text-solid-fg">
            O
          </span>
          <span className="hidden text-[17px] font-semibold tracking-tight md:inline">OneFeed</span>
          <span className="hidden text-[11px] uppercase tracking-[0.16em] text-fade xl:inline">
            feed · {health?.plugins ?? 0} sources
          </span>
        </NavLink>}
        {/* 四个核心区域；设置是全局工具，而不是第五个内容入口。 */}
        <nav aria-label="主导航" className="flex min-w-0 flex-1 items-center justify-center whitespace-nowrap max-[359px]:order-3 max-[359px]:basis-full"><PillRail value={activePill} className="of-segmented w-fit">
          {[
            {to:"/",name:"信息流",end:true},
            {to:"/following",name:"关注列表",end:false},
            {to:"/agent",name:"Agent",end:false},
            {to:"/collect",name:"收藏",end:false},
          ].map(item=><NavLink key={item.to} data-pill-value={item.to} to={item.to} end={item.end} className="of-choice h-9 shrink-0 px-1.5 text-[12px] max-[359px]:px-3 sm:px-4 sm:text-[13px]">
             {item.name}{item.to==="/following"&&unread>0&&<span aria-label={unread+" 条未读简报"} className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-solid px-1 text-[10px] text-solid-fg ring-2 ring-paper">{unread>99?"99+":unread}</span>}
          </NavLink>)}
        </PillRail></nav>
        <div className="flex shrink-0 items-center gap-1 max-[359px]:ml-auto">
          <div className="relative flex items-center">
            <RefreshProgress progress={progress} hint={hint} onRetry={onRetry} />
            <button onClick={clickRefresh} title={refreshTitle} aria-label={refreshTitle}
              className="flex hit-44 h-9 w-9 items-center justify-center rounded-full text-muted transition hover:bg-wash">
              <RefreshCw size={17} className={running ? "animate-spin" : ""} />
            </button>
          </div>
          <div className="hidden lg:block"><CollectPill health={health} onRetry={onRetry} /></div>
          <button
            type="button"
            onClick={flipTheme}
            title={theme === "dark" ? "切换到亮色（T）" : "切换到暗色（T）"}
            aria-label={theme === "dark" ? "切换到亮色" : "切换到暗色"}
            className="flex hit-44 h-9 w-9 items-center justify-center rounded-full bg-wash text-ink transition hover:bg-selection focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent"
          >
            {theme === "dark" ? <Sun size={17} aria-hidden /> : <Moon size={17} aria-hidden />}
          </button>
          <NavLink
            to="/settings"
            title="设置"
            aria-label="设置"
            className={({ isActive }) =>
              "flex hit-44 h-9 w-9 items-center justify-center rounded-full transition hover:bg-wash " +
              (isActive ? "bg-selection text-selection-fg" : "text-muted")
            }
          >
            <Settings size={17} />
          </NavLink>
        </div>
      </div>
    </header>
  );
}
