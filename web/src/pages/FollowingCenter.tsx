import { useEffect,useState,lazy,Suspense } from "react";
import { useSearchParams } from "react-router-dom";
import { Bell, Clock, List, Users } from "lucide-react";
import type { OutletCtx } from "../App";
import { getJSON } from "../api";
import FollowingPage from "./FollowingPage";
import SectionTabs from "../components/SectionTabs";
import ViewMotion from "../components/ui/ViewMotion";
const Workbench=lazy(()=>import("./WorkbenchPage"));

export default function FollowingCenter({ctx}:{ctx:OutletCtx}) {
 const [params,setParams]=useSearchParams();
 const [unread,setUnread]=useState(0);
 const raw=params.get("tab");const tab=raw==="accounts"||raw==="tasks"||raw==="inbox"?raw:"feed";
 useEffect(()=>{document.title="关注列表 · OneFeed";const update=()=>void getJSON<{unread:number}>("/api/watch/notifications?summary=true").then(r=>setUnread(r.unread)).catch(()=>{});update();const t=window.setInterval(update,10000);window.addEventListener("onefeed:watch-notifications",update);return()=>{clearInterval(t);window.removeEventListener("onefeed:watch-notifications",update);};},[]);
 const tabs=[{id:"feed",name:"动态",icon:<List size={15}/>},{id:"accounts",name:"关注的人",icon:<Users size={15}/>},{id:"tasks",name:"主题关注",icon:<Clock size={15}/>},{id:"inbox",name:"简报",icon:<Bell size={15}/>,badge:unread}];
 return <div className="mx-auto max-w-5xl min-w-0 pb-28 pt-6">
  <header className="mb-4"><h1 className="of-page-heading">关注列表</h1><p className="of-page-caption">平台关注动态、持续关注的主题，以及新动态简报。</p></header>
  <SectionTabs tabs={tabs} value={tab} label="关注列表分类" onChange={t=>setParams(t==="feed"?{}:{tab:t})}/>
  <ViewMotion value={tab} className="mt-5 min-w-0">{tab==="feed"||tab==="accounts"?<FollowingPage ctx={ctx} embedded/>:<Suspense fallback={<p className="text-sm text-muted">正在读取…</p>}><Workbench ctx={ctx} view={tab} embedded/></Suspense>}</ViewMotion>
 </div>;
}
