"""Persistent, model-free, opt-in information watches and local inbox.

A task's configuration is explicit and saved. The worker only reads the
selected cache/authorized existing RSS subscriptions; it cannot discover,
subscribe, post, execute a plugin or send a message outside this app.
"""
from __future__ import annotations
import json
import hashlib
import time
import threading
import uuid
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, ValidationError
from . import rss
from .store import FRESH_KEY

SCHEMA = """
CREATE TABLE IF NOT EXISTS watch_tasks (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, config TEXT NOT NULL,
 enabled INTEGER NOT NULL, next_due INTEGER NOT NULL, created_at INTEGER NOT NULL,
 updated_at INTEGER NOT NULL, last_attempt INTEGER NOT NULL DEFAULT 0,
 last_success INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL DEFAULT 'idle',
 error TEXT NOT NULL DEFAULT '', manual_pending INTEGER NOT NULL DEFAULT 0,
 cancel_requested INTEGER NOT NULL DEFAULT 0, active_run TEXT NOT NULL DEFAULT '',
 lease_until INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_watch_due ON watch_tasks(enabled,next_due);
CREATE TABLE IF NOT EXISTS watch_runs (
 id TEXT PRIMARY KEY, task_id TEXT NOT NULL, started_at INTEGER NOT NULL,
 finished_at INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL,
 count INTEGER NOT NULL DEFAULT 0, result TEXT NOT NULL DEFAULT '[]',
 error TEXT NOT NULL DEFAULT '', ai_summary TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_watch_runs ON watch_runs(task_id, started_at DESC);
CREATE TABLE IF NOT EXISTS watch_seen (
 task_id TEXT NOT NULL, item_id TEXT NOT NULL, seen_at INTEGER NOT NULL,
 PRIMARY KEY(task_id,item_id)
);
CREATE TABLE IF NOT EXISTS watch_notifications (
 id TEXT PRIMARY KEY, task_id TEXT NOT NULL, run_id TEXT NOT NULL UNIQUE,
 title TEXT NOT NULL, count INTEGER NOT NULL, created_at INTEGER NOT NULL,
 read_at INTEGER NOT NULL DEFAULT 0, entries TEXT NOT NULL DEFAULT '[]', ai_summary TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_watch_notifications ON watch_notifications(read_at,created_at DESC);
"""
MAX_TASKS=30
MAX_MATCH=200
MAX_DIGEST=20
LEASE_SECONDS=210

class WatchError(ValueError): pass

class TaskSpec(BaseModel):
    model_config=ConfigDict(extra="forbid")
    title:str=Field(min_length=1,max_length=100)
    terms:list[str]=Field(default_factory=list,max_length=8)
    platforms:list[str]=Field(default_factory=list,max_length=20)
    source_ids:list[str]=Field(default_factory=list,max_length=8)
    interval_min:int=Field(default=60,ge=15,le=10080,strict=True)
    lookback_hours:int=Field(default=24,ge=1,le=168,strict=True)
    refresh_rss:StrictBool=False
    notify:StrictBool=True
    ai_digest:StrictBool=False
    enabled:StrictBool=True

    @field_validator("title")
    @classmethod
    def title_clean(cls,value):
        value=rss.plain(value,100)
        if not value: raise ValueError("标题不能为空")
        return value

    @field_validator("terms","platforms","source_ids")
    @classmethod
    def list_clean(cls,value):
        return list(dict.fromkeys(x.strip()[:100] for x in value if x.strip()))

def validate(store, data:dict) -> TaskSpec:
    try: spec=TaskSpec.model_validate(data)
    except ValidationError: raise WatchError("任务参数无效：检查标题、关键词、来源及间隔（15 分钟以上）") from None
    if not spec.terms and not spec.platforms and not spec.source_ids:
        raise WatchError("请选择关键词或指定来源，避免把所有内容当成提醒")
    available={r["platform"] for r in store.platforms()}|{r["id"] for r in store.list_plugins()}|{"rss"}
    if any(p not in available for p in spec.platforms): raise WatchError("包含不存在的平台")
    for sid in spec.source_ids:
        try: row=rss.get_source(store,sid)
        except rss.RSSError: raise WatchError("包含已删除的订阅") from None
        if spec.refresh_rss and not row["enabled"]: raise WatchError("自动刷新来源必须启用")
    if spec.refresh_rss and not spec.source_ids:
        raise WatchError("自动刷新必须明确选择已有 RSS 订阅")
    return spec

def _decode(row):
    data=dict(row)
    data.update(json.loads(data.pop("config")))
    data.setdefault("ai_digest",False)
    data["enabled"]=bool(data["enabled"])
    data["manual_pending"]=bool(data["manual_pending"])
    data["cancel_requested"]=bool(data["cancel_requested"])
    return data

def _fingerprint(source):
    return hashlib.sha256((source["url"]+"\0"+str(bool(source["private_allowed"]))).encode()).hexdigest()

def public_task(task):
    return {k:v for k,v in task.items() if k!="refresh_fingerprints"}

def get_task(store,ident):
    row=store.conn.execute("SELECT * FROM watch_tasks WHERE id=?",(ident,)).fetchone()
    if not row: raise WatchError("关注任务不存在")
    return _decode(row)

def list_tasks(store):
    return [public_task(_decode(r)) for r in store.conn.execute("SELECT * FROM watch_tasks ORDER BY updated_at DESC,id")]

def save_task(store,data,ident=None,now=None):
    spec=validate(store,data)
    now=int(time.time()) if now is None else int(now)
    config=spec.model_dump(exclude={"title","enabled"})
    if spec.refresh_rss:
        config["refresh_fingerprints"]={sid:_fingerprint(rss.get_source(store,sid)) for sid in spec.source_ids}
    with store._write_lock:
        conn=store.conn
        if ident:
            row=conn.execute("SELECT * FROM watch_tasks WHERE id=?",(ident,)).fetchone()
            if not row: raise WatchError("关注任务不存在")
            if row["active_run"]: raise WatchError("任务正在检查，先取消后再编辑")
            due=now if spec.enabled and not row["enabled"] else now+spec.interval_min*60 if spec.enabled else 0
            conn.execute("UPDATE watch_tasks SET title=?,config=?,enabled=?,next_due=?,updated_at=?,state='idle',error='',manual_pending=0,cancel_requested=0 WHERE id=?",
                         (spec.title,json.dumps(config,ensure_ascii=False),int(spec.enabled),due,now,ident))
        else:
            if conn.execute("SELECT count(*) FROM watch_tasks").fetchone()[0]>=MAX_TASKS:
                raise WatchError("任务数量已达到上限")
            ident=uuid.uuid4().hex
            conn.execute("INSERT INTO watch_tasks(id,title,config,enabled,next_due,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                         (ident,spec.title,json.dumps(config,ensure_ascii=False),int(spec.enabled),now if spec.enabled else 0,now,now))
        conn.commit()
    return get_task(store,ident)

def set_enabled(store,ident,enabled,now=None):
    if not isinstance(enabled,bool): raise WatchError("必须明确选择启用或暂停")
    now=int(time.time()) if now is None else int(now)
    get_task(store,ident)
    with store._write_lock:
        store.conn.execute("UPDATE watch_tasks SET enabled=?,next_due=?,updated_at=?,manual_pending=0,cancel_requested=CASE WHEN ?=0 THEN 1 ELSE cancel_requested END WHERE id=?",
                           (int(enabled),now if enabled else 0,now,int(enabled),ident))
        store.conn.commit()
    return get_task(store,ident)

def queue_now(store,ident):
    row=get_task(store,ident)
    if row["active_run"]: raise WatchError("这项任务正在运行")
    with store._write_lock:
        store.conn.execute("UPDATE watch_tasks SET manual_pending=1,cancel_requested=0 WHERE id=? AND active_run=''",(ident,))
        store.conn.commit()
    return get_task(store,ident)

def cancel(store,ident):
    row=get_task(store,ident)
    with store._write_lock:
        store.conn.execute("UPDATE watch_tasks SET cancel_requested=1,manual_pending=0 WHERE id=?",(ident,))
        store.conn.commit()
    return {"ok":True,"cancelling":bool(row["active_run"]),"state":row["state"]}

def delete_task(store, ident):
    get_task(store,ident)
    with store._write_lock:
        conn=store.conn
        if conn.execute("SELECT active_run FROM watch_tasks WHERE id=?",(ident,)).fetchone()[0]:
            raise WatchError("先取消正在运行的任务")
        for table in ("watch_notifications","watch_seen","watch_runs"):
            conn.execute(f"DELETE FROM {table} WHERE task_id=?",(ident,))
        conn.execute("DELETE FROM watch_tasks WHERE id=?",(ident,));conn.commit()

def recover(store, now=None):
    """Expired leases never replay the old run; next tick may make a fresh read."""
    now=int(time.time()) if now is None else int(now)
    with store._write_lock:
        conn=store.conn
        rows=conn.execute("SELECT id,active_run FROM watch_tasks WHERE active_run != '' AND lease_until <= ?",(now,)).fetchall()
        for r in rows:
            conn.execute("UPDATE watch_runs SET state='interrupted',finished_at=?,error='上次运行中断，未提交通知' WHERE id=? AND state='running'",(now,r["active_run"]))
            conn.execute("UPDATE watch_tasks SET active_run='',lease_until=0,state='interrupted',error='上次运行中断，未提交通知',cancel_requested=0,next_due=CASE WHEN enabled=1 THEN ? ELSE 0 END WHERE id=?",(now+15,r["id"]))
        conn.commit()
    return len(rows)

def claim(store,now=None):
    now=int(time.time()) if now is None else int(now)
    recover(store,now)
    with store._write_lock:
        conn=store.conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            row=conn.execute("SELECT * FROM watch_tasks WHERE active_run='' AND (manual_pending=1 OR (enabled=1 AND next_due>0 AND next_due<=?)) ORDER BY manual_pending DESC,next_due,id LIMIT 1",(now,)).fetchone()
            if not row: conn.commit();return None
            task=_decode(row);run_id=uuid.uuid4().hex
            next_due=now+task["interval_min"]*60 if task["enabled"] else 0
            conn.execute("UPDATE watch_tasks SET active_run=?,lease_until=?,last_attempt=?,next_due=?,state='running',manual_pending=0,cancel_requested=0,error='' WHERE id=?",
                         (run_id,now+LEASE_SECONDS,now,next_due,task["id"]))
            conn.execute("INSERT INTO watch_runs(id,task_id,started_at,state) VALUES(?,?,?,'running')",(run_id,task["id"],now))
            conn.commit()
            return {**task,"active_run":run_id,"last_attempt":now}
        except Exception:
            conn.rollback();raise

def _cancelled(store,task):
    row=store.conn.execute("SELECT active_run,cancel_requested FROM watch_tasks WHERE id=?",(task["id"],)).fetchone()
    return row is None or row["active_run"]!=task["active_run"] or bool(row["cancel_requested"])

def matching(store,task,now=None):
    now=int(time.time()) if now is None else int(now)
    cutoff=now-int(task["lookback_hours"])*3600
    where=["(COALESCE(i.published_at,0)>=? OR i.fetched_at>=?)","COALESCE(i.is_live,0)=0","COALESCE(i.author_only,0)=0",
           "COALESCE(m.hidden,0)=0","s.item_id IS NULL"]
    params=[task["id"],cutoff,cutoff]
    scope=[]
    if task["platforms"]:
        scope.append("i.platform IN ("+",".join("?" for _ in task["platforms"])+")");params.extend(task["platforms"])
    if task["source_ids"]:
        scope.append("(i.platform='rss' AND i.author_id IN ("+",".join("?" for _ in task["source_ids"])+"))");params.extend(task["source_ids"])
    if scope: where.append("("+" OR ".join(scope)+")")
    terms=task["terms"]
    if terms:
        clauses=[]
        for term in terms:
            safe=term.lower().replace("\\","\\\\").replace("%","\\%").replace("_","\\_")
            clauses.append("(lower(i.title) LIKE ? ESCAPE '\\' OR lower(i.text) LIKE ? ESCAPE '\\' OR lower(i.author) LIKE ? ESCAPE '\\')")
            params.extend(["%"+safe+"%"]*3)
        where.append("("+" OR ".join(clauses)+")")
    query="SELECT i.id,i.platform,i.author_id,i.author,i.title,i.text,i.url,i.published_at,i.fetched_at FROM items i LEFT JOIN item_marks m ON m.item_id=i.id LEFT JOIN watch_seen s ON s.item_id=i.id AND s.task_id=? WHERE "+" AND ".join(where)+" ORDER BY "+FRESH_KEY+" DESC,i.id DESC LIMIT 500"
    scored=[]
    for row in store.conn.execute(query,params):
        r=dict(row);score=store._hit_score(terms,r) if terms else 1
        if score>0: scored.append((score,r))
    scored.sort(key=lambda pair:-pair[0])
    rows=[]
    from .discovery import public_url, DiscoveryError
    for score,r in scored[:MAX_MATCH]:
        try: link=public_url(r["url"]) if r["url"] else ""
        except DiscoveryError: link=""
        rows.append({"id":r["id"],"title":r["title"][:200],"source":r["author"][:100] or r["platform"],
                     "platform":r["platform"],"published_at":r["published_at"],"excerpt":r["text"][:300],"url":link,"score":score})
    return rows

def finish(store,task,entries,error="",now=None,force_cancel=False,ai_summary=None):
    """Single atomic write of seen identifiers, run results, and notification."""
    now=int(time.time()) if now is None else int(now)
    with store._write_lock:
        conn=store.conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            row=conn.execute("SELECT active_run,cancel_requested FROM watch_tasks WHERE id=?",(task["id"],)).fetchone()
            if not row or row["active_run"]!=task["active_run"]:
                conn.rollback();return None
            stopped=bool(row["cancel_requested"]) or force_cancel
            if stopped: state="cancelled";entries=[];error="";ai_summary={}
            elif error: state="partial" if entries else "error"
            else: state="done" if entries else "no_updates"
            snapshots=entries[:MAX_DIGEST]
            summary=json.dumps(ai_summary or {},ensure_ascii=False)
            if entries:
                conn.executemany("INSERT OR IGNORE INTO watch_seen(task_id,item_id,seen_at) VALUES(?,?,?)",
                                 [(task["id"],e["id"],now) for e in entries])
                if task["notify"]:
                    conn.execute("INSERT OR IGNORE INTO watch_notifications(id,task_id,run_id,title,count,created_at,entries,ai_summary) VALUES(?,?,?,?,?,?,?,?)",
                                 (uuid.uuid4().hex,task["id"],task["active_run"],task["title"],len(entries),now,json.dumps(snapshots,ensure_ascii=False),summary))
            conn.execute("UPDATE watch_runs SET state=?,count=?,result=?,error=?,finished_at=?,ai_summary=? WHERE id=?",
                         (state,len(entries),json.dumps(snapshots,ensure_ascii=False),error[:400],now,summary,task["active_run"]))
            conn.execute("UPDATE watch_tasks SET state=?,error=?,last_success=CASE WHEN ? THEN ? ELSE last_success END,active_run='',lease_until=0,cancel_requested=0 WHERE id=?",
                         (state,error[:400],int(not error and not stopped),now,task["id"]))
            conn.commit();return {"state":state,"count":len(entries)}
        except Exception:
            conn.rollback();raise

def get_runs(store,ident,limit=20):
    get_task(store,ident)
    out=[]
    for row in store.conn.execute("SELECT * FROM watch_runs WHERE task_id=? ORDER BY started_at DESC,id DESC LIMIT ?",(ident,max(1,min(int(limit),50)))):
        d=dict(row);d["entries"]=json.loads(d.pop("result"));d["ai_summary"]=json.loads(d["ai_summary"]);out.append(d)
    return out

def notifications(store,limit=50):
    rows=[]
    for row in store.conn.execute("SELECT * FROM watch_notifications ORDER BY created_at DESC,id DESC LIMIT ?",(max(1,min(int(limit),100)),)):
        d=dict(row);d["entries"]=json.loads(d["entries"]);d["ai_summary"]=json.loads(d["ai_summary"]);rows.append(d)
    return {"unread":store.conn.execute("SELECT count(*) FROM watch_notifications WHERE read_at=0").fetchone()[0],"notifications":rows}

def read_notification(store,ident=None):
    with store._write_lock:
        if ident is None:
            store.conn.execute("UPDATE watch_notifications SET read_at=? WHERE read_at=0",(int(time.time()),))
        else:
            store.conn.execute("UPDATE watch_notifications SET read_at=? WHERE id=? AND read_at=0",(int(time.time()),ident))
        store.conn.commit()
    return {"ok":True}

class Scheduler:
    def __init__(self,store,interval=5):
        self.store=store;self.interval=interval
        self._stop=threading.Event();self._wake=threading.Event();self._thread=None
        self._tick_lock=threading.Lock()
    def start(self):
        if self._thread and self._thread.is_alive(): return
        self._stop.clear();self._thread=threading.Thread(target=self._loop,name="onefeed-watch",daemon=True);self._thread.start()
    def stop(self):
        self._stop.set();self._wake.set()
        if self._thread: self._thread.join(timeout=2)
    def wake(self): self._wake.set()
    def _loop(self):
        while not self._stop.is_set():
            try:
                from .harness import recover_runs
                recover_runs(self.store)
                if self.tick(): continue
            except Exception:
                # One task or malformed database row cannot take down OneFeed.
                pass
            self._wake.wait(self.interval);self._wake.clear()
    def tick(self,now=None):
        if not self._tick_lock.acquire(blocking=False): return None
        try:
            task=claim(self.store,now)
            if not task: return None
            failures=[]
            if task["refresh_rss"]:
                for sid in task["source_ids"]:
                    if self._stop.is_set():
                        # On shutdown do not complete a partial scan; expire the lease for safe retry.
                        self._interrupt(task);return {"state":"interrupted","count":0}
                    if _cancelled(self.store,task): return finish(self.store,task,[],now=now)
                    try:
                        source=rss.get_source(self.store,sid)
                        if task.get("refresh_fingerprints",{}).get(sid)!=_fingerprint(source):
                            failures.append("订阅授权发生变化，请重新编辑并确认任务");continue
                        result=rss.refresh(self.store,sid)
                        if not result["ok"]: failures.append("订阅刷新失败")
                    except rss.RSSError: failures.append("订阅未能刷新（停用、删除或冷却）")
            if self._stop.is_set():
                self._interrupt(task);return {"state":"interrupted","count":0}
            if _cancelled(self.store,task): return finish(self.store,task,[],now=now)
            try: entries=matching(self.store,task,now)
            except Exception:
                return finish(self.store,task,[],"本地检索失败",now)
            changed=any("授权" in f for f in failures)
            error=(f"{len(failures)} 个来源刷新失败，保留缓存"+("；订阅授权发生变化，请重新确认任务" if changed else "")) if failures else ""
            summary={}
            if task.get("ai_digest") and entries and not self._stop.is_set() and not _cancelled(self.store,task):
                from .watch_ai import summarize
                summary=summarize(task,entries)
            if self._stop.is_set():
                self._interrupt(task);return {"state":"interrupted","count":0}
            return finish(self.store,task,entries,error,now,ai_summary=summary)
        finally: self._tick_lock.release()
    def _interrupt(self,task):
        with self.store._write_lock:
            self.store.conn.execute("UPDATE watch_tasks SET lease_until=0 WHERE id=? AND active_run=?",(task["id"],task["active_run"]))
            self.store.conn.commit()
        recover(self.store)
