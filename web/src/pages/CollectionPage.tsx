import {useEffect} from "react";
import {useSearchParams} from "react-router-dom";
import {Heart, Star, Bookmark, NotebookPen} from "lucide-react";
import type {OutletCtx} from "../App";
import SectionTabs from "../components/SectionTabs";
import ViewMotion from "../components/ui/ViewMotion";
import FavoritesList from "../components/FavoritesList";
import SavedList from "../components/SavedList";
import SummaryList from "../components/SummaryList";
import FollowingPage from "./FollowingPage";

export default function CollectionPage({ctx}:{ctx:OutletCtx}){
 const [params,setParams]=useSearchParams();
 const raw=params.get("tab");const tab=raw==="saved"||raw==="platform"||raw==="summaries"?raw:"favorites";
 useEffect(()=>{document.title="收藏 · OneFeed";},[]);
 const tabs=[{id:"favorites",name:"收藏夹",icon:<Heart size={15}/>},{id:"saved",name:"稍后再看",icon:<Star size={15}/>},{id:"platform",name:"平台收藏",icon:<Bookmark size={15}/>},{id:"summaries",name:"AI 摘要",icon:<NotebookPen size={15}/>}];
 const hints={favorites:"长期收藏的内容和你留下的备注。",saved:"先留着，等有空再阅读。",platform:"从已登录的平台同步过来的收藏。",summaries:"曾生成的 AI 内容摘要。"};
 return <div className="mx-auto max-w-5xl min-w-0 pb-28 pt-6">
  <header className="mb-4"><h1 className="of-page-heading">收藏</h1><p className="of-page-caption">把重要内容、待阅读条目和摘要放在同一个地方。</p></header>
  <SectionTabs tabs={tabs} value={tab} label="收藏分类" onChange={t=>setParams(t==="favorites"?{}:{tab:t})}/>
  <ViewMotion value={tab} className="mt-5 min-w-0">
    {tab==="platform"?<FollowingPage ctx={ctx} mode="collect" embedded/>:<section className="max-w-3xl">
      <p className="mb-3 text-sm text-muted">{hints[tab]}</p>
      <div className="of-panel min-h-20 overflow-hidden">{tab==="favorites"?<FavoritesList/>:tab==="saved"?<SavedList/>:<SummaryList/>}</div>
    </section>}
  </ViewMotion>
 </div>;
}
