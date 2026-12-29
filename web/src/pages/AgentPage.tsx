import { Plus, Sparkles, MessageSquare, Brain, FileCode, History, Rss } from "lucide-react";
import { useEffect,lazy,Suspense,useState } from "react";
import { Link, useNavigate, useParams,useSearchParams } from "react-router-dom";
import type { AgentThread as AgentThreadMeta } from "../api";
import { useAgentActions, useAgentHistory, useAgentSession } from "../agent/AgentProvider";

import AgentThreadView from "../agent/AgentThread";
import SectionTabs from "../components/SectionTabs";
import ViewMotion from "../components/ui/ViewMotion";
import AnimatedDisclosure from "../components/ui/AnimatedDisclosure";
import SubscriptionDiscovery from "../components/SubscriptionDiscovery";
import type {OutletCtx} from "../App";
const Workbench=lazy(()=>import("./WorkbenchPage"));

/**
 * 全页形态：/agent 或 /agent/:threadId。
 * 左栏是会话史，右边是当前这段 —— 坐下来连着聊十几轮、或者回看以前的对话都在这儿。
 */
export default function AgentPage({ctx}:{ctx:OutletCtx}) {
  const { threadId: routeThread } = useParams();
  const navigate = useNavigate();
  const { threadId, turns, busy } = useAgentSession();
  const { items, loading, running = [] } = useAgentHistory();
  const { loadHistory, resumeThread, newThread,openWith } = useAgentActions();
  const [params,setParams]=useSearchParams();
  const raw=params.get("view");const view=raw==="discover"||raw==="memory"||raw==="drafts"?raw:"chat";
  const [showHistory,setShowHistory]=useState(false);
  const tabs=[{id:"chat",name:"对话",icon:<MessageSquare size={15}/>},{id:"discover",name:"发现来源",icon:<Rss size={15}/>},{id:"memory",name:"记忆",icon:<Brain size={15}/>},{id:"drafts",name:"插件草稿",icon:<FileCode size={15}/>}];
  const ask=(text:string)=>{setParams({}, {replace:true});openWith(text);};

  useEffect(() => {
    document.title = "Agent · OneFeed";
    void loadHistory();
  }, [loadHistory]);

  /* 刷新 / 直接进来：localStorage 里那段对话还没铺开，先拉回来 */
  useEffect(() => {
    if (view!=="chat" || routeThread || !threadId || turns.length) return;
    void resumeThread({ id: threadId, title: "", runs: 0, updated_at: 0 });
  }, [routeThread, threadId, turns.length, resumeThread,view]);

  /* 带着 threadId 进来（分享、刷新、历史回退）：把那段铺回来 */
  useEffect(() => {
    if(view!=="chat" || !routeThread || routeThread === threadId) return;
    const found = items.find((t) => t.id === routeThread);
    if (found) {
      void resumeThread(found);
      return;
    }
    // 列表还没回来时先按 id 拉，标题等列表回来再补
    if (!loading) {
      const stub: AgentThreadMeta = { id: routeThread, title: "", runs: 0, updated_at: 0 };
      void resumeThread(stub);
    }
  }, [routeThread, threadId, items, loading, resumeThread,view]);

  const openThread = (item: AgentThreadMeta) => {
    navigate("/agent/" + encodeURIComponent(item.id), { replace: true });
    void resumeThread(item);setShowHistory(false);
  };

  const historyContents = <>
<div className="mb-2 flex items-center gap-2 text-xs font-medium text-muted"><History size={14}/> 对话历史</div>
          <div className="max-h-64 space-y-1 overflow-y-auto lg:max-h-[calc(100vh-260px)]">
            {items.map(item=><button key={item.id} onClick={()=>openThread(item)} aria-current={item.id===threadId?"true":undefined}
              className={"flex min-h-10 w-full items-center gap-2 rounded-full px-3 py-2 text-left text-[13px] transition "+(item.id===threadId?"bg-selection text-selection-fg":"text-muted hover:bg-card")}>
              <span className="min-w-0 flex-1 truncate">{item.title||"新对话"}</span>{running.includes(item.id)&&<span aria-label="后台还在跑" className="h-1.5 w-1.5 shrink-0 rounded-full bg-accent"/>}<span className="shrink-0 text-[11px] text-fade">{item.runs} 轮</span>
            </button>)}
            {!items.length&&<p className="px-2 py-4 text-xs text-muted">{loading?"正在读取…":"还没有对话。"}</p>}
          </div>
  </>;

  return (
    <div className="mx-auto max-w-6xl min-w-0 pb-8 pt-6">
      <header className="mb-4 flex items-start justify-between gap-3">
        <div><h1 className="of-page-heading">Agent</h1><p className="of-page-caption">对话、发现信息来源、管理记忆和插件草稿。</p></div>
        <button onClick={()=>{newThread();navigate("/agent",{replace:true});}} className="of-primary shrink-0"><Plus size={15}/> 新对话</button>
      </header>
      <SectionTabs tabs={tabs} value={view} label="Agent 工具" onChange={v=>setParams(v==="chat"?{}:{view:v})}/>
      <ViewMotion value={view} className="mt-5 min-w-0">
      {view==="discover"?<section className="max-w-3xl"><SubscriptionDiscovery mode="search" onAsk={ask} onAdded={()=>{ctx.bump();window.dispatchEvent(new CustomEvent("onefeed:rss-sources-updated"));}}/><p className="text-xs text-muted">已添加的来源统一在 <Link className="underline" to="/settings?section=sources">设置 · 订阅与来源</Link> 管理。</p></section>:view==="memory"||view==="drafts"?<Suspense fallback={<p className="text-sm text-muted">正在读取…</p>}><Workbench ctx={ctx} embedded view={view}/></Suspense>:<>
      <div className="mb-4 flex flex-wrap items-center gap-1.5">
        <button className="of-button px-2 text-xs sm:px-3.5 lg:hidden" onClick={()=>setShowHistory(!showHistory)} aria-expanded={showHistory}><History size={13}/> 对话历史</button>
        <button className="of-button px-2 text-xs sm:px-3.5" onClick={()=>ask("帮我发现并订阅这个公开网站或博主：")}>发现订阅</button>
        <button className="of-button px-2 text-xs sm:px-3.5" onClick={()=>ask("帮我持续关注这个主题：")}>持续关注</button>
        <button className="of-button px-2 text-xs sm:px-3.5" onClick={()=>ask("整理最近一周的重要动态，附出处")}>整理简报</button>
      </div>
      <AnimatedDisclosure open={showHistory} className="lg:hidden"><aside className="mb-4 min-w-0 rounded-panel bg-wash/65 p-4">{historyContents}</aside></AnimatedDisclosure>
      <div className="grid min-w-0 gap-4 lg:grid-cols-[224px_minmax(0,1fr)]">
        <aside className="hidden lg:block min-w-0 rounded-panel bg-wash/65 p-4">{historyContents}</aside>
        <section className="flex min-w-0 h-[calc(100dvh-370px)] min-h-[330px] sm:h-[calc(100dvh-340px)] flex-col overflow-hidden of-panel">
          <div className="flex items-center gap-2 border-b border-line/70 px-5 py-3"><Sparkles size={14}/><span className="min-w-0 flex-1 truncate text-[13px] font-medium">{items.find(x=>x.id===threadId)?.title||"新的对话"}</span><span className="shrink-0 text-[11px] text-fade">{busy?"正在处理…":turns.length?turns.length+" 条消息":""}</span></div>
          <AgentThreadView padding="px-4 py-4" />
          <div className="border-t border-line/70 bg-wash/25 p-4"><div data-agent-composer-slot="page" className="h-12 w-full" aria-hidden/></div>
        </section>
      </div>
      </>}
      </ViewMotion>
    </div>
  );
}
