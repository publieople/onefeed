import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { flushSync } from "react-dom";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Copy, ExternalLink, LogIn, LogOut, RefreshCw, RotateCcw, Save, Rss, Brain, Palette, Database, Sun, Moon, Monitor, ChevronRight } from "lucide-react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import type { OutletCtx } from "../App";
import {
  agentRuns,
  checkAppUpdate,
  agentUndo,
  authRows as fetchAuthRows,
  getJSON,
  postJSON,
  putJSON,
  type AgentRunRow,
  type AppUpdate,
  type AuthRow,
  type AuthState,
  type Health,
  type LoginStatus,
  type PluginsResponse,
  type SettingsResponse,
  type SettingsValues,
} from "../api";
import { timeAgo } from "../format";
import { PLATFORMS, platform, platformList } from "../platform";
import SourcesPage from "./SourcesPage";
import MarketPage from "./MarketPage";
import SubscriptionDiscovery from "../components/SubscriptionDiscovery";
import SectionTabs from "../components/SectionTabs";
import PillRail from "../components/ui/PillRail";
import ViewMotion from "../components/ui/ViewMotion";
import { applyTheme, currentTheme, currentThemePreference, resolveTheme, runThemeTransition, subscribeTheme, type ThemePreference } from "../theme";
import SettingSection from "../components/SettingSection";
import AiProviders from "../components/AiProviders";
import { choiceDialog, confirmDialog } from "../components/ui/Confirm";

/**
 * 数字输入框。直接 `Number(e.target.value)` 的问题是：清空输入框会静默变成 0，
 * 而且 0 低于 min 也不会被拦（表单不在 <form> 里，min/max 只是装饰）。
 * 这里留一份草稿：打字时只在合法区间内写回表单，清空则等失焦时还原上次的值。
 */
function NumberField({
  value,
  min,
  max,
  onChange,
}: {
  value: number;
  min: number;
  max: number;
  onChange: (next: number) => void;
}) {
  const [draft, setDraft] = useState(String(value));
  const focused = useRef(false);
  useEffect(() => {
    // 外部把值改了（恢复默认、保存后回填）时同步，但别打断正在打字的人
    if (!focused.current) setDraft(String(value));
  }, [value]);
  const clamp = (raw: string): number | null => {
    const n = Math.round(Number(raw));
    if (!raw.trim() || !Number.isFinite(n)) return null;
    return Math.min(max, Math.max(min, n));
  };
  return (
    <input
      type="number"
      inputMode="numeric"
      min={min}
      max={max}
      value={draft}
      onFocus={() => {
        focused.current = true;
      }}
      onChange={(e) => {
        const raw = e.target.value;
        setDraft(raw);
        const next = clamp(raw);
        if (next !== null) onChange(next);
      }}
      onBlur={(e) => {
        focused.current = false;
        const next = clamp(e.target.value);
        setDraft(String(next ?? value));
        if (next !== null && next !== value) onChange(next);
      }}
      className="of-field mt-1.5 h-9 w-full border border-line bg-paper px-3 text-[13px] outline-none focus:border-ink/40"
    />
  );
}

const CATEGORIES = [
  { id: "sources", label: "订阅与来源", desc: "订阅、插件及平台连接", icon: Rss },
  { id: "ai", label: "模型与 Agent", desc: "模型、能力和使用记录", icon: Brain },
  { id: "appearance", label: "外观与偏好", desc: "主题、排序和阅读体验", icon: Palette },
  { id: "advanced", label: "高级与数据", desc: "采集、存储及版本", icon: Database },
] as const;
const SOURCE_VIEWS = [
  { id: "subscriptions", name: "RSS 订阅" },
  { id: "connections", name: "连接" },
  { id: "plugins", name: "已装插件" },
  { id: "market", name: "插件市场" },
];

const STATE_TEXT: Record<string, { label: string; tone: string }> = {
  available: { label: "已登录", tone: "bg-emerald-50 dark:bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-500/30" },
  need_login: { label: "待登录", tone: "bg-amber-50 dark:bg-amber-500/10 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-500/30" },
  error: { label: "读取失败", tone: "bg-red-50 text-red-700 border-red-200" },
  not_required: { label: "无需登录", tone: "bg-wash text-muted border-line" },
};

const PROBE_TEXT: Record<string, { label: string; tone: string }> = {
  ok: { label: "有效", tone: "text-emerald-700 dark:text-emerald-300" },
  invalid: { label: "已失效", tone: "text-red-600 dark:text-red-400" },
  captcha: { label: "需验证", tone: "text-amber-700 dark:text-amber-300" },
  unknown: { label: "无法确认", tone: "text-muted" },
};

const LOGIN_TEXT: Record<string, string> = {
  idle: "还没有打开登录窗口",
  opened: "登录窗口已打开，等你在 Chrome 里扫码",
  waiting: "窗口开着，还没检测到登录态",
  ok: "登录成功，cookie 已保存",
  closed: "登录窗口被关掉了，可以重新打开",
  error: "登录流程出错",
};

const RUN_STATUS: Record<string, { label: string; tone: string }> = {
  running: { label: "进行中", tone: "border-amber-200 text-amber-700 dark:border-amber-500/30 dark:text-amber-300" },
  done: { label: "已完成", tone: "border-emerald-200 text-emerald-700 dark:border-emerald-500/30 dark:text-emerald-300" },
  error: { label: "出错了", tone: "border-red-200 text-red-700 dark:border-red-500/30 dark:text-red-300" },
  cancelled: { label: "已取消", tone: "border-line text-muted" },
};

/** 能撤销的动作；别的一律不显示按钮 */
const UNDO_TEXT: Record<string, string> = {
  save_item: "撤销收藏",
  mark_read: "撤销标记",
  export_markdown: "删掉导出的文件",
};

const EASE = [0.22, 1, 0.36, 1] as const;

/** 三档粒度。hint 会跟着选中项换，让人知道换档到底换到了什么。 */
const DEPTH_OPTIONS = [
  { id: "brief", label: "简洁", hint: "两三条要点，只留最关键的那句。适合先扫一眼。" },
  { id: "balanced", label: "平衡", hint: "默认。覆盖全片，一条要点说一件事，2–6 条。" },
  { id: "detailed", label: "详细", hint: "写全：6–10 条，关键数字、结论、争议点都展开。慢一点，token 也贵一点。" },
] as const;

export default function SettingsPage({ ctx }: { ctx: OutletCtx }) {
  useEffect(() => {
    document.title = "设置 · OneFeed";
  }, []);
  const [health, setHealth] = useState<Health | null>(null);
  const [update, setUpdate] = useState<AppUpdate | null>(null);
  const [updateBusy, setUpdateBusy] = useState(false);
  const [plugins, setPlugins] = useState<PluginsResponse | null>(null);
  const [pluginsLoading,setPluginsLoading]=useState(true);
  const [auth, setAuth] = useState<Record<string, AuthState>>({});
  const [authRows, setAuthRows] = useState<string[]>([]);
  const [login, setLogin] = useState<Record<string, LoginStatus>>({});
  const [probing, setProbing] = useState<Record<string, boolean>>({});
  const [note, setNote] = useState("");
  const [form, setForm] = useState<SettingsValues | null>(null);
  const [baseline, setBaseline] = useState("");
  const [saving, setSaving] = useState(false);
  const [open, setOpen] = useState<Record<string, boolean>>({ status: true, ai: true, agent: false, auth: true, plugins: true, collect: true });
  const [runs, setRuns] = useState<AgentRunRow[]>([]);
  const reduce = useReducedMotion();
  const [searchParams,setSearchParams] = useSearchParams();
  const sectionParam = searchParams.get("section");
  const category = CATEGORIES.find(c=>c.id===sectionParam)?.id ?? (sectionParam==="agent"?"ai":sectionParam==="status"||sectionParam==="collect"?"advanced":"sources");
  const sourceView = SOURCE_VIEWS.find(v=>v.id===searchParams.get("view"))?.id ?? (sectionParam==="auth"?"connections":sectionParam==="plugins"?"plugins":"subscriptions");
  const current = CATEGORIES.find(c=>c.id===category)!;
  const theme = useSyncExternalStore(subscribeTheme, currentThemePreference);
  const changeTheme = (next: ThemePreference) => {
    if (currentThemePreference() === next) return;
    // Even if the resolved color is unchanged, store the chosen mode (e.g. system light → explicit light).
    if (currentTheme() === resolveTheme(next)) applyTheme(next);
    else runThemeTransition(() => flushSync(() => applyTheme(next)));
  };
  useEffect(()=>{if(sectionParam==="agent")setOpen(prev=>({...prev,agent:true}));},[sectionParam]);
  const switchCategory=(id:string,view?:string)=>setSearchParams({section:id,...(view?{view}:{})},{replace:true});
  const copyTimer = useRef(0);
  const navigate = useNavigate();
  // 没保存就站内离开时的三道拦截：链接点击、浏览器返回、关标签页（beforeunload 在下面）
  const dirtyRef = useRef(false);
  const leavingRef = useRef(false);
  const leaveBusyRef = useRef(false);
  const guardDepthRef = useRef(0);
  const guardRef = useRef<(to: string) => void>(() => {});

  const load = useCallback(async () => {
    setPluginsLoading(true);
    try {
      const [h, p, s, rowsResp] = await Promise.all([
        getJSON<Health>("/api/health"),
        getJSON<PluginsResponse>("/api/plugins"),
        getJSON<SettingsResponse>("/api/settings"),
        fetchAuthRows().catch(() => ({ rows: [] as AuthRow[] })),
      ]);
      setHealth(h);
      setPlugins(p);
      setForm((prev) => {
        if (prev) return prev;
        // 冷却表默认是空的（= 全用内置默认），这里把生效值摊平出来，
        // 用户看到的是真实的「B 站 5 分钟」，而不是一片空白。
        const merged: SettingsValues = {
          ...s.settings,
          platform_intervals: { ...(s.intervals ?? {}), ...(s.settings.platform_intervals ?? {}) },
        };
        setBaseline(JSON.stringify(merged));
        return merged;
      });
      // 行清单以后端 /api/auth 为准：有登录流程的平台由后端登记，前端别再抄一份名单。
      // 老后端没有该接口时退回已装插件，至少不会把整个登录区弄没。
      const candidates = rowsResp.rows.length ? rowsResp.rows.map((r) => r.plugin) : p.installed.map((i) => i.id);
      const states = await Promise.all(
        candidates.map((id) =>
          getJSON<AuthState>("/api/auth/" + id).catch((err: Error): AuthState => ({ plugin: id, state: "error", message: err.message })),
        ),
      );
      const map: Record<string, AuthState> = {};
      for (const s2 of states) map[s2.plugin] = s2;
      setAuth(map);
      setAuthRows(states.filter((st) => st.can_login || st.cli).map((st) => st.plugin));
    } catch (err) {
      setNote((err as Error).message);
    } finally { setPluginsLoading(false); }
  }, []);

  useEffect(() => {
    void load();
  }, [load, ctx.reloadKey]);

  const loadRuns = useCallback(async () => {
    try {
      const data = await agentRuns(8);
      setRuns(data.runs ?? []);
    } catch {
      // 后端没开 Agent 或读不到时不要把整页搞挂
      setRuns([]);
    }
  }, []);

  useEffect(() => {
    void loadRuns();
  }, [loadRuns, ctx.reloadKey]);

  const flash = (text: string) => {
    setNote(text);
    window.clearTimeout(copyTimer.current);
    copyTimer.current = window.setTimeout(() => setNote(""), 3200);
  };

  const undo = async (token: string, text: string) => {
    try {
      const resp = await agentUndo(token);
      if (resp.ok === false) {
        flash(String(resp.error ?? "撤销失败"));
        return;
      }
      flash(resp.note ? text + "：" + String(resp.note) : text);
      await loadRuns();
      ctx.bump();
    } catch (err) {
      flash((err as Error).message);
    }
  };

  const toggle = async (id: string, enabled: boolean) => {
    // 先本地翻一次：开关要跟手，失败再翻回去并说明原因
    setPlugins((prev) =>
      prev ? { ...prev, installed: prev.installed.map((p) => (p.id === id ? { ...p, enabled: enabled ? 1 : 0 } : p)) } : prev,
    );
    try {
      const resp = await fetch("/api/plugins/" + id, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled }),
      });
      if (!resp.ok) throw new Error("后端拒绝了这次切换（HTTP " + resp.status + "）");
      flash(enabled ? "已启用 " + id : "已停用 " + id);
      void load();
      ctx.bump();
    } catch (err) {
      setPlugins((prev) =>
        prev
          ? { ...prev, installed: prev.installed.map((p) => (p.id === id ? { ...p, enabled: enabled ? 0 : 1 } : p)) }
          : prev,
      );
      flash((err as Error).message);
    }
  };

  const dirty = Boolean(form && baseline && JSON.stringify(form) !== baseline);

  useEffect(() => {
    dirtyRef.current = dirty;
  }, [dirty]);

  // 关标签页 / 刷新时别把没保存的改动悄悄丢掉
  useEffect(() => {
    if (!dirty) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [dirty]);

  const saveSettings = async (): Promise<boolean> => {
    if (!form) return false;
    setSaving(true);
    try {
      // 空 key 表示「不改」，不要把已存的 key 冲掉；要清有单独的按钮。
      const previous = baseline ? JSON.parse(baseline) as Record<string,unknown> : {};
      const payload: Record<string, unknown> = Object.fromEntries(Object.entries(form).filter(([key,value])=>JSON.stringify(value)!==JSON.stringify(previous[key])));
      if (!form.ai_api_key.trim()) delete payload.ai_api_key;
      const resp = await putJSON<{ ok: boolean; settings: SettingsValues; applied: string[]; resolved: SettingsResponse["resolved"] }>(
        "/api/settings",
        payload,
      );
      const latest = await getJSON<SettingsResponse>("/api/settings").catch(()=>null);
      const values = latest?.settings ?? resp.settings;
      const merged = {...values,platform_intervals:{...(latest?.intervals??ctx.settings?.intervals??{}),...values.platform_intervals}};
      setForm(merged);
      setBaseline(JSON.stringify(merged));
      await ctx.reloadSettings();
      flash(resp.applied?.length ? "已保存：" + resp.applied.join("；") : "已保存");
      void load();
      return true;
    } catch (err) {
      flash((err as Error).message);
      return false;
    } finally {
      setSaving(false);
    }
  };

  // 三选：保存 / 不保存 / 取消。选「保存」等它真的落盘成功才走，失败就留在原地。
  const askLeave = async (to: string) => {
    if (leaveBusyRef.current) return;
    if (!dirtyRef.current) {
      if (to) navigate(to);
      return;
    }
    leaveBusyRef.current = true;
    try {
      const choice = await choiceDialog({
        title: "这些设置还没保存",
        body: "离开前保存吗？不保存的话，这次改的内容会恢复成上次保存的值。",
        confirmText: "保存并离开",
        secondaryText: "不保存",
        cancelText: "取消",
      });
      if (choice === "cancel") return;
      if (choice === "confirm") {
        const ok = await saveSettings();
        if (!ok) return;
      }
      dirtyRef.current = false;
      leavingRef.current = true;
      if (to) {
        navigate(to);
        return;
      }
      // 浏览器返回：脏的时候压过 guardDepthRef 条哨兵，一次退回到进设置页之前
      window.history.go(-(guardDepthRef.current + 1));
      window.setTimeout(() => {
        if (window.location.pathname === "/settings") {
          leavingRef.current = false;
          navigate("/");
        }
      }, 700);
    } finally {
      leaveBusyRef.current = false;
    }
  };
  guardRef.current = (to) => void askLeave(to);

  // 拦站内链接：React Router 的 Link/NavLink 最终也是 <a href>，在 document 捕获阶段先接管
  useEffect(() => {
    if (!dirty) return;
    const onClick = (e: MouseEvent) => {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const anchor = (e.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (!anchor || anchor.target === "_blank" || anchor.hasAttribute("download")) return;
      const url = new URL(anchor.href, window.location.href);
      if (url.origin !== window.location.origin) return;
      if (url.pathname === window.location.pathname && url.search === window.location.search) return;
      e.preventDefault();
      e.stopPropagation();
      guardRef.current(url.pathname + url.search + url.hash);
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, [dirty]);

  // 浏览器返回：脏的时候往历史里压一条同页哨兵，让「返回」先回到这条哨兵上再问
  useEffect(() => {
    if (!dirty) return;
    guardDepthRef.current += 1;
    const mask = { ...(window.history.state ?? {}), __ofSettingsGuard: true };
    window.history.pushState(mask, "", window.location.href);
    const onPop = () => {
      if (leavingRef.current) return;
      window.history.pushState(mask, "", window.location.href);
      guardRef.current("");
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, [dirty]);

  const clearKeys = async () => {
    const ok = await confirmDialog({
      title: "清除所有模型 key？",
      body: "AI 会退回本地关键词解析，摘要与 Agent 功能将不可用。key 不会留在本机，只能重新填写。",
      confirmText: "清除",
      tone: "danger",
      requireTyping: "CLEAR",
    });
    if (!ok) return;
    try {
      await putJSON("/api/settings", { ai_api_key: "", ai_providers: [] });
      // baseline 必须跟着新值走：写成空字符串会让 dirty 恒为 false，之后改任何设置都不再提示保存
      setForm((prev) => {
        if (!prev) return prev;
        const next = { ...prev, ai_api_key: "", ai_providers: [] };
        setBaseline(previous=>JSON.stringify({...JSON.parse(previous||"{}"),ai_api_key:"",ai_providers:[]}));
        return next;
      });
      await ctx.reloadSettings();
      flash("已清除所有模型 key，AI 退回本地解析");
    } catch (err) {
      flash((err as Error).message);
    }
  };

  const startLogin = async (id: string) => {
    try {
      const resp = await postJSON<{ ok: boolean; login: LoginStatus }>("/api/auth/" + id + "/login");
      setLogin((prev) => ({ ...prev, [id]: { ...resp.login, plugin: id } }));
      flash("登录窗口已打开：在弹出来的 Chrome 里扫码，扫完点「我已完成登录」");
    } catch (err) {
      setLogin((prev) => ({ ...prev, [id]: { plugin: id, state: "error", message: (err as Error).message } }));
    }
  };

  const checkLogin = async (id: string) => {
    try {
      const st = await getJSON<LoginStatus>("/api/auth/" + id + "/login/status");
      setLogin((prev) => ({ ...prev, [id]: { ...st, plugin: id } }));
      if (st.state === "ok") {
        flash("登录成功，cookie 已写入本机");
        void load();
        void ctx.bump();
      } else {
        flash(LOGIN_TEXT[st.state] ?? "还没检测到登录态");
      }
    } catch (err) {
      flash((err as Error).message);
    }
  };

  // cookie 在 ≠ 服务端还认。这个按钮真的去平台问一次，慢但说得准。
  const checkProbe = async (id: string) => {
    setProbing((prev) => ({ ...prev, [id]: true }));
    try {
      const resp = await postJSON<{ ok: boolean; probe: AuthState["probe"] }>("/api/auth/" + id + "/probe");
      const probe = resp.probe;
      if (probe) {
        setAuth((prev) => (prev[id] ? { ...prev, [id]: { ...prev[id], probe } } : prev));
        flash((PROBE_TEXT[probe.state]?.label ?? "已检查") + " · " + (probe.message || ""));
      }
      void load();
    } catch (err) {
      flash((err as Error).message);
    } finally {
      setProbing((prev) => ({ ...prev, [id]: false }));
    }
  };

  const logout = async (id: string) => {
    const ok = await confirmDialog({
      title: "退出这个平台的登录？",
      body: "会尝试删除本机保存的 cookie；如果专用 Chrome 没在运行，Chrome 里的登录态可能还在。之后刷新这个平台要重新扫码。",
      confirmText: "退出登录",
      tone: "danger",
    });
    if (!ok) return;
    try {
      const data = await postJSON<{ message?: string }>("/api/auth/" + id + "/logout");
      setLogin((prev) => ({ ...prev, [id]: { plugin: id, state: "idle" } }));
      flash(data?.message || "已退出登录");
      void load();
      void ctx.bump();
    } catch (err) {
      flash((err as Error).message);
    }
  };

  const pendingKey = useMemo(
    () =>
      Object.entries(login)
        .filter(([, s]) => s.state === "opened" || s.state === "waiting")
        .map(([id]) => id)
        .sort()
        .join(","),
    [login],
  );

  const loadRef = useRef(load);
  loadRef.current = load;
  const bumpRef = useRef(ctx.bump);
  bumpRef.current = ctx.bump;

  useEffect(() => {
    if (!pendingKey) return;
    const ids = pendingKey.split(",");
    const timer = window.setInterval(() => {
      for (const id of ids) {
        void getJSON<LoginStatus>("/api/auth/" + id + "/login/status")
          .then((st) => {
            setLogin((prev) => ({ ...prev, [id]: { ...st, plugin: id } }));
            if (st.state === "ok") {
              setNote("登录成功，cookie 已写入本机");
              void loadRef.current();
              bumpRef.current();
            }
          })
          .catch(() => undefined);
      }
    }, 2000);
    return () => window.clearInterval(timer);
  }, [pendingKey]);

  const copy = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      flash("已复制 " + label);
    } catch {
      flash("复制失败，请手动输入：" + text);
    }
  };

  const defaults = ctx.settings?.defaults;
  const resolved = ctx.settings?.resolved;
  const ai = ctx.settings?.ai;
  const providerCount = form?.ai_providers?.length ?? 0;
  const authReady = authRows.filter((id) => auth[id]?.state === "available").length;
  const installed = plugins?.installed ?? [];
  const enabledCount = installed.filter((p) => p.enabled).length;
  // 设置里的间隔输入跟着后端已装清单走，别让用户看到不存在的平台。
  const intervalPlatforms = plugins ? platformList(installed.map((p) => p.id)) : PLATFORMS;

  const resetKeys: (keyof SettingsValues)[] = category==="appearance"?["comments_limit","default_sort","following_layout"]:category==="advanced"?["per_plugin_limit","prune_days","platform_intervals"]:category==="ai"?["summary_depth","vision_summary","agent_auto_pull","ai_agent","ai_agent_max_tools"]:sourceView==="plugins"?["plugins_dir","registry_url","auto_update"]:[];
  const resetCategory=async()=>{
    if(!form||!defaults)return;
    if(await confirmDialog({title: "把设置改回默认值？", body:"仅恢复此分类的偏好和配置，不会清除模型 key、订阅或账号。保存后生效。",confirmText:"恢复默认"})){
      setForm({...form,...Object.fromEntries(resetKeys.map(key=>[key,defaults[key]]))});
    }
  };
  return (
    <div className="of-config mx-auto max-w-6xl pb-28 pt-6 sm:px-4">
      <header className="mb-7 flex flex-wrap justify-between items-start gap-3">
        <div><h1 className="of-page-heading">设置</h1><p className="of-page-caption">管理你的信息来源、Agent 和本地阅读体验。</p></div>
        {dirty&&<button type="button" disabled={saving} onClick={()=>void saveSettings()} className="inline-flex items-center gap-2 rounded-full bg-solid px-4 py-2 text-sm text-solid-fg"><Save size={14}/>保存改动</button>}
      </header>
      <div className="grid gap-6 lg:grid-cols-[220px_minmax(0,1fr)]">
        <PillRail as="nav" label="设置分类" value={category} className="grid grid-cols-2 gap-1 rounded-panel bg-wash/65 p-1.5 lg:sticky lg:top-[76px] lg:self-start lg:flex lg:flex-col lg:p-2">
          {CATEGORIES.map(c=><button key={c.id} data-pill-value={c.id} type="button" aria-current={category===c.id?"page":undefined} onClick={()=>switchCategory(c.id)} className="of-setting-nav">
            <c.icon size={18} className="shrink-0"/><span className="min-w-0 flex-1"><span className="block text-[13px] font-medium">{c.label}</span><span className="mt-0.5 hidden text-[11px] leading-relaxed lg:block">{c.desc}</span></span><ChevronRight size={15} className={"hidden shrink-0 transition-opacity lg:block "+(category===c.id?"opacity-100":"opacity-0")} aria-hidden/>
          </button>)}
        </PillRail>
        <ViewMotion value={category} className="min-w-0 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3"><div><h2 className="text-xl font-semibold tracking-tight">{current.label}</h2><p className="mt-1 text-sm text-muted">{current.desc}</p></div>{resetKeys.length>0&&<button type="button" onClick={()=>void resetCategory()} disabled={!form||!defaults} className="of-button">恢复默认值</button>}</div>
          {category==="sources"&&<>
            <SectionTabs tabs={SOURCE_VIEWS} value={sourceView} label="来源设置" onChange={v=>switchCategory("sources",v)}/>
            <ViewMotion value={sourceView} className="space-y-4">
            {sourceView==="subscriptions"&&<SourcesPage ctx={ctx} embedded/>}
            {sourceView==="connections"&&<><SubscriptionDiscovery mode="config" onAdded={()=>ctx.bump()}/>          <SettingSection
            id="auth"
            title="登录态"
            desc={authRows.length ? authRows.map((id) => platform(id).label).join("、") : "检查各平台的登录状态"}
            summary={
              <>
                <span>{authReady} 个平台已登录</span>
                <span className="text-fade">·</span>
                <span>cookie 只存本机</span>
              </>
            }
            open={Boolean(open.auth)}
            onToggle={() => setOpen((prev) => ({ ...prev, auth: !prev.auth }))}
          >
            <p className="text-[12px] text-fade">登录窗口是独立的 Chrome；扫码完成后回到这里点「我已完成登录」，窗口可自行关闭。</p>
            <ul className="mt-3 space-y-2">
              {authRows.map((id) => {
                const state = auth[id];
                const meta = STATE_TEXT[state?.state ?? "need_login"] ?? STATE_TEXT.need_login;
                const pending = login[id]?.state === "opened" || login[id]?.state === "waiting";
                const isCli = Boolean(state?.cli);
                return (
                  <li key={id} className="rounded-group bg-wash/50 px-3.5 py-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="h-[7px] w-[7px] rounded-full" style={{ background: platform(id).tint }} />
                      <span className="text-[13px] font-medium">{platform(id).label}</span>
                      <span className={"rounded-full border px-1.5 py-0.5 text-[11px] " + meta.tone}>{meta.label}</span>
                      {state?.cookies ? <span className="text-[11px] text-fade">{state.cookies} 个 cookie</span> : null}
                      <span className="ml-auto flex items-center gap-1.5">
                        {isCli ? (
                          <button
                            onClick={() => void copy(state?.command || "bili login", "命令")}
                            className="flex h-7 items-center gap-1 rounded-full bg-wash px-2 text-[12px] text-muted hover:text-ink"
                          >
                            <Copy size={11} />
                            复制 bili login
                          </button>
                        ) : null}
                        {state?.can_login ? (
                          <>
                            <button
                              onClick={() => void startLogin(id)}
                              className="flex h-7 items-center gap-1 rounded-md bg-solid px-2.5 text-[12px] text-solid-fg"
                            >
                              <LogIn size={11} />
                              打开登录窗口
                            </button>
                            <button
                              onClick={() => void checkLogin(id)}
                              className="flex h-7 items-center gap-1 rounded-full bg-wash px-2 text-[12px] text-muted hover:text-ink"
                            >
                              <RefreshCw size={11} className={pending ? "animate-spin" : ""} />
                              我已完成登录
                            </button>
                            <button
                              onClick={() => void checkProbe(id)}
                              disabled={Boolean(probing[id])}
                              title="真的去平台问一次登录态是否还有效（会开一次无头浏览器）"
                              className="flex h-7 items-center gap-1 rounded-full bg-wash px-2 text-[12px] text-muted hover:text-ink disabled:opacity-50"
                            >
                              <RefreshCw size={11} className={probing[id] ? "animate-spin" : ""} />
                              {probing[id] ? "检查中…" : "检查登录"}
                            </button>
                            {state?.state === "available" ? (
                              <button
                                onClick={() => void logout(id)}
                                className="flex h-7 items-center gap-1 rounded-full bg-wash px-2 text-[12px] text-muted hover:text-red-600"
                              >
                                <LogOut size={11} />
                                退出
                              </button>
                            ) : null}
                          </>
                        ) : null}
                      </span>
                    </div>
                    <p className="mt-1.5 text-[12px] leading-relaxed text-muted">
                      {login[id] ? LOGIN_TEXT[login[id].state] + (login[id].message ? " · " + login[id].message : "") : state?.message || "还没检查"}
                    </p>
                    {state?.probe ? (
                      <p className="mt-1 text-[12px] leading-relaxed text-fade">
                        判活：
                        <span className={PROBE_TEXT[state.probe.state]?.tone ?? "text-muted"}>
                          {PROBE_TEXT[state.probe.state]?.label ?? "无法确认"}
                        </span>
                        {state.probe.message ? " · " + state.probe.message : ""}
                        {typeof state.probe.age_sec === "number"
                          ? "（" + (state.probe.age_sec < 90
                              ? "刚刚"
                              : state.probe.age_sec < 3600
                                ? Math.round(state.probe.age_sec / 60) + " 分钟前"
                                : Math.round(state.probe.age_sec / 3600) + " 小时前") + "检查）"
                          : ""}
                      </p>
                    ) : null}
                    {state?.impact ? <p className="mt-1 text-[12px] leading-relaxed text-fade">{state.impact}</p> : null}
                    {state?.hint && !login[id] && state.hint !== state.message ? <p className="mt-1 text-[12px] text-fade">{state.hint}</p> : null}
                    {isCli && state?.command ? (
                      <p className="mt-1 font-mono text-[12px] text-fade">
                        $ {state.command}
                        {state.login_url ? (
                          <a href={state.login_url} target="_blank" rel="noreferrer" className="ml-2 inline-flex items-center gap-0.5 text-muted hover:underline">
                            打开 <ExternalLink size={10} />
                          </a>
                        ) : null}
                      </p>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          </SettingSection></>}
            {sourceView==="plugins"&&<>          <SettingSection
            id="plugins"
            title="已装插件"
            desc="启用或停用某个平台"
            summary={
              <>
                {plugins?<><span>{installed.length} 个</span>
                <span className="text-fade">·</span>
                <span>{enabledCount} 个在用</span></>:<span>{pluginsLoading?"正在读取…":"读取失败"}</span>}
              </>
            }
            open={Boolean(open.plugins)}
            onToggle={() => setOpen((prev) => ({ ...prev, plugins: !prev.plugins }))}
          >
            <ul className="divide-y divide-line">
              {installed.map((p) => (
                <li key={p.id} className="flex flex-wrap items-center gap-2.5 py-2.5">
                  <span className="h-[7px] w-[7px] rounded-full" style={{ background: platform(p.id).tint }} />
                  <span className="text-[13px]">{p.name && p.name!==p.id?p.name:platform(p.id).label}</span>
                  <span className="text-[11px] text-fade">v{p.version}</span>
                  {p.features?.includes("comments") ? (
                    <span className="rounded-full bg-emerald-50 dark:bg-emerald-500/10 px-1.5 py-0.5 text-[11px] text-emerald-700 dark:text-emerald-300">评论区</span>
                  ) : (
                    <span className="rounded-full bg-wash px-1.5 py-0.5 text-[11px] text-fade">无评论</span>
                  )}
                  <span className="text-[11px] text-fade">{p.source === "registry" ? "市场安装" : "本地"}</span>
                  <button
                    onClick={() => void toggle(p.id, !p.enabled)}
                    role="switch"
                    aria-checked={Boolean(p.enabled)}
                    aria-label={(p.name && p.name!==p.id?p.name:platform(p.id).label) + (p.enabled ? "：已启用" : "：已停用")}
                    className={"ml-auto h-6 w-11 rounded-full p-0.5 transition " + (p.enabled ? "bg-solid" : "bg-line")}
                    title={p.enabled ? "点击停用" : "点击启用"}
                  >
                    <span className={"block h-5 w-5 rounded-full bg-paper shadow transition-transform duration-200 " + (p.enabled ? "translate-x-5" : "translate-x-0")} />
                  </button>
                </li>
              ))}
              {!plugins?<li className="py-3 text-[13px] text-muted" role="status">{pluginsLoading?"正在读取已装插件…":<span>未能读取插件列表。 <button className="of-button" onClick={()=>void load()}>重试</button></span>}</li>:!installed.length?<li className="py-3 text-[13px] text-muted">还没装插件，去市场挑两个。</li>:null}
            </ul>
            {plugins?.errors?.length ? <p className="mt-2 text-[12px] text-amber-600 dark:text-amber-300">有插件加载失败：{plugins.errors.join("；")}</p> : null}
          </SettingSection><section className="of-panel p-5 space-y-4">
<h3 className="font-semibold">插件配置</h3>{form&&<><label className="block">
                  <span className="text-[13px] font-medium">插件目录</span>
                  <input
                    value={form.plugins_dir}
                    onChange={(e) => setForm({ ...form, plugins_dir: e.target.value })}
                    placeholder={resolved?.plugins_dir ?? ""}
                    className="of-field mt-1.5 h-9 w-full border border-line bg-paper px-3 font-mono text-[12px] outline-none focus:border-ink/40"
                  />
                  <span className="mt-1 block text-[11px] text-fade">留空用默认目录</span>
                </label>
<label className="block">
                  <span className="text-[13px] font-medium">插件市场 registry 地址</span>
                  <input
                    value={form.registry_url}
                    onChange={(e) => setForm({ ...form, registry_url: e.target.value })}
                    placeholder={resolved?.registry_url ?? ""}
                    className="of-field mt-1.5 h-9 w-full border border-line bg-paper px-3 font-mono text-[12px] outline-none focus:border-ink/40"
                  />
                  <span className="mt-1 block text-[11px] text-fade">留空用默认订阅源</span>
                </label><label className="flex items-start gap-2.5 rounded-group bg-wash/50 px-3.5 py-3">
                  <input
                    type="checkbox"
                    checked={form.auto_update}
                    onChange={(e) => setForm({ ...form, auto_update: e.target.checked })}
                    className="mt-0.5 h-4 w-4 accent-black"
                  />
                  <span>
                    <span className="text-[13px] font-medium">每轮采集前自动更新插件</span>
                    <span className="mt-0.5 block text-[11px] leading-relaxed text-fade">
                      每轮采集前先查一次市场，有新版自动更新。
                    </span>
                  </span>
                </label></>}
</section></>}
            {sourceView==="market"&&<MarketPage ctx={ctx} embedded/>}
            </ViewMotion>
          </>}
          {category==="ai"&&<>          <SettingSection
            id="ai"
            title="模型与摘要"
            desc="按顺序试多个模型，前面的挂了自动换下一个"
            summary={
              <>
                <span className="rounded-full border border-line px-1.5 py-0.5 text-[11px]">
                  {ai?.agent ? "Agent 在线" : ai?.engine === "llm" ? "模型在线" : "本地兜底"}
                </span>
                <span>{providerCount ? providerCount + " 个模型" : "还没配 key"}</span>
                {ai?.active ? (
                  <>
                    <span className="text-fade">·</span>
                    <span className="text-ink">{ai.active}</span>
                  </>
                ) : null}
              </>
            }
            open={Boolean(open.ai)}
            onToggle={() => setOpen((prev) => ({ ...prev, ai: !prev.ai }))}
          >
            {form ? (
              <div className="mt-4 space-y-4">
                <AiProviders
                  value={form.ai_providers ?? []}
                  onChange={(next) => setForm({ ...form, ai_providers: next })}
                  status={ai}
                />
                <div className="rounded-group bg-wash/50 px-3.5 py-3">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="text-[13px] font-medium">默认总结粒度</span>
                    <span className="text-[11px] text-fade">详情页里还能逐条临时改</span>
                  </div>
                  <div
                    role="group"
                    aria-label="默认总结粒度"
                    className="mt-2 inline-flex rounded-full border border-line p-0.5 text-[12px]"
                  >
                    {DEPTH_OPTIONS.map((option) => {
                      const on = (form.summary_depth ?? "balanced") === option.id;
                      return (
                        <button
                          key={option.id}
                          type="button"
                          onClick={() => setForm({ ...form, summary_depth: option.id })}
                          aria-pressed={on}
                          className={
                            "relative rounded-full px-3 py-1 transition-colors duration-150 " +
                            (on ? "text-ink" : "text-muted hover:text-ink")
                          }
                        >
                          {on ? (
                            <motion.span
                              layoutId="settings-depth-pill"
                              className="absolute inset-0 rounded-full bg-wash ring-1 ring-inset ring-line"
                              transition={{ duration: reduce ? 0 : 0.24, ease: EASE }}
                            />
                          ) : null}
                          <span className="relative">{option.label}</span>
                        </button>
                      );
                    })}
                  </div>
                  <p className="mt-1.5 text-[11px] leading-relaxed text-fade">
                    {DEPTH_OPTIONS.find((o) => o.id === (form.summary_depth ?? "balanced"))?.hint}
                  </p>
                </div>

<div className="rounded-group bg-wash/50 p-3.5 space-y-3">
<h3 className="text-sm font-semibold">Agent 能力</h3>
<label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.ai_agent??true} onChange={e=>setForm({...form,ai_agent:e.target.checked})}/> 启用 Agent</label>
<label className="block text-sm">单轮最大工具调用次数<NumberField value={form.ai_agent_max_tools??10} min={1} max={12} onChange={next=>setForm({...form,ai_agent_max_tools:next})}/></label>
<Link to="/agent?view=memory" className="text-xs underline text-muted">查看与管理 Agent 记忆</Link>
</div>
<label className="flex items-start gap-2.5 rounded-group bg-wash/50 px-3.5 py-3">
                  <input
                    type="checkbox"
                    checked={form.agent_auto_pull}
                    onChange={(e) => setForm({ ...form, agent_auto_pull: e.target.checked })}
                    className="mt-0.5 h-4 w-4 accent-black"
                  />
                  <span>
                    <span className="text-[13px] font-medium">Agent 搜不到时自动抓一轮</span>
                    <span className="mt-0.5 block text-[11px] leading-relaxed text-fade">
                      库里 0 条时先去平台抓一轮再查；每轮最多一次，仍受上面的抓取间隔限制。
                    </span>
                  </span>
                </label>
                <label className="flex cursor-pointer items-start gap-2.5 rounded-group bg-wash/50 px-3.5 py-3">
                  <input
                    type="checkbox"
                    checked={form.vision_summary}
                    onChange={(e) => setForm({ ...form, vision_summary: e.target.checked })}
                    className="mt-0.5 h-4 w-4 accent-black"
                  />
                  <span>
                    <span className="text-[13px] font-medium">总结时读图</span>
                    <span className="mt-0.5 block text-[11px] leading-relaxed text-fade">
                      图文笔记取前三张、视频取封面一起交给多模态模型；关掉只读文字，省 token。
                    </span>
                  </span>
                </label>
                <div className="flex items-center gap-2">
                  <button onClick={() => void clearKeys()} className="ml-auto h-8 rounded-full bg-wash px-3 text-[12px] text-muted hover:text-ink">
                    清除所有 key
                  </button>
                </div>
              </div>
            ) : null}
          </SettingSection>          <SettingSection
            id="agent"
            title="Agent 活动"
            desc="最近跑过的指令与它们改过的东西；收藏、标记、导出的文件都能在这里撤回"
            summary={
              <>
                <span>{runs.length ? "最近 " + runs.length + " 轮" : "还没有记录"}</span>
                <span className="text-fade">·</span>
                <span>留在本机，不上传</span>
              </>
            }
            open={Boolean(open.agent)}
            onToggle={() => setOpen((prev) => ({ ...prev, agent: !prev.agent }))}
          >
            {runs.length === 0 ? (
              <p className="mt-3 text-[12px] text-fade">在 Agent 页面发起对话，跑完这里会留下轨迹和撤销入口。</p>
            ) : (
              <ul className="mt-3 space-y-2">
                {runs.map((run) => {
                  const status = RUN_STATUS[run.status] ?? RUN_STATUS.done;
                  const undos = (run.events ?? []).filter(
                    (e) => e.kind === "action" && e.undo_token && UNDO_TEXT[e.name],
                  );
                  return (
                    <li key={run.id} className="rounded-group bg-wash/50 px-3.5 py-3">
                      <div className="flex flex-wrap items-baseline gap-2">
                        <span className="text-[11px] text-fade">{timeAgo(run.created_at)}</span>
                        <span className="min-w-0 flex-1 truncate text-[13px] text-ink">{run.input || "（空指令）"}</span>
                        <span className={"rounded-full border px-1.5 py-0.5 text-[11px] " + status.tone}>{status.label}</span>
                      </div>
                      {run.status === "error" ? (
                        <p className="mt-1 text-[12px] text-red-600 dark:text-red-400">{run.error || "没有留下错误信息"}</p>
                      ) : run.reply ? (
                        <p className="mt-1 line-clamp-2 text-[12px] text-muted">{run.reply}</p>
                      ) : null}
                      {undos.length ? (
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {undos.map((e) => (
                            <button
                              key={e.seq}
                              onClick={() => void undo(e.undo_token as string, UNDO_TEXT[e.name])}
                              title={e.name === "export_markdown" ? String(e.data?.path ?? "") : undefined}
                              className="flex h-7 items-center gap-1 rounded-full bg-wash px-2 text-[12px] text-muted hover:text-red-600"
                            >
                              <RotateCcw size={11} />
                              {UNDO_TEXT[e.name]}
                            </button>
                          ))}
                        </div>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            )}
          </SettingSection></>}
          {category==="appearance"&&<><section className="of-panel p-5 space-y-4">
  <div><h3 className="font-semibold">主题</h3><p className="mt-1 text-xs text-muted">跟随系统或固定明亮、深色外观，立即生效。也可以用右上角按钮或 T 快捷键切换。</p></div>
  <div className="grid grid-cols-3 gap-2 sm:gap-3">
    {([{id:"system",name:"跟随系统",icon:Monitor},{id:"light",name:"明亮",icon:Sun},{id:"dark",name:"深色",icon:Moon}] as const).map(t=><button key={t.id} type="button" aria-pressed={theme===t.id} onClick={()=>changeTheme(t.id)} className={"min-w-0 rounded-group border p-2.5 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent sm:p-4 "+(theme===t.id?"border-transparent bg-selection text-selection-fg":"border-line hover:bg-wash")}><t.icon size={19}/><span className="mt-2 block text-sm font-medium">{t.name}</span></button>)}
  </div>
</section>
<section className="of-panel p-5 space-y-4">
  <div><h3 className="font-semibold">阅读偏好</h3><p className="mt-1 text-xs text-muted">新打开信息流或关注列表时采用。</p></div>
  {form&&<div className="grid grid-cols-1 gap-4 sm:grid-cols-2"><label className="block">
                    <span className="text-[13px] font-medium">默认排序</span>
                    <select
                      value={form.default_sort}
                      onChange={(e) => setForm({ ...form, default_sort: e.target.value })}
                      className="of-field mt-1.5 h-9 w-full border border-line bg-paper px-2.5 text-[13px] outline-none focus:border-ink/40"
                    >
                      {(ctx.settings?.sorts ?? ["freshness", "engagement"]).map((s) => (
                        <option key={s} value={s}>
                          {s === "freshness" ? "按新鲜度" : s === "engagement" ? "按热度" : s}
                        </option>
                      ))}
                    </select>
                  </label><label className="block">
                    <span className="text-[13px] font-medium">详情页评论条数</span>
                    <NumberField
                      value={form.comments_limit}
                      min={1}
                      max={50}
                      onChange={(next) => setForm({ ...form, comments_limit: next })}
                    />
                  </label><label className="block max-w-[280px]">
                  <span className="text-[13px] font-medium">关注页布局</span>
                  <select
                    value={form.following_layout ?? "list"}
                    onChange={(e) => setForm({ ...form, following_layout: e.target.value })}
                    className="of-field mt-1.5 h-9 w-full border border-line bg-paper px-2.5 text-[13px] outline-none focus:border-ink/40"
                  >
                    <option value="list">列表 · 按日期</option>
                    <option value="timeline">时间线 · 按作者</option>
                    <option value="compact">紧凑 · 双列</option>
                  </select>
                  <span className="mt-1 block text-[11px] text-fade">
                    关注页顶部也能临时切换；这里决定下次打开时的默认布局。
                  </span>
                </label></div>}
</section></>}
          {category==="advanced"&&<>          <SettingSection
            id="status"
            title="运行状态"
            desc="版本与条目数"
            summary={
              <>
                <span>{health?.items ?? 0} 条</span>
                <span className="text-fade">·</span>
                <span>{health?.plugins ?? 0} 个插件</span>
                <span className="text-fade">·</span>
                <span>v{health?.version ?? "—"}</span>
              </>
            }
            open={Boolean(open.status)}
            onToggle={() => setOpen((prev) => ({ ...prev, status: !prev.status }))}
          >
            <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-[13px]">
              <div className="flex justify-between">
                <dt className="text-fade">版本</dt>
                <dd>{health?.version ?? "—"}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-fade">条目</dt>
                <dd>{health?.items ?? 0}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-fade">插件</dt>
                <dd>{health?.plugins ?? 0}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-fade">模式</dt>
                <dd>{health?.demo ? "离线演示" : "联网"}</dd>
              </div>
            </dl>
            <div className="mt-3 flex flex-wrap gap-2">
              <button onClick={ctx.refresh} className="flex h-9 items-center gap-1.5 rounded-full bg-solid px-3.5 text-[13px] text-solid-fg">
                <RefreshCw size={13} />
                现在刷新一轮
              </button>
              <button onClick={() => void load()} className="flex h-9 items-center gap-1.5 rounded-full bg-wash px-3.5 text-[13px] text-muted hover:text-ink">
                重新检查
              </button>
              <button
                disabled={updateBusy}
                onClick={() => {
                  setUpdateBusy(true);
                  checkAppUpdate(true)
                    .then(setUpdate)
                    .catch((exc: unknown) =>
                      setUpdate({ ok: false, current: health?.version ?? "", has_update: false, error: String(exc) }),
                    )
                    .finally(() => setUpdateBusy(false));
                }}
                className="flex h-9 items-center gap-1.5 rounded-full bg-wash px-3.5 text-[13px] text-muted hover:text-ink disabled:opacity-50"
              >
                {updateBusy ? "检查中…" : "检查更新"}
              </button>
            </div>
            {update ? (
              <div className="mt-3 rounded-lg border border-line bg-paper px-3 py-2 text-[12px] text-muted">
                {update.ok && update.has_update ? (
                  <>
                    <span className="text-ink">
                      有新版本 v{update.latest}（当前 v{update.current}）
                    </span>
                    {update.url ? (
                      <a href={update.url} target="_blank" rel="noreferrer" className="ml-2 inline-flex items-center gap-1 text-ink underline">
                        去下载
                        <ExternalLink size={11} />
                      </a>
                    ) : null}
                  </>
                ) : update.ok ? (
                  <>已是最新（v{update.current}）</>
                ) : (
                  <>暂时查不到新版本：{update.error ?? "网络不通"}</>
                )}
              </div>
            ) : null}
          </SettingSection><section className="of-panel p-5 space-y-4">
  <div><h3 className="font-semibold">采集与保留</h3><p className="mt-1 text-xs text-muted">控制刷新频率与本地数据保留时间。</p></div>
  {form&&<><div className="grid grid-cols-2 gap-4"><label className="block">
                    <span className="text-[13px] font-medium">每平台每轮条数</span>
                    <NumberField
                      value={form.per_plugin_limit}
                      min={1}
                      max={50}
                      onChange={(next) => setForm({ ...form, per_plugin_limit: next })}
                    />
                  </label><label className="block">
                    <span className="text-[13px] font-medium">本地保留天数</span>
                    <NumberField
                      value={form.prune_days}
                      min={1}
                      max={365}
                      onChange={(next) => setForm({ ...form, prune_days: next })}
                    />
                  </label></div><div className="rounded-group bg-wash/50 px-3.5 py-3">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="text-[13px] font-medium">平台抓取间隔</span>
                    <span className="text-[11px] text-fade">单位：分钟 · 0 = 不限制</span>
                  </div>
                  <p className="mt-1 text-[11px] leading-relaxed text-fade">
                    同一个平台两次抓取之间至少隔这么久。抓太密容易撞上平台风控，
                    被限流时接口会返回空列表，看起来就像「这个平台今天没内容」。
                    手点刷新也受这个限制；真急着抓，可在刷新完成的提示里点「仍要抓」。
                  </p>
                  <div className="mt-2.5 grid grid-cols-2 gap-x-4 gap-y-2.5 sm:grid-cols-3">
                    {intervalPlatforms.map((p) => (
                      <label key={p.id} className="block">
                        <span className="text-[12px] text-muted">{p.label}</span>
                        <input
                          type="number"
                          min={0}
                          max={1440}
                          step={1}
                          aria-label={p.label + " 抓取间隔（分钟）"}
                          value={Math.round((form.platform_intervals[p.id] ?? 0) / 60)}
                          onChange={(e) => {
                            const raw = e.target.value;
                            const minutes =
                              raw === "" ? 0 : Math.max(0, Math.min(1440, Math.round(Number(raw) || 0)));
                            setForm({
                              ...form,
                              platform_intervals: { ...form.platform_intervals, [p.id]: minutes * 60 },
                            });
                          }}
                          className="of-field mt-1.5 h-9 w-full border border-line bg-paper px-3 text-[13px] outline-none focus:border-ink/40"
                        />
                      </label>
                    ))}
                  </div>
                </div></>}
  <div className="border-t border-line pt-3"><p className="text-sm font-medium">本地状态目录</p><p className="mt-2 break-all font-mono text-xs text-muted">{resolved?.state_dir ?? "—"}</p></div>
</section></>}
        </ViewMotion>
      </div>
          <AnimatePresence initial={false}>
            {dirty ? (
              <motion.div
                key="dirty"
                initial={{ opacity: 0, y: 14, scale: 0.98, x: "-50%" }}
                animate={{ opacity: 1, y: 0, scale: 1, x: "-50%" }}
                exit={{ opacity: 0, y: 14, scale: 0.98, x: "-50%" }}
                transition={{ duration: reduce ? 0 : 0.24, ease: EASE }}
                className="fixed bottom-24 left-1/2 z-40 w-max max-w-[calc(100vw-24px)]"
              >
                <div className="flex items-center gap-2 rounded-full border border-line bg-paper px-2 py-1.5 pl-4 shadow-[0_12px_34px_rgba(26,22,14,0.16)]">
                  <span className="whitespace-nowrap text-[12px] text-ink">有未保存的改动</span>
                  <button
                    onClick={() => void saveSettings()}
                    disabled={saving}
                    className="ml-auto flex h-8 items-center gap-1.5 rounded-full bg-solid px-3 text-[13px] text-solid-fg disabled:opacity-60"
                  >
                    <Save size={12} />
                    {saving ? "保存中…" : "保存"}
                  </button>
                  <button
                    onClick={() => {
                      if (baseline) setForm(JSON.parse(baseline) as SettingsValues);
                    }}
                    className="flex h-8 items-center gap-1.5 rounded-full border border-line bg-paper px-2.5 text-[12px] text-muted hover:text-ink"
                  >
                    <RotateCcw size={12} />
                    放弃
                  </button>
                </div>
              </motion.div>
            ) : null}
          </AnimatePresence>
      <AnimatePresence>
        {note ? (
          <motion.div
            key="note"
            role="status"
            aria-live="polite"
            initial={{ opacity: 0, y: 10, scale: 0.98, x: "-50%" }}
            animate={{ opacity: 1, y: 0, scale: 1, x: "-50%" }}
            exit={{ opacity: 0, y: 10, scale: 0.98, x: "-50%" }}
            transition={{ duration: reduce ? 0 : 0.2, ease: EASE }}
            className={"fixed left-1/2 z-50 rounded-full bg-solid px-5 py-2.5 text-[13px] text-solid-fg shadow-pop "+(dirty?"bottom-40":"bottom-24")}
          >
            {note}
          </motion.div>
        ) : null}
      </AnimatePresence>
    </div>
  );
}
