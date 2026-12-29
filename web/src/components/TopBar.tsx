import { useEffect, useState } from "react";
import { flushSync } from "react-dom";
import { RefreshCw, Settings } from "lucide-react";
import { NavLink } from "react-router-dom";
import { getJSON, type Health, type RunState } from "../api";
import { DEMO } from "../demo";
import { applyTheme, currentTheme, runThemeTransition, type Theme } from "../theme";
import CollectPill from "./CollectPill";
import RefreshProgress from "./RefreshProgress";

interface Props {
  health: Health | null;
  progress: RunState | null;
  onRefresh: () => void;
  /** 「重试失败」要把平台列表递回去 */
  onRetry: (platforms: string[]) => void;
}

export default function TopBar({ health, progress, onRefresh, onRetry }: Props) {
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
  const [, setTheme] = useState<Theme>(() => currentTheme());

  const flipTheme = () => {
    const next: Theme = currentTheme() === "dark" ? "light" : "dark";
    // 换色和图标都要在同一帧里换掉，View Transition 抓到的「新页面」才是目标主题
    runThemeTransition(() => {
      applyTheme(next);
      flushSync(() => setTheme(next));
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
      <div className="relative flex h-14 w-full items-center gap-1 px-2 sm:gap-4 sm:px-6">
        <NavLink to="/" className="flex items-baseline gap-2">
          <span className="flex h-6 w-6 items-center justify-center rounded-md bg-solid text-[13px] font-semibold text-solid-fg">
            O
          </span>
          <span className="hidden text-[17px] font-semibold tracking-tight md:inline">OneFeed</span>
          <span className="hidden text-[11px] uppercase tracking-[0.16em] text-fade xl:inline">
            feed · {health?.plugins ?? 0} sources
          </span>
        </NavLink>
        {/* 四个核心区域；设置是全局工具，而不是第五个内容入口。 */}
        <nav aria-label="主导航" className="flex min-w-0 flex-1 items-center justify-center gap-0.5 whitespace-nowrap sm:gap-1">
          {[
            {to:"/",name:"信息流",end:true},
            {to:"/following",name:"关注列表",end:false},
            {to:"/agent",name:"Agent",end:false},
            {to:"/collect",name:"收藏",end:false},
          ].map(item=><NavLink key={item.to} to={item.to} end={item.end} className={({isActive})=>"relative inline-flex h-10 shrink-0 items-center justify-center rounded-lg px-2 text-[12px] font-medium transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-ink sm:px-3 sm:text-[13px] "+(isActive?"bg-wash text-ink":"text-muted hover:bg-wash/60 hover:text-ink")}>
             {item.name}{item.to==="/following"&&unread>0&&<span aria-label={unread+" 条未读简报"} className="absolute -right-0.5 top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-solid px-1 text-[10px] text-solid-fg">{unread>99?"99+":unread}</span>}
          </NavLink>)}
        </nav>
        <div className="flex shrink-0 items-center gap-1">
          <div className="relative flex items-center">
            <RefreshProgress progress={progress} hint={hint} onRetry={onRetry} />
            <button onClick={clickRefresh} title={refreshTitle} aria-label={refreshTitle}
              className="flex hit-44 h-9 w-9 items-center justify-center rounded-full text-muted transition hover:bg-wash">
              <RefreshCw size={17} className={running ? "animate-spin" : ""} />
            </button>
          </div>
          <div className="hidden lg:block"><CollectPill health={health} onRetry={onRetry} /></div>
          <NavLink
            to="/settings"
            title="设置"
            aria-label="设置"
            className={({ isActive }) =>
              "flex hit-44 h-9 w-9 items-center justify-center rounded-full transition hover:bg-wash " +
              (isActive ? "bg-wash text-ink" : "text-muted")
            }
          >
            <Settings size={17} />
          </NavLink>
        </div>
      </div>
    </header>
  );
}
