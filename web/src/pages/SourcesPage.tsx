import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Rss, Plus, RefreshCw, FileUp, Download, Pencil, Trash2, Sparkles } from "lucide-react";
import { getJSON, postJSON, putJSON } from "../api";
import SubscriptionDiscovery from "../components/SubscriptionDiscovery";
import { useAgentActions } from "../agent/AgentProvider";
import type { OutletCtx } from "../App";
import { AnimatePresence, motion } from "framer-motion";
import AnimatedDisclosure from "../components/ui/AnimatedDisclosure";
import { confirmDialog } from "../components/ui/Confirm";
import { DUR, EASE } from "../motion/tokens";

type Source = { id: string; title: string; url: string; group_name: string; enabled: boolean; private_allowed: boolean; count: number; last_success: number; error: string };
type Draft = Pick<Source, "title" | "url" | "group_name" | "enabled" | "private_allowed"> & { hub: string };
type Preview = Pick<Source, "title" | "url" | "group_name"> & { existing: boolean };
const fresh = (): Draft => ({ title: "", url: "", group_name: "", enabled: true, private_allowed: false, hub: "https://rsshub.app" });
const input = "of-field w-full py-2 text-sm";
const button = "of-button";
const primary = "of-primary";
export default function SourcesPage({ ctx, embedded = false }: { ctx: OutletCtx; embedded?:boolean }) {
  const [sources, setSources] = useState<Source[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [draft, setDraft] = useState<Draft>(fresh);
  const newDraft = async()=>{let d=fresh();try{const c=await getJSON<{rsshub_url:string}>("/api/rss/discovery/settings");d={...d,hub:c.rsshub_url};}catch{}setDraft(d);setEdit(null);setForm(true);};
  const [edit, setEdit] = useState<string | null>(null);
  const [form, setForm] = useState(false);
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [opml, setOpml] = useState("");
  const [preview, setPreview] = useState<Preview[] | null>(null);
  const agent = useAgentActions();
  const load = async () => { const r = await getJSON<{sources: Source[]}>("/api/rss/sources"); setSources(r.sources); setLoaded(true); };
  useEffect(() => { void load().catch(e => {setNotice(String(e));setLoaded(true);}); const refresh=()=>void load().catch(()=>{});window.addEventListener("onefeed:rss-sources-updated",refresh);return()=>window.removeEventListener("onefeed:rss-sources-updated",refresh); }, []);
  const perform = async (key: string, task: () => Promise<void>) => {
    setBusy(key); setNotice("");
    try { await task(); await load(); ctx.bump(); } catch (e) { setNotice(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(""); }
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    void perform("form", async () => {
      if (edit) await putJSON("/api/rss/sources/" + edit, draft);
      else await postJSON("/api/rss/sources", draft);
      setNotice("订阅已保存。点击刷新读取内容，不会自动连接该地址。");
      setForm(false); setEdit(null); setDraft(fresh());
    });
  };
  const ask = (message: string) => agent.openWith(message);
  const groups = [...new Set(sources.map(s => s.group_name))];
  return <div className={embedded?"min-w-0":"mx-auto max-w-5xl p-5 pb-24 md:p-8"}>
    <header className="mb-5 flex flex-wrap items-start justify-between gap-4">
      <div>
        {!embedded&&<div className="mb-2 flex items-center gap-2 text-sm text-muted"><Rss size={16} className="text-orange-500"/> 信息源 / RSS</div>}
        {!embedded&&<h1 className="of-page-heading">订阅</h1>}
        <p className="max-w-md text-sm leading-relaxed text-muted">将网站、RSSHub 和其他阅读器的订阅接入统一信息流。</p>
      </div>
      <div className="flex flex-wrap gap-2">
        {embedded&&<Link to="/agent?view=discover" className={button}><Sparkles size={15}/> 发现来源</Link>}
        <label className={button + " cursor-pointer"}><FileUp size={15}/> 导入 OPML<input type="file" className="hidden" accept=".opml,.xml,text/xml" disabled={!!busy} onChange={event => {
          const file = event.target.files?.[0]; if (!file) return;
          void perform("opml", async () => {
            if (file.size > 2_000_000) throw new Error("OPML 文件太大");
            const content = await file.text();
            const result = await postJSON<{sources: Preview[]}>("/api/rss/opml/preview", {opml: content});
            setOpml(content); setPreview(result.sources);
          }); event.target.value = "";
        }}/></label>
        <a href="/api/rss/opml/export" className={button}><Download size={15}/> 导出 OPML</a>
        <button className={primary} onClick={() => void newDraft()}><Plus size={16}/> 添加订阅</button>
      </div>
    </header>
    {!embedded&&<><section className="mb-6 rounded-2xl border border-line bg-wash/40 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div><div className="flex items-center gap-2 font-medium text-ink"><Sparkles size={16}/> Agent 阅读助手</div><p className="mt-1 text-xs text-muted">直接检索、对比和总结订阅中的文章，也能与平台插件一起检索。</p></div>
        <div className="flex flex-wrap gap-2">
          <button className={button} onClick={() => ask("列出我的 RSS 订阅、分组和更新状态")}>订阅概况</button>
          <button className={button} onClick={() => ask("整理最近一周 RSS 订阅的要点，附原始条目出处")}>本周简报</button>
          <Link className={button} to="/?p=rss">查看全部 RSS</Link>
        </div>
      </div>
    </section>
    <SubscriptionDiscovery onAdded={()=>{void load();ctx.bump();}}/></>}
    <AnimatedDisclosure open={Boolean(notice)}><p role="status" className="mb-4 rounded-xl border border-line p-3 text-sm text-ink">{notice}</p></AnimatedDisclosure>
    <AnimatedDisclosure open={preview !== null}>{preview !== null && <section className="of-panel mb-6 p-4">
      <h2 className="font-semibold text-ink">导入预览 · {preview.filter(s=>!s.existing).length} 个新订阅</h2>
      <p className="my-2 text-xs text-muted">保留分组，跳过重复地址。导入不会自动联网刷新；OPML 可能包含私人订阅地址。</p>
      <div className="max-h-64 overflow-auto">{preview.map((s,i) => <div key={i} className="flex items-center justify-between gap-2 border-b border-line py-2 text-sm"><span className="min-w-0 truncate">{s.title || "未命名"} <span className="text-xs text-muted">{s.group_name}</span></span><span className="text-xs text-muted">{s.existing ? "已存在" : "待导入"}</span></div>)}</div>
      <div className="mt-4 flex gap-2"><button className={primary} disabled={!!busy} onClick={()=>void perform("import",async()=>{const r=await postJSON<{imported:number}>("/api/rss/opml/import",{opml});setNotice("已导入 "+r.imported+" 个订阅");setOpml("");setPreview(null);})}>确认导入</button><button className={button} onClick={()=>{setPreview(null);setOpml("");}}>取消</button></div>
    </section>}</AnimatedDisclosure>
    <AnimatedDisclosure open={form}><form onSubmit={submit} className="of-panel mb-6 grid gap-4 p-5">
      <h2 className="font-semibold text-ink">{edit ? "编辑订阅" : "新建订阅"}</h2>
      <label className="grid gap-1 text-xs text-muted">订阅地址或 RSSHub 路由<input required className={input} value={draft.url} placeholder="https://example.com/feed.xml 或 rsshub://..." onChange={e=>setDraft({...draft,url:e.target.value,private_allowed:false})}/></label>
      {draft.url.startsWith("rsshub://") && <label className="grid gap-1 text-xs text-muted">RSSHub 实例<input required className={input} value={draft.hub} onChange={e=>setDraft({...draft,hub:e.target.value,private_allowed:false})}/></label>}
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1 text-xs text-muted">名称（可选）<input className={input} value={draft.title} onChange={e=>setDraft({...draft,title:e.target.value})}/></label>
        <label className="grid gap-1 text-xs text-muted">分组<input className={input} value={draft.group_name} onChange={e=>setDraft({...draft,group_name:e.target.value})}/></label>
      </div>
      <label className="flex items-center gap-2 text-sm text-muted"><input type="checkbox" checked={draft.enabled} onChange={e=>setDraft({...draft,enabled:e.target.checked})}/> 启用订阅</label>
      <label className="flex items-start gap-2 text-xs text-muted"><input type="checkbox" checked={draft.private_allowed} onChange={e=>setDraft({...draft,private_allowed:e.target.checked})}/> 我信任上面这个确切地址，允许连接自建局域网/Tailscale 服务。不会允许跳转到其他私网地址。</label>
      <div className="flex gap-2"><button className={primary} disabled={!!busy}>保存订阅</button><button type="button" className={button} onClick={()=>setForm(false)}>取消</button></div>
    </form></AnimatedDisclosure>
    <div className="mb-3 flex items-center justify-between"><h2 className="font-semibold text-ink">我的订阅</h2><span className="text-xs text-muted">{sources.length} 个订阅</span></div>
    {!loaded&&<div role="status" aria-busy="true" className="of-panel mb-4 min-h-28 animate-pulse p-4 text-xs text-muted">正在读取订阅…</div>}
    {loaded && sources.length === 0 && <div className="rounded-2xl border border-dashed border-line p-10 text-center"><Rss className="mx-auto mb-3 text-muted"/><h3 className="text-ink">还没有订阅</h3><p className="mt-2 text-sm text-muted">添加 RSS / Atom / JSON Feed 地址，或导入 Folo 的 OPML 文件。</p></div>}
    <div className="relative"><AnimatePresence initial={false} mode="popLayout">{groups.map(group => <motion.section layout="position" initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}} transition={{duration:DUR.base,ease:EASE}} key={group} className="mb-5">
      <h3 className="mb-2 text-xs font-medium text-muted">{group || "未分组"}</h3>
      <div className="of-group relative border border-line/75"><AnimatePresence initial={false} mode="popLayout">
        {sources.filter(s=>s.group_name===group).map(s=><motion.div layout="position" initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}} transition={{duration:DUR.fast,ease:EASE}} key={s.id} className="flex flex-col items-stretch gap-3 p-4 md:flex-row md:items-center md:justify-between">
          <div className="flex min-w-0 items-start gap-3 md:flex-1"><div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-selection text-selection-fg"><Rss size={19}/></div><div className="min-w-0">
            <Link className="block truncate font-medium text-ink hover:underline" to={"/?p=rss&source="+s.id}>{s.title}</Link>
            <p className="mt-1 text-xs text-muted">{s.count} 条 · {s.enabled ? (s.last_success ? "更新于 "+new Date(s.last_success*1000).toLocaleString() : "尚未刷新") : "已停用"}</p>
            <AnimatedDisclosure open={Boolean(s.error)}><p className="mt-1 text-xs text-red-500">{s.error}</p></AnimatedDisclosure>
          </div></div>
          <div className="flex shrink-0 flex-wrap gap-1.5">
            <button className={button} onClick={()=>ask("整理指定 RSS 订阅（source_id "+s.id+"）近一周的文章，附出处")}><Sparkles size={14}/> 问 Agent</button>
            <button className={button} disabled={!!busy || !s.enabled} onClick={()=>void perform(s.id,async()=>{const r=await postJSON<{ok:boolean;count:number;not_modified:boolean;error?:string}>("/api/rss/sources/"+s.id+"/refresh");setNotice(r.ok ? (r.not_modified ? "内容未变化" : "已读取 "+r.count+" 条内容") : (r.error || "刷新失败"));})}><RefreshCw size={14} className={busy===s.id?"animate-spin":""}/> 刷新</button>
            <button title="编辑" aria-label={"编辑 "+s.title} className="of-icon-button hit-44" onClick={()=>{setDraft({...s,hub:"https://rsshub.app"});setEdit(s.id);setForm(true);}}><Pencil size={14}/></button>
            <button title="删除订阅" aria-label={"删除 "+s.title} className="of-icon-button hit-44" disabled={!!busy} onClick={async()=>{if(await confirmDialog({title:"删除订阅？",body:"历史条目和收藏仍保留。",confirmText:"删除",tone:"danger"})) void perform(s.id,async()=>{const r=await fetch("/api/rss/sources/"+s.id,{method:"DELETE"});if(!r.ok)throw new Error("删除失败");setNotice("订阅已删除");});}}><Trash2 size={14}/></button>
          </div>
        </motion.div>)}</AnimatePresence>
      </div>
    </motion.section>)}</AnimatePresence></div>
  </div>;
}
