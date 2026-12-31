"""Safe plugin design assistant: local offline fixture scaffolds, never install/execute code."""
from __future__ import annotations
import hashlib
import io
import json
import re
import time
import uuid
import zipfile
from .discovery import public_url, DiscoveryError
from .rss import plain
from plugin_runtime.manifest import validate_manifest
from plugin_runtime.host import to_item

SCHEMA="""
CREATE TABLE IF NOT EXISTS plugin_drafts(
 id TEXT PRIMARY KEY, plugin_id TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
 homepage TEXT NOT NULL, files TEXT NOT NULL, created_at INTEGER NOT NULL
);
"""
class DraftError(ValueError):pass

def build(title,homepage,plugin_id=""):
    title=plain(title,100)
    if not title:raise DraftError("插件名称不能为空")
    try: url=public_url(homepage)
    except DiscoveryError as exc: raise DraftError(str(exc)) from None
    raw=str(plugin_id or "").strip().lower()
    if raw and not re.fullmatch(r"[a-z][a-z0-9-]{1,25}",raw):raise DraftError("插件 ID 需小写字母、数字、连字符")
    ident=raw if raw.startswith("draft-") else "draft-"+(raw or hashlib.sha256(url.encode()).hexdigest()[:12])
    if len(ident)>32: raise DraftError("插件 ID 过长")
    manifest={"schemaVersion":1,"id":ident,"name":title+"（草稿）","version":"0.1.0",
              "minHostVersion":"0.2.0","entry":"index.js","description":"离线示例草稿，不采集真实数据",
              "homepage":url,"capabilities":[],"kinds":["article"],
              "feeds":[{"id":"sample","name":"离线样例","requiresAuth":False,"personalized":False}]}
    sample={"native_id":"fixture-1","kind":"article","title":"离线示例（不是实际网站内容）",
            "text":"此条目是生成的测试样例，用于核对 RawItem 映射。人工接入站点官方公开数据接口后方可使用。",
            "author":{"name":title},"url":url,"published_at":0,"stats":{}}
    # No model-produced code is interpolated except JSON-encoded data literals.
    items=json.dumps([sample],ensure_ascii=True)
    js="// 离线 fixture；不调用网络、浏览器、CLI，不执行外部脚本。\nconst ITEMS = "+items+";\nmodule.exports = { async pull(ctx, {limit}) { return {items: ITEMS.slice(0, Math.max(0, Math.min(1, Number(limit)||1))), next: null}; } };\n"
    readme="# "+title+" — OneFeed 插件草稿\n\n目标公开网站："+url+"\n\n这不是可用的实际采集器。先检查站点是否有原生 RSS 或官方 RSSHub 路由；否则研究官方公开 API、使用条款、限流和许可。\n\n- 此草稿只返回内置 fixture，无 HTTP / browser / CLI 权限。\n- 审核 plugin.json 与 index.js，再按宿主文档补齐只读 adapter。\n- 为真实能力重新申请授权，使用 QuickJS worker 隔离测试；先测试失败、限流、去重、空数据。\n- 不执行第三方网页或模型生成的 JavaScript；不安装此草稿，不覆盖现有插件。\n"
    files={"plugin.json":json.dumps(manifest,ensure_ascii=False,indent=2)+"\n","index.js":js,
           "fixture.json":json.dumps([sample],ensure_ascii=False,indent=2)+"\n","README.md":readme}
    return {"plugin_id":ident,"title":title,"homepage":url,"files":files}

def verify(draft):
    """Check known scaffold equality and real host manifest/RawItem normalization, no eval."""
    expected=build(draft["title"],draft["homepage"],draft["plugin_id"])
    if draft["files"]!=expected["files"]:raise DraftError("草稿不符合固定离线模板，拒绝验证或执行")
    manifest=json.loads(draft["files"]["plugin.json"]);errors=validate_manifest(manifest)
    if manifest["capabilities"] or errors:raise DraftError("清单检查失败或请求了额外权限")
    for raw in json.loads(draft["files"]["fixture.json"]):
        item=to_item(draft["plugin_id"],raw)
        if not item.id or not item.title or item.platform!=draft["plugin_id"]:raise DraftError("RawItem 映射验证失败")
    return {"ok":True,"manifest":"通过宿主真实校验","raw_item":"通过宿主真实映射","capabilities":[],"executed":False,
            "note":"未进行真实网站采集，未安装、未执行 JavaScript；需人工开发及审核后隔离测试"}

def save(store,title,homepage,plugin_id=""):
    draft=build(title,homepage,plugin_id);verify(draft)
    with store._write_lock:
        conn=store.conn
        if conn.execute("SELECT count(*) FROM plugin_drafts").fetchone()[0]>=30:raise DraftError("草稿数量达到上限")
        if conn.execute("SELECT 1 FROM plugins WHERE id=?",(draft["plugin_id"],)).fetchone():raise DraftError("插件 ID 已被安装插件占用")
        if conn.execute("SELECT 1 FROM plugin_drafts WHERE plugin_id=?",(draft["plugin_id"],)).fetchone():raise DraftError("草稿 ID 已存在，不覆盖")
        ident=uuid.uuid4().hex
        conn.execute("INSERT INTO plugin_drafts(id,plugin_id,title,homepage,files,created_at) VALUES(?,?,?,?,?,?)",
                     (ident,draft["plugin_id"],draft["title"],draft["homepage"],json.dumps(draft["files"],ensure_ascii=False),int(time.time())))
        conn.commit()
    return get(store,ident)

def get(store,ident):
    row=store.conn.execute("SELECT * FROM plugin_drafts WHERE id=?",(ident,)).fetchone()
    if not row:raise DraftError("草稿不存在")
    draft=dict(row);draft["files"]=json.loads(draft["files"])
    # Persist normalized identity for verification.
    draft["title"]=plain(draft["title"],100);draft["homepage"]=public_url(draft["homepage"])
    return draft

def list_drafts(store):
    return [dict(r) for r in store.conn.execute("SELECT id,plugin_id,title,homepage,created_at FROM plugin_drafts ORDER BY created_at DESC,id")]

def delete(store,ident):
    get(store,ident)
    with store._write_lock:
        store.conn.execute("DELETE FROM plugin_drafts WHERE id=?",(ident,));store.conn.commit()
    return {"ok":True}

def archive(store,ident):
    draft=get(store,ident);verify(draft)
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,content in draft["files"].items():z.writestr(draft["plugin_id"]+"/"+name,content)
    return draft["plugin_id"]+".zip",buffer.getvalue()
