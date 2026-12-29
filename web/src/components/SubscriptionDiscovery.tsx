import { useEffect, useState } from "react";
import AnimatedDisclosure from "./ui/AnimatedDisclosure";
import { Search, Sparkles, Settings, Rss, ExternalLink, Check } from "lucide-react";
import { getJSON, postJSON, putJSON } from "../api";
import { Link } from "react-router-dom";
import { useAgentActions } from "../agent/AgentProvider";

type Config={ web_search_url:string;web_search_private:boolean;rsshub_url:string;rsshub_private:boolean };
type Candidate={id:string;title:string;url:string;count:number;kind:string;demo?:boolean;evidence:Record<string,string>};
type Route={id:string;platform:string;name:string;template:string;derived_path:string|null;parameters:Record<string,string>;require_config:boolean};
type Result={title:string;url:string;snippet:string};
const input="of-field w-full py-2 text-sm";
const btn="of-button";
const primary="of-primary";

export default function SubscriptionDiscovery({onAdded,mode="full",onAsk}:{onAdded:()=>void;mode?:"full"|"search"|"config";onAsk?:(text:string)=>void}) {
 const [query,setQuery]=useState(""); const [busy,setBusy]=useState(""); const [message,setMessage]=useState("");
 const [candidates,setCandidates]=useState<Candidate[]>([]); const [routes,setRoutes]=useState<Route[]>([]);
 const [results,setResults]=useState<Result[]>([]); const [provider,setProvider]=useState(""); const [catalogVersion,setCatalogVersion]=useState(""); const [lookup,setLookup]=useState({query:"",url:""});
 const [config,setConfig]=useState<Config>({web_search_url:"",web_search_private:false,rsshub_url:"https://rsshub.app",rsshub_private:false});
 const [openConfig,setOpenConfig]=useState(false); const [added,setAdded]=useState<string[]>([]);
 const agent=useAgentActions();
 useEffect(()=>{void getJSON<Config>("/api/rss/discovery/settings").then(setConfig).catch(()=>{});},[]);
 const execute=async(key:string,fn:()=>Promise<void>)=>{setBusy(key);setMessage("");try{await fn();}catch(e){setMessage(e instanceof Error?e.message:String(e));}finally{setBusy("");}};
 const isUrl=(text:string)=>/^https?:\/\//i.test(text.trim());
 const lookupRoutes=async(params:{query:string;url:string})=>{
    const r=await postJSON<{routes:Route[];version:string}>("/api/rss/discovery/routes",params);setRoutes(r.routes);setLookup(params);setCatalogVersion(r.version);
 };
 const discover=async(url:string)=>{
   const r=await postJSON<{candidates:Candidate[];error?:string}>("/api/rss/discover",{url});setCandidates(r.candidates);
   if(!r.candidates.length){setMessage(r.error||"没有找到原生 Feed，继续寻找 RSSHub 路由");await lookupRoutes({query:"",url});}
 };
 const run=()=>void execute("find",async()=>{
   setCandidates([]);setResults([]);setRoutes([]);setAdded([]);setProvider("");setCatalogVersion("");
   const q=query.trim();if(isUrl(q)){
     try{await discover(q);}catch(e){setMessage(String(e));await lookupRoutes({query:"",url:q});}return;
   }
   try{await lookupRoutes({query:q,url:""});}catch(e){setMessage(String(e));}
   try{const r=await postJSON<{results:Result[];provider:string}>("/api/rss/discovery/search",{query:q});setResults(r.results);setProvider(r.provider);}
   catch(e){setMessage(e instanceof Error?e.message:String(e));}
 });
 return <section className="of-panel mb-6 p-4 sm:p-5">
   <div className="flex flex-wrap items-center justify-between gap-2">
      <div><h2 className="flex items-center gap-2 font-semibold text-ink">{mode==="config"?<Settings size={17}/>:<Search size={17}/>} {mode==="config"?"搜索与 RSSHub":"发现来源"}</h2><p className="mt-1 text-xs text-muted">{mode==="config"?"配置 Agent 联网搜索服务和 RSSHub 实例，默认不使用未授权的私网服务。":"输入公开网站、平台或博主名称，查找原生 Feed 和官方 RSSHub 路由。"}</p></div>
      {mode==="search"?<Link to="/settings?section=sources&view=connections" className={btn}><Settings size={14}/> 搜索与 RSSHub 设置</Link>:mode==="full"?<button className={btn} onClick={()=>setOpenConfig(!openConfig)}><Settings size={14}/> 搜索与 RSSHub 设置</button>:null}
   </div>
   <AnimatedDisclosure open={mode==="config"||mode==="full"&&openConfig}><div className="mt-4 grid gap-3 rounded-xl border border-line bg-wash/30 p-3">
     <label className="grid gap-1 text-xs text-muted">SearXNG 搜索服务地址（可选，需开启 JSON）<input className={input} value={config.web_search_url} placeholder="https://searx.example.com/search" onChange={e=>setConfig({...config,web_search_url:e.target.value,web_search_private:false})}/></label>
     <label className="flex gap-2 text-xs text-muted"><input type="checkbox" checked={config.web_search_private} onChange={e=>setConfig({...config,web_search_private:e.target.checked})}/> 我确认信任此私网搜索服务；仅向配置的地址发送公开搜索词。</label>
     <label className="grid gap-1 text-xs text-muted">RSSHub 实例<input className={input} value={config.rsshub_url} onChange={e=>setConfig({...config,rsshub_url:e.target.value,rsshub_private:false})}/></label>
     <label className="flex gap-2 text-xs text-muted"><input type="checkbox" checked={config.rsshub_private} onChange={e=>setConfig({...config,rsshub_private:e.target.checked})}/> 我信任此自建实例，可验证官方路由（不允许跳转到其他私网）。</label>
     <div className="flex gap-2"><button className={primary} disabled={!!busy} onClick={()=>void execute("config",async()=>{setConfig(await putJSON<Config>("/api/rss/discovery/settings",config));setMessage("设置已保存");setOpenConfig(false);})}>保存设置</button><a className={btn} href="https://docs.searxng.org/dev/search_api" target="_blank" rel="noreferrer">搜索接口文档 <ExternalLink size={12}/></a></div>
   </div></AnimatedDisclosure>
   {mode!=="config"&&<><form className="mt-4 flex flex-wrap gap-2" onSubmit={e=>{e.preventDefault();run();}}>
     <input aria-label="公开网站或博主" className={input+" flex-1 min-w-[180px]"} value={query} onChange={e=>setQuery(e.target.value)} placeholder="例如 https://space.bilibili.com/… 或 GitHub"/>
     <button className={primary} type="submit" disabled={!!busy||!query.trim()}><Search size={14}/> {busy==="find"?"正在查找…":"查找订阅"}</button>
     <button className={btn} type="button" disabled={!query.trim()} onClick={()=>{const prompt="帮我查找并验证这个公开来源的订阅："+query.trim()+"。优先原生 RSS，其次官方 RSSHub 路由。";if(onAsk)onAsk(prompt);else agent.openWith(prompt);}}><Sparkles size={14}/> 交给 Agent</button>
   </form>

   <AnimatedDisclosure open={busy==="find"}><div role="status" aria-busy="true" className="mt-3 min-h-16 rounded-group bg-wash/60 p-3 text-sm text-muted">正在验证公开来源…</div></AnimatedDisclosure>
   <AnimatedDisclosure open={Boolean(candidates.length)}>{candidates.map(c=><div key={c.id} className="of-view-enter mt-3 flex flex-wrap justify-between gap-3 rounded-xl border border-line p-3">
       <div className="min-w-0 flex-1"><div className="flex items-center gap-2 font-medium text-ink"><Rss size={16} className="text-orange-500"/>{c.title}</div>
       <p className="mt-1 text-xs text-muted">{c.demo?"离线模拟":"已验证"} {c.count} 条 · {c.kind==="rsshub"?"官方 RSSHub 路由":"原生 Feed"}</p>
       <a className="mt-1 block break-all text-xs text-muted hover:underline" href={c.url} target="_blank" rel="noreferrer">{c.url}</a></div>
       <button className={btn} disabled={!!busy||added.includes(c.id)} onClick={()=>void execute(c.id,async()=>{const r=await postJSON<{duplicate:boolean}>("/api/rss/discovery/add",{candidate_id:c.id,confirm:true});setAdded([...added,c.id]);setMessage(r.duplicate?"已存在相同订阅":"已添加订阅；不会自动刷新");onAdded();})}>{added.includes(c.id)?<><Check size={14}/> 已添加</>:"确认订阅"}</button>
   </div>)}</AnimatedDisclosure>
   <AnimatedDisclosure open={Boolean(results.length)}><div className="mt-4"><h3 className="text-xs font-medium text-muted">网页搜索结果 {provider==="offline-demo"?"· 离线模拟":""}</h3>{results.map(r=><div key={r.url} className="of-view-enter mt-2 flex items-start justify-between gap-2 rounded-xl border border-line p-2.5"><div className="min-w-0 flex-1"><a href={r.url} target="_blank" rel="noreferrer" className="block truncate text-sm text-ink hover:underline">{r.title}</a><p className="line-clamp-2 text-xs text-muted">{r.snippet}</p></div><button className={btn} disabled={!!busy} onClick={()=>void execute(r.url,()=>discover(r.url))}>发现 Feed</button></div>)}</div></AnimatedDisclosure>
   <AnimatedDisclosure open={Boolean(routes.length)}><div className="mt-4"><h3 className="text-xs font-medium text-muted">RSSHub 官方路由 {catalogVersion==="offline-demo"?"· 离线目录样例":""} · <a href="https://docs.rsshub.app/" target="_blank" rel="noreferrer" className="underline">目录证据</a></h3>{routes.map(r=><div key={r.id} className="of-view-enter mt-2 flex flex-wrap justify-between gap-2 rounded-xl border border-line p-2.5"><div className="min-w-0 flex-1"><p className="text-sm text-ink">{r.platform} · {r.name}</p><code className="break-all text-xs text-muted">{r.derived_path||r.template}</code>{!r.derived_path&&<p className="text-xs text-muted">需要公开主页或参数：{Object.keys(r.parameters).join("、")}</p>}{r.require_config&&<p className="text-xs text-muted">该路由需配置实例</p>}</div><button className={btn} disabled={!!busy||!r.derived_path} onClick={()=>void execute(r.id,async()=>{const x=await postJSON<{candidates:Candidate[]}>("/api/rss/discovery/verify",{...lookup,route_id:r.id});setCandidates(x.candidates);})}>验证路由</button></div>)}</div></AnimatedDisclosure>
 </>}
 <AnimatedDisclosure open={Boolean(message)}><p role="status" className="mt-3 text-xs text-muted">{message}</p></AnimatedDisclosure>
 </section>;
}
