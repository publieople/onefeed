import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Bell, Clock, Brain, FileCode, Plus, Play, Pause, Square, Trash2, Pencil, Sparkles, Check, Download, History } from "lucide-react";
import { getJSON, postJSON, putJSON } from "../api";
import type { OutletCtx } from "../App";
import { useAgentActions } from "../agent/AgentProvider";
import { platform } from "../platform";
import { AnimatePresence, motion } from "framer-motion";
import AnimatedDisclosure from "../components/ui/AnimatedDisclosure";
import AnimatedDetails from "../components/ui/AnimatedDetails";
import { confirmDialog } from "../components/ui/Confirm";
import { DUR, EASE } from "../motion/tokens";

type Spec={title:string;terms:string[];platforms:string[];source_ids:string[];interval_min:number;lookback_hours:number;refresh_rss:boolean;notify:boolean;ai_digest:boolean;enabled:boolean};
type Task=Spec & {id:string;state:string;next_due:number;last_attempt:number;last_success:number;active_run:string;manual_pending:boolean;error:string};
type Entry={id:string;title:string;source:string;platform:string;excerpt:string;published_at:number;url?:string};
type AISummary={status?:string;headline?:string;points?:{text:string;sources:number[]}[]};
type Run={ai_summary?:AISummary;id:string;state:string;count:number;started_at:number;finished_at:number;error:string;entries:Entry[]};
type Notification={ai_summary?:AISummary;id:string;task_id:string;title:string;count:number;created_at:number;read_at:number;entries:Entry[]};
type Note={id:string;text:string;updated_at:number};
type Source={id:string;title:string;group_name:string;enabled:boolean};
type Draft={id:string;plugin_id:string;title:string;homepage:string;created_at:number;files?:Record<string,string>};
const fresh=():Spec=>({title:"",terms:[],platforms:[],source_ids:[],interval_min:60,lookback_hours:24,refresh_rss:false,notify:true,ai_digest:false,enabled:true});
const inp="of-field w-full min-w-0 py-2 text-sm";
const btn="of-button";
const primary="of-primary";
const when=(t:number)=>t?new Date(t*1000).toLocaleString():"尚未检查";
const states:Record<string,string>={idle:"待检查",running:"检查中",done:"有新动态",no_updates:"无新动态",partial:"部分成功",error:"检查失败",cancelled:"已取消",interrupted:"运行中断"};
const tabs=[{id:"tasks",name:"关注任务",Icon:Clock},{id:"inbox",name:"收件箱",Icon:Bell},{id:"memory",name:"记忆",Icon:Brain},{id:"drafts",name:"插件草稿",Icon:FileCode}];

function Entries({entries}:{entries:Entry[]}) {
 return <div className="mt-2 grid gap-2">{entries.map(e=><article key={e.id} className="block rounded-xl border border-line bg-paper p-3 hover:bg-wash">
  <div className="flex flex-wrap justify-between gap-2"><Link to={"/item/"+encodeURIComponent(e.id)} className="text-sm font-medium text-ink hover:underline">{e.title}</Link>{e.url&&/^https?:\/\//i.test(e.url)&&<a href={e.url} target="_blank" rel="noreferrer" className="text-xs text-muted hover:underline">原网页</a>}</div><div className="mt-1 text-xs text-muted">{platform(e.platform).label} · {e.source}</div>
  {e.excerpt&&<p className="mt-1 line-clamp-2 text-xs leading-relaxed text-muted">{e.excerpt}</p>}
 </article>)}</div>;
}
function AISummaryCard({summary,entries}:{summary?:AISummary;entries:Entry[]}) {
 if(!summary?.status)return null;
 if(summary.status!=="ok")return <p className="mt-2 text-xs text-muted">{summary.status==="demo"?"离线演示不调用模型，已保留本地简报。":summary.status==="no_model"?"未配置模型，已保留本地简报。":summary.status==="error"?"AI 简报未完成，已保留本地简报。":""}</p>;
 return <div className="mt-3 rounded-xl border border-line bg-wash/40 p-3 text-sm text-ink"><p className="mb-1 flex items-center gap-1.5 text-xs font-medium text-muted"><Sparkles size={13}/> AI 精炼（基于本次匹配内容）</p><p className="font-medium">{summary.headline}</p>{summary.points?.map((point,i)=><p key={i} className="mt-2 text-xs text-muted">{point.text} {point.sources.map(index=>entries[index-1]&&<Link className="underline" key={index} to={"/item/"+encodeURIComponent(entries[index-1].id)}>[{index}]</Link>)}</p>)}</div>;
}
export default function WorkbenchPage({ctx,view,embedded=false}:{ctx:OutletCtx;view?:"tasks"|"inbox"|"memory"|"drafts";embedded?:boolean}) {
 const [params,setParams]=useSearchParams();const tab=view||params.get("tab")||"tasks";
 const [tasks,setTasks]=useState<Task[]>([]); const [loaded,setLoaded]=useState<Record<string,boolean>>({}); const [sources,setSources]=useState<Source[]>([]);
 const [inbox,setInbox]=useState<{unread:number;notifications:Notification[]}>({unread:0,notifications:[]});
 const [memory,setMemory]=useState<{enabled:boolean;notes:Note[]}>({enabled:true,notes:[]});
 const [drafts,setDrafts]=useState<Draft[]>([]);
 const [notice,setNotice]=useState(""); const [busy,setBusy]=useState(""); const [spec,setSpec]=useState<Spec>(fresh);
 const [terms,setTerms]=useState("");const [form,setForm]=useState(false);const [edit,setEdit]=useState("");
 const [history,setHistory]=useState<{id:string;runs:Run[]}|null>(null);
 const [note,setNote]=useState("");const [noteId,setNoteId]=useState("");
 const [plugin,setPlugin]=useState({title:"",homepage:"",plugin_id:""});const [selectedDraft,setSelectedDraft]=useState<Draft|null>(null);
 const [validation,setValidation]=useState("");
 const agent=useAgentActions();
 const load=async()=>{
  if(!view||view==="tasks"||view==="inbox"){
   const [t,n,s]=await Promise.all([getJSON<{tasks:Task[]}>("/api/watch/tasks"),getJSON<typeof inbox>("/api/watch/notifications"),getJSON<{sources:Source[]}>("/api/rss/sources?metadata_only=true")]);setTasks(t.tasks);setInbox(n);setSources(s.sources);setLoaded(prev=>({...prev,tasks:true,inbox:true}));
  }
  if(!view||view==="memory"){setMemory(await getJSON<typeof memory>("/api/agent/memory"));setLoaded(prev=>({...prev,memory:true}));}
  if(!view||view==="drafts"){setDrafts((await getJSON<{drafts:Draft[]}>("/api/plugin-drafts")).drafts);setLoaded(prev=>({...prev,drafts:true}));}
 };
 useEffect(()=>{void load().catch(e=>{setNotice(String(e));setLoaded(prev=>({...prev,[tab]:true}));});const timer=window.setInterval(()=>void load().catch(()=>{}),4000);
 const refresh=()=>void load().catch(()=>{});window.addEventListener("onefeed:workbench-updated",refresh);
 return()=>{clearInterval(timer);window.removeEventListener("onefeed:workbench-updated",refresh);};},[view]);
 const run=async(key:string,fn:()=>Promise<void>)=>{setBusy(key);setNotice("");try{await fn();await load();window.dispatchEvent(new CustomEvent("onefeed:watch-notifications"));}catch(e){setNotice(e instanceof Error?e.message:String(e));}finally{setBusy("");}};
 const del=async(path:string)=>{const result=await fetch(path,{method:"DELETE"});if(!result.ok){let message="删除失败";try{const x=await result.json();message=x.error?.message||x.detail?.message||message;}catch{}throw Error(message);}};
 const taskSubmit=(e:FormEvent)=>{e.preventDefault();void run("task-form",async()=>{const payload={...spec,terms:terms.split(/[,，、\n]/).map(x=>x.trim()).filter(Boolean),confirm:true};
 if(edit)await putJSON("/api/watch/tasks/"+edit,payload);else await postJSON("/api/watch/tasks",payload);
 setForm(false);setEdit("");setNotice(edit?"任务已更新":"任务已创建。仅在 OneFeed 运行期间检查。");});};
 const control=(task:Task,operation:string)=>void run(task.id,async()=>{await postJSON("/api/watch/tasks/"+task.id+"/control",{operation,confirm:true});setNotice(operation==="run"?"已安排立即检查":operation==="cancel"?"已请求取消":"任务状态已更新");});
 const platformIds=[...new Set([...(ctx.health?.plugin_ids||[]),...(ctx.health?.platforms||[]).map(x=>x.platform)])].filter(p=>p!=="rss");
 const toggle=(array:string[],v:string)=>array.includes(v)?array.filter(x=>x!==v):[...array,v];
 const scope=(t:Task)=>[...t.platforms.map(p=>platform(p).label),...t.source_ids.map(id=>sources.find(s=>s.id===id)?.title||"已删除的订阅")].join("、")||"所有本地缓存";
 return <div className={embedded?"w-full min-w-0":"mx-auto w-full max-w-5xl min-w-0 p-4 pb-24 md:p-8"}>
 {!embedded&&<>
 <header className="mb-5 flex flex-wrap items-start justify-between gap-3">
  <div><div className="mb-2 flex items-center gap-2 text-xs text-muted"><Sparkles size={15}/> 信息 Agent</div><h1 className="text-2xl font-semibold text-ink">信息工作台</h1><p className="mt-2 text-sm text-muted">持续关注重要更新、接收本地简报、管理记忆与插件开发草稿。</p></div>
  <button className={primary} onClick={()=>agent.openWith("帮我创建一个定时关注任务：") }><Sparkles size={14}/> 让 Agent 帮我关注</button>
 </header>
 {ctx.health?.demo&&<div className="mb-4 rounded-xl border border-line bg-wash/40 p-3 text-xs text-muted">离线演示：任务检查和订阅刷新使用样例数据，不访问网络。</div>}
 <nav aria-label="工作台模块" className="mb-5 grid grid-cols-2 gap-2 rounded-2xl border border-line bg-wash/30 p-1.5 sm:flex">
  {tabs.map(({id,name,Icon})=><button key={id} onClick={()=>setParams({tab:id})} className={"flex items-center justify-center gap-2 rounded-xl px-3 py-2 text-sm "+(tab===id?"bg-paper font-medium text-ink shadow-sm":"text-muted hover:text-ink")}><Icon size={16}/>{name}{id==="inbox"&&inbox.unread>0&&<span className="rounded-full bg-solid px-1.5 text-xs text-solid-fg">{inbox.unread}</span>}</button>)}
 </nav>
 </>}
 <AnimatedDisclosure open={Boolean(notice)}><div role="status" className="mb-4 rounded-xl border border-line bg-paper p-3 text-sm text-ink">{notice}</div></AnimatedDisclosure>
 {!loaded[tab]&&<div role="status" aria-busy="true" className="of-panel mb-3 min-h-20 animate-pulse p-4 text-xs text-muted">正在读取…</div>}
 {tab==="tasks"&&<>
  <div className="mb-3 flex items-center justify-between"><div><h2 className="font-semibold text-ink">持续关注</h2><p className="text-xs text-muted">{tasks.filter(t=>t.enabled).length} 项启用 · 不依赖 AI 模型</p></div><button className={primary} onClick={()=>{setSpec(fresh());setTerms("");setEdit("");setForm(true);}}><Plus size={15}/> 新建任务</button></div>
  <AnimatedDisclosure open={form}><form className="mb-5 grid gap-3 of-panel p-4" onSubmit={taskSubmit}>
   <h3 className="font-medium text-ink">{edit?"编辑关注任务":"新建关注任务"}</h3>
   <label className="grid gap-1 text-xs text-muted">任务名称<input required className={inp} value={spec.title} onChange={e=>setSpec({...spec,title:e.target.value})} placeholder="例如 AI 开源新项目"/></label>
   <label className="grid gap-1 text-xs text-muted">关键词（逗号分隔，任一命中）<input className={inp} value={terms} onChange={e=>setTerms(e.target.value)} placeholder="RSS, AI, 开源"/></label>
   <div className="grid gap-3 sm:grid-cols-2">
    <label className="grid gap-1 text-xs text-muted">检查频率（分钟，至少 15）<input className={inp} type="number" min={15} max={10080} required value={spec.interval_min} onChange={e=>setSpec({...spec,interval_min:Number(e.target.value)})}/></label>
    <label className="grid gap-1 text-xs text-muted">查看最近时段<select className={inp} value={spec.lookback_hours} onChange={e=>setSpec({...spec,lookback_hours:Number(e.target.value)})}><option value={6}>6 小时</option><option value={24}>24 小时</option><option value={72}>3 天</option><option value={168}>7 天</option></select></label>
   </div>
   <fieldset className="rounded-xl border border-line p-3"><legend className="px-2 text-xs text-muted">信息来源（不选则为全部本地缓存）</legend>
    <div className="flex flex-wrap gap-3">{platformIds.map(p=><label className="flex items-center gap-1.5 text-xs text-muted" key={p}><input type="checkbox" checked={spec.platforms.includes(p)} onChange={()=>setSpec({...spec,platforms:toggle(spec.platforms,p)})}/>{platform(p).label}</label>)}</div>
    <div className="mt-2 grid gap-2 sm:grid-cols-2">{sources.map(s=><label className="flex items-center gap-2 text-xs text-muted" key={s.id}><input type="checkbox" checked={spec.source_ids.includes(s.id)} onChange={()=>setSpec({...spec,source_ids:toggle(spec.source_ids,s.id)})}/><span className="min-w-0 truncate">{s.group_name?s.group_name+" / ":""}{s.title}</span>{!s.enabled&&<span>停用</span>}</label>)}</div>
    {!platformIds.length&&!sources.length&&<p className="text-xs text-muted">没有已配置来源，仍可检查本地缓存。</p>}
   </fieldset>
   <label className="flex items-start gap-2 text-sm text-muted"><input type="checkbox" checked={spec.refresh_rss} onChange={e=>setSpec({...spec,refresh_rss:e.target.checked})}/> 检查时主动刷新我明确选择的 RSS（默认只读本地缓存；不刷新社交平台，不添加来源）</label>
   <AnimatedDisclosure open={spec.refresh_rss}><p className="ml-5 text-xs text-muted">已选择 {spec.source_ids.length} 个 RSS。仅访问这些已配置地址；按订阅原授权和限流规则进行。</p></AnimatedDisclosure>
   <label className="flex items-start gap-2 text-sm text-muted"><input type="checkbox" checked={spec.ai_digest} onChange={e=>setSpec({...spec,ai_digest:e.target.checked})}/> 使用已配置 AI 模型精炼新动态（发送脱敏标题和摘要，可能消耗额度；默认关闭，失败仍保留本地简报）</label>
   <label className="flex gap-2 text-sm text-muted"><input type="checkbox" checked={spec.notify} onChange={e=>setSpec({...spec,notify:e.target.checked})}/> 有新动态时发送站内通知（不会发邮件、微信或其他外部消息）</label>
   <label className="flex gap-2 text-sm text-muted"><input type="checkbox" checked={spec.enabled} onChange={e=>setSpec({...spec,enabled:e.target.checked})}/> 启用定时检查</label>
   <div className="flex gap-2"><button className={primary} disabled={!!busy}>{edit?"保存任务":"确认创建任务"}</button><button type="button" className={btn} onClick={()=>setForm(false)}>取消</button></div>
  </form></AnimatedDisclosure>
  {loaded.tasks&&!tasks.length&&!form&&<div className="rounded-2xl border border-dashed border-line p-8 text-center text-sm text-muted"><Clock className="mx-auto mb-3"/>还没有关注任务。你可以手动创建，也可以让 Agent 提出任务并确认。</div>}
  <div className="relative grid gap-3"><AnimatePresence initial={false} mode="popLayout">{tasks.map(t=><motion.section layout="position" initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}} transition={{duration:DUR.base,ease:EASE}} key={t.id} className="min-w-0 of-panel p-4">
    <div className="flex flex-wrap items-start justify-between gap-2"><div className="min-w-0"><h3 className="break-words font-medium text-ink">{t.title}</h3><p className="mt-1 text-xs text-muted">{t.terms.join("、")||"所有匹配内容"} · {scope(t)}</p><p className="mt-1 text-xs text-muted">每 {t.interval_min} 分钟 · {t.refresh_rss?"刷新指定 RSS":"仅缓存"} · {t.notify?"站内通知":"静默简报"} · {t.ai_digest?"AI 精炼":"不调用模型"}</p></div><span className="rounded-full bg-wash px-2.5 py-1 text-xs text-muted">{t.enabled?(states[t.state]||t.state):"已暂停"}</span></div>
    <div className="mt-2 grid gap-1 text-xs text-muted sm:grid-cols-2"><span>上次检查：{when(t.last_attempt)}</span><span>下次检查：{t.enabled?when(t.next_due):"暂停"}</span></div>
    <AnimatedDisclosure open={Boolean(t.error)}><p className="mt-2 text-xs text-orange-600">{t.error}</p></AnimatedDisclosure>
    <div className="mt-3 flex flex-wrap gap-1.5">
      {t.active_run?<button className={btn} disabled={!!busy} onClick={()=>control(t,"cancel")}><Square size={13}/> 取消本轮</button>:<button className={btn} disabled={!!busy||t.manual_pending} onClick={()=>control(t,"run")}><Play size={13}/> {t.manual_pending?"等待检查":"立即检查"}</button>}
      <button className={btn} disabled={!!busy} onClick={()=>control(t,t.enabled?"pause":"resume")}>{t.enabled?<><Pause size={13}/> 暂停</>:<><Play size={13}/> 恢复</>}</button>
      <button className={btn} onClick={()=>void run("history",async()=>{const r=await getJSON<{runs:Run[]}>("/api/watch/tasks/"+t.id+"/runs");setHistory(history?.id===t.id?null:{id:t.id,runs:r.runs});})}><History size={13}/> 检查记录</button>
      <button className={btn} onClick={()=>agent.openWith("总结关注任务 "+t.title+"（task_id "+t.id+"）最近的简报并列出处")}><Sparkles size={13}/> 问 Agent</button>
      <button className={btn} disabled={!!t.active_run||!!busy} onClick={()=>{setEdit(t.id);setSpec({title:t.title,terms:t.terms,platforms:t.platforms,source_ids:t.source_ids,interval_min:t.interval_min,lookback_hours:t.lookback_hours,refresh_rss:t.refresh_rss,notify:t.notify,ai_digest:t.ai_digest,enabled:t.enabled});setTerms(t.terms.join("、"));setForm(true);window.scrollTo({top:0,behavior:window.matchMedia("(prefers-reduced-motion: reduce)").matches?"instant":"smooth"});}}><Pencil size={13}/> 编辑</button>
      <button className={btn} disabled={!!t.active_run||!!busy} onClick={async()=>{if(await confirmDialog({title:"删除这项任务？",body:"会删除该任务及其本地通知和记录。",confirmText:"删除",tone:"danger"}))void run(t.id,()=>del("/api/watch/tasks/"+t.id));}}><Trash2 size={13}/> 删除</button>
    </div>
    <AnimatedDisclosure open={history?.id===t.id}>{history?.id===t.id&&<div className="mt-3 space-y-2 border-t border-line pt-3">{history.runs.length===0&&<p className="text-xs text-muted">还没有检查记录</p>}{history.runs.map(r=><AnimatedDetails key={r.id} className="rounded-xl border border-line p-3" title={<>{when(r.started_at)} · {states[r.state]||r.state} · {r.count} 条</>}>{r.error&&<p className="mt-2 text-xs text-muted">{r.error}</p>}<AISummaryCard summary={r.ai_summary} entries={r.entries}/><Entries entries={r.entries}/></AnimatedDetails>)}</div>}</AnimatedDisclosure>
  </motion.section>)}</AnimatePresence></div>
 </>}
 {tab==="inbox"&&<>
  <div className="mb-3 flex items-center justify-between"><h2 className="font-semibold text-ink">站内通知 · {inbox.unread} 未读</h2><button className={btn} disabled={!inbox.unread||!!busy} onClick={()=>void run("read",async()=>{await postJSON("/api/watch/notifications/read",{});})}><Check size={14}/> 全部已读</button></div>
  {loaded.inbox&&!inbox.notifications.length&&<div className="rounded-2xl border border-dashed border-line p-8 text-center text-sm text-muted">关注任务发现新动态时会出现在这里。</div>}
  <div className="relative grid gap-3"><AnimatePresence initial={false} mode="popLayout">{inbox.notifications.map(n=><motion.section layout="position" initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}} transition={{duration:DUR.base,ease:EASE}} key={n.id} className="of-panel p-4">
   <div className="flex flex-wrap items-start justify-between gap-2"><div><h3 className="font-medium text-ink">{!n.read_at&&<span className="mr-2 inline-block h-2 w-2 rounded-full bg-orange-500"/>}{n.title} · {n.count} 条新动态</h3><p className="mt-1 text-xs text-muted">{when(n.created_at)} · 关键词匹配，本地简报</p></div>
   <div className="flex gap-2">{!n.read_at&&<button className={btn} onClick={()=>void run(n.id,async()=>{await postJSON("/api/watch/notifications/read",{id:n.id});})}>标为已读</button>}<button className={btn} onClick={()=>agent.openWith("整理任务 "+n.title+"（task_id "+n.task_id+"）最新简报，附出处")}><Sparkles size={14}/> AI 整理</button></div></div>
   <AISummaryCard summary={n.ai_summary} entries={n.entries}/><Entries entries={n.entries}/>{n.count>n.entries.length&&<p className="mt-2 text-xs text-muted">展示前 {n.entries.length} 条高相关内容</p>}
  </motion.section>)}</AnimatePresence></div>
 </>}
 {tab==="memory"&&<>
  <div className="mb-4 of-panel p-4"><div className="flex flex-wrap justify-between gap-2"><div><h2 className="font-semibold text-ink">用户记忆</h2><p className="mt-1 text-xs text-muted">只有你明确保存的信息会作为 Agent 上下文；删除后不再注入。记忆不能授予额外权限。</p></div>
  <label className="flex items-center gap-2 text-sm text-ink"><input type="checkbox" checked={memory.enabled} disabled={!!busy} onChange={e=>void run("memory",async()=>{await putJSON("/api/agent/memory/settings",{enabled:e.target.checked});})}/> 开启记忆</label></div>
  <form className="mt-4 grid gap-2" onSubmit={e=>{e.preventDefault();void run("note",async()=>{if(noteId)await putJSON("/api/agent/memory/"+noteId,{text:note,confirm:true});else await postJSON("/api/agent/memory",{text:note,confirm:true});setNote("");setNoteId("");});}}>
    <label className="grid gap-1 text-xs text-muted">记忆内容（1–600 字，不含凭据或私人地址）<textarea className={inp} value={note} maxLength={600} rows={3} required placeholder="例如：偏好看开源项目的发布公告，不要推荐纯广告内容" onChange={e=>setNote(e.target.value)}/></label>
    <div className="flex gap-2"><button className={primary} disabled={!!busy||!note.trim()}>{noteId?"保存修改":"添加记忆"}</button>{noteId&&<button type="button" className={btn} onClick={()=>{setNote("");setNoteId("");}}>取消</button>}</div>
  </form></div>
  <div className="relative grid gap-2"><AnimatePresence initial={false} mode="popLayout">{memory.notes.map(n=><motion.div layout="position" initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}} transition={{duration:DUR.fast,ease:EASE}} key={n.id} className="flex flex-wrap justify-between gap-2 rounded-2xl border border-line p-3"><p className="min-w-0 flex-1 whitespace-pre-wrap break-words text-sm text-ink">{n.text}</p><div className="flex gap-1.5"><button className={btn} onClick={()=>{setNote(n.text);setNoteId(n.id);}}><Pencil size={14}/> 编辑</button><button className={btn} onClick={async()=>{if(await confirmDialog({title:"删除这条记忆？",confirmText:"删除",tone:"danger"}))void run(n.id,()=>del("/api/agent/memory/"+n.id));}}><Trash2 size={14}/> 删除</button></div></motion.div>)}</AnimatePresence></div>
 </>}
 {tab==="drafts"&&<>
  <form className="mb-5 grid gap-3 of-panel p-4" onSubmit={e=>{e.preventDefault();void run("draft",async()=>{const d=await postJSON<Draft>("/api/plugin-drafts",{...plugin,confirm:true});setSelectedDraft(d);setValidation("");setPlugin({title:"",homepage:"",plugin_id:""});});}}>
   <h2 className="font-semibold text-ink">插件开发助手</h2><p className="text-xs text-muted">为没有 RSS 的公开网站生成离线、无权限的清单与 RawItem 测试草稿，供开发者审核。不会执行 JS、安装插件或真实采集。</p>
   <label className="grid gap-1 text-xs text-muted">插件名称<input required className={inp} value={plugin.title} onChange={e=>setPlugin({...plugin,title:e.target.value})}/></label>
   <label className="grid gap-1 text-xs text-muted">公开网站主页<input required className={inp} type="url" value={plugin.homepage} onChange={e=>setPlugin({...plugin,homepage:e.target.value})} placeholder="https://example.org/"/></label>
   <label className="grid gap-1 text-xs text-muted">英文 ID（可选）<input className={inp} value={plugin.plugin_id} onChange={e=>setPlugin({...plugin,plugin_id:e.target.value})}/></label>
   <div className="flex flex-wrap gap-2"><button className={primary} disabled={!!busy}><Plus size={14}/> 生成离线草稿</button><button className={btn} type="button" onClick={()=>agent.openWith("帮我寻找这个公开网站的 RSS 或 RSSHub 路由；如没有，提出一个离线插件草稿："+plugin.homepage)}><Sparkles size={14}/> 交给 Agent 调研</button></div>
  </form>
  <div className="relative grid gap-2"><AnimatePresence initial={false} mode="popLayout">{drafts.map(d=><motion.div layout="position" initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}} transition={{duration:DUR.fast,ease:EASE}} key={d.id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line p-3"><div className="min-w-0"><p className="font-medium text-ink">{d.title}</p><p className="break-all text-xs text-muted">{d.plugin_id} · {d.homepage}</p></div><div className="flex flex-wrap gap-1.5"><button className={btn} onClick={()=>void run(d.id,async()=>{setSelectedDraft(await getJSON<Draft>("/api/plugin-drafts/"+d.id));setValidation("");})}>查看草稿</button><a className={btn} href={"/api/plugin-drafts/"+d.id+"/download"}><Download size={14}/> ZIP</a><button className={btn} onClick={async()=>{if(await confirmDialog({title:"删除本地草稿？",confirmText:"删除",tone:"danger"}))void run(d.id,async()=>{await del("/api/plugin-drafts/"+d.id);if(selectedDraft?.id===d.id)setSelectedDraft(null);});}}><Trash2 size={14}/> 删除</button></div></motion.div>)}</AnimatePresence></div>
  <AnimatedDisclosure open={Boolean(selectedDraft)}>{selectedDraft&&<section className="mt-4 of-panel p-4"><div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold text-ink">{selectedDraft.title} · 源文件</h3><div className="flex gap-2"><button className={btn} onClick={()=>void run("verify",async()=>{const r=await postJSON<{note:string;manifest:string;raw_item:string}>("/api/plugin-drafts/"+selectedDraft.id+"/verify");setValidation(r.manifest+"；"+r.raw_item+"；"+r.note);})}>静态验证</button><a className={btn} href={"/api/plugin-drafts/"+selectedDraft.id+"/download"}>下载 ZIP</a><button className={btn} onClick={()=>setSelectedDraft(null)}>收起</button></div></div>
  {validation&&<p role="status" className="mt-2 rounded-lg bg-wash p-2 text-xs text-muted">{validation}</p>}
  {Object.entries(selectedDraft.files||{}).map(([name,code])=><AnimatedDetails key={name} className="mt-2 rounded-lg border border-line p-2" title={name}><pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap break-words text-xs text-ink">{code}</pre></AnimatedDetails>)}</section>}</AnimatedDisclosure>
 </>}
 </div>;
}
