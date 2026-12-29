"""Public, bounded web discovery: no cookies, credentials, scripts or implicit subscriptions."""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import uuid
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urlencode, urljoin, urlsplit, unquote, parse_qsl
from . import rss, settings
from .service import demo_mode
from plugin_runtime.paths import state_root

CATALOG_URL = "https://docs.rsshub.app/routes.json"
SS_DOC = "https://docs.searxng.org/dev/search_api"
MAX_CATALOG = 15_000_000
CATALOG_TTL = 24 * 3600
_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
_SECRET = re.compile(r"(?i)(?:\b(?:token|password|passwd|secret|api[_ -]?key|authorization|cookie|bearer|sessionid|access[_ -]?key|signature)\s*[:=]|\b(?:sk|ghp|github_pat|xox[baprs])[-_][A-Za-z0-9_-]{8,}|[A-Za-z0-9_-]{40,}|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})")
_PRIVATE_NAME = re.compile(r"(?i)(?:\b(?:localhost|[^\s/]+\.local|[^\s/]+\.internal|[^\s/]+\.lan|[^\s/]+\.ts\.net)\b|\b\d{1,3}(?:\.\d{1,3}){3}\b|\[[0-9a-f:]+\])")
_LOCK = threading.Lock()
_CANDIDATES: dict[str, tuple[float, dict]] = {}
_CACHE_LOCK = threading.Lock()

class DiscoveryError(ValueError): pass

def _fail(message): raise DiscoveryError(message)

def public_query(value: str) -> str:
    q = str(value or "").strip()
    if not q or len(q) > 200 or _SECRET.search(q) or _PRIVATE_NAME.search(q) or re.search(r"(?<!\d)\d{10,15}(?!\d)",q) or "://" in q or "\\" in q or re.search(r"(?i)(?:[?&][\w-]+=|\b(?:file|smb|ssh):|\b[0-9a-f]{4}:)",q):
        _fail("联网搜索仅接受公开主题关键词；不要输入 URL、私网地址、凭据或个人敏感信息")
    return q

def redact_agent_message(message: str) -> str:
    # Keep user supplied secrets out of model prompts and persisted agent history.
    # Do not echo their values when denying discovery.
    def scrub_url(match):
        value=match.group(0)
        try: public_url(value)
        except DiscoveryError: return "[已隐藏私密地址]"
        return value
    out=re.sub(r"https?://[^\s<>\"'，。；、）]+",scrub_url,str(message))
    out=re.sub(r"(?i)\b(?:token|password|passwd|secret|api[_ -]?key|authorization|cookie|bearer|sessionid|access[_ -]?key|signature)\s*[:=]\s*[^\s,;，；]+","[已隐藏敏感信息]",out)
    out=re.sub(r"(?i)\bbearer\s+[A-Za-z0-9._~-]+","[已隐藏敏感信息]",out)
    out=_SECRET.sub("[已隐藏敏感信息]",out)
    out=_PRIVATE_NAME.sub("[已隐藏私网信息]",out)
    return out

def public_url(value: str) -> str:
    try: url = rss.normalized_url(value)
    except rss.RSSError as exc: _fail(str(exc))
    p = urlsplit(url)
    decoded=unquote(url)
    permitted_keys={"feed","format","type","rss","output","page","lang","id","uid","v","p","limit"}
    safe_query=all(k.lower() in permitted_keys and len(v)<=80 and not _SECRET.search(v)
                   for k,v in parse_qsl(p.query,keep_blank_values=True))
    if _SECRET.search(decoded) or _PRIVATE_NAME.search(p.hostname or "") or not safe_query or any(k in decoded.lower() for k in ("token=", "key=", "auth=", "cookie=", "secret=", "session=", "signature=", "password=")):
        _fail("此地址可能包含私网信息或凭据；请使用公开地址，私人订阅只能手工配置")
    return url

def safe_label(s, limit=180):
    value = rss.plain(s, limit)
    return "[可能包含敏感信息，已省略]" if _SECRET.search(value) else value

def _document(url, *, private=False, redirect=True, max_bytes=rss.MAX_BYTES, accept="", public_redirect=False):
    try:
        result = rss.fetch(url, private=private, redirect=redirect, max_bytes=max_bytes, meta=True, accept=accept, redirect_guard=public_url if public_redirect else None)
        data, _, _, final, content_type = result
        return data, final, content_type
    except rss.RSSError as exc: _fail(str(exc))

def _demo_search():
    return {"results":[{"title":"OneFeed Demo blog","url":"https://example.org/onefeed-blog","content":"Local RSS discovery demo"}]}

def web_search(query, conf=None):
    query=public_query(query)
    conf = conf or settings.load()
    endpoint = str(conf.get("web_search_url") or "")
    if demo_mode():
        raw = _demo_search()
    else:
        if not endpoint:
            _fail("没有配置联网搜索服务；请在订阅页配置 SearXNG，也可以直接提供公开网页地址")
        url = rss.normalized_url(endpoint)
        if urlsplit(url).query: _fail("搜索服务地址不能包含查询参数")
        path=urlsplit(url).path.rstrip("/")
        if not path.endswith("/search"): url=url.rstrip("/")+"/search"
        url += "?" + urlencode({"q":query,"format":"json","language":"all"})
        data, _, _ = _document(url, private=conf.get("web_search_private") is True, redirect=False, accept="application/json")
        try: raw=json.loads(data)
        except (ValueError, TypeError): _fail("搜索服务未返回 JSON，请确认实例已启用 format=json")
    if not isinstance(raw,dict) or not isinstance(raw.get("results"),list):
        _fail("搜索服务响应格式不正确")
    rows=[]
    for record in raw["results"][:20]:
        if not isinstance(record,dict): continue
        try: url=public_url(record.get("url") or "")
        except DiscoveryError: continue
        rows.append({"title":safe_label(record.get("title")),"url":url,"snippet":safe_label(record.get("content"),250)})
        if len(rows)>=6: break
    return {"ok":True,"provider":"SearXNG" if not demo_mode() else "offline-demo","query":query,"results":rows,"evidence":SS_DOC}

class _FeedLinks(HTMLParser):
    TYPES = {"application/rss+xml", "application/atom+xml", "application/feed+json", "application/json"}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[]
    def handle_starttag(self, tag, attrs):
        if tag != "link": return
        a=dict(attrs)
        if "alternate" in str(a.get("rel") or "").lower().split() and str(a.get("type") or "").lower().split(";")[0].strip() in self.TYPES:
            href=a.get("href")
            if href and len(self.links)<5: self.links.append(href)

def _record(url,title,count,evidence,kind="native",private=False):
    candidate={"id": uuid.uuid4().hex,"url":url,"title":safe_label(title) or urlsplit(url).hostname,"count":count,
               "evidence":evidence,"kind":kind,"verified_at":int(time.time()),"private_allowed":bool(private),"demo":demo_mode()}
    with _LOCK:
        now=time.time()
        for key,(created,_) in list(_CANDIDATES.items()):
            if now-created>900: del _CANDIDATES[key]
        if len(_CANDIDATES)>=100: del _CANDIDATES[next(iter(_CANDIDATES))]
        _CANDIDATES[candidate["id"]]=(now,candidate)
    return dict(candidate)

def candidate(ident):
    with _LOCK:
        row=_CANDIDATES.get(str(ident or ""))
        if not row or time.time()-row[0]>900: _fail("订阅候选已经失效，请重新验证")
        return dict(row[1])

def add_candidate(store, ident, group_name=""):
    row=candidate(ident)
    existing=next((r for r in rss.list_sources(store) if r["url"]==row["url"]),None)
    if existing: return {"ok":True,"duplicate":True,"source_id":existing["id"],"title":existing["title"]}
    result=rss.save_source(store,{"url":row["url"],"title":row["title"],"group_name":group_name,"private_allowed":row["private_allowed"]})
    return {"ok":True,"duplicate":False,"source_id":result["id"],"title":result["title"]}

def _verified(data, url, evidence, kind="native", private=False):
    try:
        items,title=rss.parse(data,{"id":"candidate","url":url,"title":""})
    except (rss.RSSError, ValueError, TypeError, AttributeError, UnicodeError): return None
    return _record(url,title,len(items),evidence,kind,private)

def _website(url):
    if demo_mode():
        if urlsplit(url).path.endswith(".xml"):
            return (_FIXTURES/"rss-demo.xml").read_bytes(),url,"application/rss+xml"
        if urlsplit(url).hostname=="example.org": return (_FIXTURES/"rss-discovery.html").read_bytes(),url,"text/html"
        return b"<!doctype html><html><head><title>Offline example without native feed</title></head></html>",url,"text/html"
    return _document(url, accept="application/rss+xml, application/atom+xml, application/feed+json, text/html, application/xml, text/xml, application/json", public_redirect=True)

def discover_feed(url):
    url=public_url(url)
    started=time.monotonic()
    data, final, mime = _website(url)
    final=public_url(final)
    result=_verified(data,final,{"type":"direct_feed","page":url})
    if result:
        return {"ok":True,"candidates":[result]}
    if not (mime.lower().startswith("text/html") or data.lstrip()[:16].lower().startswith((b"<html",b"<!doctype html"))):
        return {"ok":False,"candidates":[],"error":"该地址不是可解析的 RSS、Atom、JSON Feed 或 HTML 页面"}
    parser=_FeedLinks()
    parser.feed(data.decode("utf-8",errors="replace"))
    rows=[]; seen=set()
    for href in parser.links[:3]:
        if time.monotonic()-started>20: break
        try:
            target=public_url(urljoin(final,href))
            if target in seen: continue
            seen.add(target)
            raw,feed_url,_=_website(target)
            feed_url=public_url(feed_url)
            item=_verified(raw,feed_url,{"type":"html_alternate","page":final,"declared_feed":target})
            if item: rows.append(item)
        except DiscoveryError: continue
    return {"ok":bool(rows),"candidates":rows,"error":"" if rows else "网页未声明可验证的公开 Feed；可继续查询 RSSHub 官方路由"}

def _compact(raw):
    out=[]
    if not isinstance(raw,dict): _fail("官方路线目录格式错误")
    for namespace, group in raw.items():
        if not isinstance(group,dict) or not isinstance(group.get("routes"),dict): continue
        for template, entry in group["routes"].items():
            if not isinstance(entry,dict) or not str(template).startswith("/"+namespace): continue
            params=entry.get("parameters") or {}
            if not isinstance(params,dict): params={}
            radar=[]
            for rule in entry.get("radar") or []:
                if isinstance(rule,dict):
                    radar.extend({"source":str(s)[:300], "target":str(rule.get("target") or template)[:300]} for s in (rule.get("source") or [])[:8] if isinstance(s,str))
            features=entry.get("features") or {}
            out.append({"id":hashlib.sha256(template.encode()).hexdigest()[:20],"namespace":namespace,
                        "platform":safe_label(group.get("name")),"site":str(group.get("url") or "")[:250],
                        "template":template[:300],"name":safe_label(entry.get("name")),
                        "parameters":{str(k)[:50]:safe_label(v.get("description") if isinstance(v,dict) else v,250) for k,v in list(params.items())[:12]},
                        "example":str(entry.get("example") or "")[:300],"radar":radar[:10],
                        "require_config":bool(features.get("requireConfig")),"requires_browser":bool(features.get("requirePuppeteer")),
                        "source_path":str(entry.get("location") or "")[:200]})
    return out

def _catalog():
    if demo_mode():
        raw=json.loads((_FIXTURES/"rsshub-catalog-demo.json").read_text())
        return {"routes":_compact(raw),"fetched_at":0,"version":"offline-demo"}
    path=state_root()/"rsshub-route-index.json"
    with _CACHE_LOCK:
        old=None
        try:
            if path.stat().st_size < MAX_CATALOG:
                old=json.loads(path.read_text(encoding="utf-8"))
        except (OSError,ValueError): pass
        if isinstance(old,dict) and time.time()-old.get("fetched_at",0)<CATALOG_TTL:
            return old
        try:
            data,_,_ = _document(CATALOG_URL, redirect=False, max_bytes=MAX_CATALOG, accept="application/json")
            result={"routes":_compact(json.loads(data)),"fetched_at":int(time.time()),"version":hashlib.sha256(data).hexdigest()[:16]}
            if not result["routes"]: _fail("官方路线目录没有可用路由")
            path.parent.mkdir(parents=True,exist_ok=True)
            temp=path.with_suffix(".tmp");temp.write_text(json.dumps(result,ensure_ascii=False),encoding="utf-8");temp.replace(path)
            return result
        except (DiscoveryError,ValueError,OSError,TypeError):
            if isinstance(old,dict) and old.get("routes"): return {**old,"stale":True}
            _fail("暂无法读取 RSSHub 官方目录，且没有本地缓存")

_PARAM = re.compile(r"^:([A-Za-z_][A-Za-z0-9_]*)(\?)?$")
_VALUE = re.compile(r"^[A-Za-z0-9_.@~-]{1,100}$")
def _fill(template, params):
    result=[]
    for segment in template.split("/"):
        if not segment: continue
        m=_PARAM.fullmatch(segment)
        if m:
            value=params.get(m[1])
            if value and _VALUE.fullmatch(str(value)): result.append(quote(str(value),safe=""))
            elif not m[2]: return None
        elif re.search(r"[:*{}?]",segment): return None  # complex official patterns need manual evidence
        else: result.append(segment)
    return "/"+"/".join(result)

def _radar_values(url, rule, template):
    p=urlsplit(url)
    source=str(rule.get("source") or "")
    if "://" in source: return None
    domain,_,path=source.partition("/")
    if p.hostname.lower()!=domain.lower(): return None
    actual=p.path.strip("/").split("/") if p.path.strip("/") else []
    pattern=path.strip("/").split("/") if path.strip("/") else []
    values={}
    for i,seg in enumerate(pattern):
        m=_PARAM.fullmatch(seg)
        if i>=len(actual):
            if m and m[2]: continue
            return None
        if m and _VALUE.fullmatch(actual[i]): values[m[1]]=actual[i]
        elif seg!=actual[i]: return None
    if len(actual)>len(pattern): return None
    # Route template itself is official; never invent a replacement path.
    if _fill(template,values) is None: return None
    return values

def routes_lookup(query, url=""):
    q=public_query(query) if query else ""
    url=public_url(url) if url else ""
    if not q and not url: _fail("请输入平台名称、公开关键词或主页 URL")
    catalog=_catalog()
    host=urlsplit(url).hostname if url else ""
    tokens=re.findall(r"[a-z0-9_.-]+|[\u3400-\u9fff]+",q.lower())
    found=[]
    for route in catalog["routes"]:
        platform=(route["namespace"]+" "+route["platform"]+" "+route["site"]).lower()
        name=route["name"].lower()
        score=0
        if q:
            if q.lower() in platform: score+=8
            if q.lower() in name: score+=5
            score+=sum(3 if token in platform else 2 if token in name else 0 for token in tokens)
            if name and name.replace(" ","") in q.lower().replace(" ",""): score+=12
        values=None
        if url:
            for rule in route["radar"]:
                values=_radar_values(url,rule,route["template"])
                if values is not None:
                    score+=30;break
            site=str(route.get("site") or "").lower().split("/")[0]
            if host==site or (site and host.endswith("."+site)) or (site.startswith("www.") and (host==site[4:] or host.endswith("."+site[4:]))):
                score+=6
        if score:
            path=_fill(route["template"],values or {})
            found.append((score,{"id":route["id"],"platform":route["platform"],"name":route["name"],
                                 "template":route["template"],"parameters":route["parameters"],
                                 "derived_path":path,"matched_parameters":values or {},"require_config":route["require_config"],
                                 "requires_browser":route["requires_browser"],"official_source":CATALOG_URL,
                                 "matched_url":url if values is not None else ""}))
    found.sort(key=lambda p:-p[0])
    return {"ok":True,"routes":[x for _,x in found[:8]],"source":CATALOG_URL,"version":catalog["version"],"fetched_at":catalog["fetched_at"],"stale":bool(catalog.get("stale"))}

def verify_route(route, supplied=None, user_message="", conf=None):
    """Only use a route record returned by this run plus explicitly provided parameter values."""
    supplied=supplied or {}
    if not isinstance(supplied,dict): _fail("路由参数必须是对象")
    values=dict(route.get("matched_parameters") or {})
    for key,value in supplied.items():
        value=str(value)
        if key in values or key not in route.get("parameters",{}): _fail("不允许覆盖已匹配参数或使用未声明参数")
        if not _VALUE.fullmatch(value) or not re.search(r"(?<![A-Za-z0-9_.@~-])"+re.escape(value)+r"(?![A-Za-z0-9_.@~-])",user_message):
            _fail("路由参数缺少用户提供的明确证据，请提供博主公开主页或准确 ID")
        values[key]=value
    path=_fill(route["template"],values)
    if not path: _fail("官方路由缺少必要参数或使用复杂规则；请提供公开主页/ID")
    conf=conf or settings.load()
    hub=rss.normalized_url(str(conf.get("rsshub_url") or rss.DEFAULT_RSSHUB))
    if urlsplit(hub).query: _fail("RSSHub 实例地址不能包含查询参数")
    url=rss.normalized_url("rsshub://"+path.lstrip("/"), hub)
    private=conf.get("rsshub_private") is True
    evidence={"type":"rsshub_official","catalog":CATALOG_URL,"template":route["template"],"path":path,"matched_url":route.get("matched_url","")}
    if demo_mode():
        data=(_FIXTURES/"rss-demo.xml").read_bytes()
    else:
        # Do not forward to any other origin; exact configured instance and official path.
        data,_,_=_document(url, private=private, redirect=False, accept="application/rss+xml, application/atom+xml, application/feed+json")
    result=_verified(data,url,evidence,"rsshub",private)
    if not result: _fail("此实例未返回有效 Feed，可能需要站点配置、已受限或暂时不可用")
    return {"ok":True,"candidates":[result]}
