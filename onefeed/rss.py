"""Built-in subscriptions. No plugin runtime, cookies, proxies or implicit refresh."""
from __future__ import annotations
import hashlib
import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
import threading
import queue
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlunsplit, urljoin, quote
from xml.etree import ElementTree as ET
from models import Item
from . import __version__

SCHEMA = """
CREATE TABLE IF NOT EXISTS rss_sources (
 id TEXT PRIMARY KEY, url TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
 group_name TEXT NOT NULL DEFAULT '', enabled INTEGER NOT NULL DEFAULT 1,
 etag TEXT NOT NULL DEFAULT '', modified TEXT NOT NULL DEFAULT '',
 last_attempt INTEGER NOT NULL DEFAULT 0, last_success INTEGER NOT NULL DEFAULT 0,
 error TEXT NOT NULL DEFAULT '', private_allowed INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_items_rss_source ON items(platform,author_id,published_at);
"""
MAX_BYTES = 2_000_000
MAX_ITEMS = 100
MAX_SOURCES = 200
DEFAULT_RSSHUB = "https://rsshub.app"
_LOCK = threading.Lock()

class RSSError(ValueError): pass

def normalized_url(value: str, hub: str = DEFAULT_RSSHUB) -> str:
    value = str(value or "").strip()
    if value.startswith("rsshub://"):
        route = value[len("rsshub://"):].lstrip("/")
        base = normalized_url(hub)
        if urlsplit(base).query or not route:
            raise RSSError("RSSHub 路径或实例地址无效")
        value = base.rstrip("/") + "/" + route
    if len(value) > 2048 or any(ord(c) <= 32 or ord(c) == 127 for c in value):
        raise RSSError("订阅地址无效")
    try:
        p = urlsplit(value)
        port = p.port
        if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
            raise ValueError()
        host = p.hostname.encode("idna").decode("ascii").lower()
        if "%" in host or "\\" in value:
            raise ValueError()
        authority = f"[{host}]" if ":" in host else host
        if port is not None and (port != (443 if p.scheme == "https" else 80)):
            authority += f":{port}"
        return urlunsplit((p.scheme, authority, quote(p.path or "/", safe="/%:@!$&'()*+,;=-._~"), quote(p.query, safe="/%:@!$&'()*+,;=?-._~"), ""))
    except (ValueError, UnicodeError):
        raise RSSError("只支持有效的 HTTP(S) 订阅地址，禁止 URL 用户名密码") from None

_PRIVATE_NETS = tuple(ipaddress.ip_network(x) for x in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "fc00::/7"))
_DNS_SLOTS = threading.BoundedSemaphore(4)

def _safe_ips(host: str, port: int, private: bool = False):
    # getaddrinfo has no portable timeout. Bound both the wait and lingering DNS workers.
    if not _DNS_SLOTS.acquire(blocking=False):
        raise RSSError("DNS 正忙，请稍后")
    results = queue.Queue(1)
    def resolve():
        try:
            results.put(socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))
        except OSError:
            results.put(None)
        finally:
            _DNS_SLOTS.release()
    threading.Thread(target=resolve, daemon=True).start()
    try:
        addresses = results.get(timeout=5)
    except queue.Empty:
        raise RSSError("DNS 解析超时") from None
    if not addresses:
        raise RSSError("DNS 解析失败")
    for _, _, _, _, sockaddr in addresses:
        ip = ipaddress.ip_address(sockaddr[0])
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        allowed_private = private and any(ip in n for n in _PRIVATE_NETS)
        if not ip.is_global and not allowed_private:
            raise RSSError("DNS 指向非授权地址，订阅被阻止")
        if ip.is_multicast or ip.is_reserved or ip.is_link_local or ip.is_loopback or ip.is_unspecified:
            raise RSSError("DNS 指向禁止访问的地址")
    return addresses


def fetch(url: str, etag: str = "", modified: str = "", private: bool = False, *,
          max_bytes: int = MAX_BYTES, meta: bool = False, redirect: bool = True, accept: str = "", redirect_guard=None):
    """Pin socket to checked IP; TLS still verifies requested hostname. No redirect to private."""
    deadline = time.monotonic() + 15
    initial = normalized_url(url)
    current = initial
    for hop in range(4):
        p = urlsplit(current)
        port = p.port or (443 if p.scheme == "https" else 80)
        addresses = _safe_ips(p.hostname, port, private and hop == 0 and current == initial)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RSSError("请求超时")
        conn = (http.client.HTTPSConnection(p.hostname, port, context=ssl.create_default_context(), timeout=min(remaining, 8))
                if p.scheme == "https" else http.client.HTTPConnection(p.hostname, port, timeout=min(remaining, 8)))
        def connect_pinned(_addr, timeout=None, source_address=None):
            last = None
            for family, kind, proto, _, addr in addresses:
                sock = socket.socket(family, kind, proto)
                try:
                    sock.settimeout(min(8, max(.1, deadline - time.monotonic())))
                    sock.connect(addr)
                    return sock
                except OSError as exc:
                    last = exc
                    sock.close()
            raise OSError("连接失败") from last
        conn._create_connection = connect_pinned
        headers = {"User-Agent": f"OneFeed/{__version__} RSS", "Accept": accept or "application/rss+xml, application/atom+xml, application/feed+json, application/xml, text/xml, application/json", "Accept-Encoding": "identity"}
        if hop == 0:
            if etag and "\r" not in etag and "\n" not in etag: headers["If-None-Match"] = etag
            if modified and "\r" not in modified and "\n" not in modified: headers["If-Modified-Since"] = modified
        try:
            conn.request("GET", p.path + ("?" + p.query if p.query else ""), headers=headers)
            response = conn.getresponse()
            if response.status in (301,302,303,307,308):
                if not redirect: raise RSSError("此服务不允许重定向")
                location = response.getheader("Location")
                if not location: raise RSSError("重定向无目标")
                target = normalized_url(urljoin(current, location))
                if redirect_guard is not None: target = redirect_guard(target)
                if p.scheme == "https" and urlsplit(target).scheme != "https":
                    raise RSSError("禁止 HTTPS 降级重定向")
                current = target
                continue
            if response.status == 304:
                result = (None, etag, modified)
                return (*result, current, response.getheader("Content-Type", "")) if meta else result
            if response.status != 200:
                raise RSSError(f"HTTP {response.status}")
            if response.getheader("Content-Encoding", "identity").lower() not in ("identity", ""):
                raise RSSError("不支持压缩响应")
            data = bytearray()
            while len(data) <= max_bytes:
                if time.monotonic() > deadline: raise RSSError("请求超时")
                chunk = response.read1(min(65536, max_bytes+1-len(data)))
                if not chunk: break
                data.extend(chunk)
            if len(data) > max_bytes: raise RSSError("响应超过大小限制")
            result = (bytes(data), (response.getheader("ETag") or "")[:512], (response.getheader("Last-Modified") or "")[:128])
            return (*result, current, response.getheader("Content-Type", "")) if meta else result
        except (OSError, http.client.HTTPException, UnicodeError, ValueError) as exc:
            if isinstance(exc, RSSError): raise
            raise RSSError("订阅网络请求失败") from None
        finally:
            conn.close()
    raise RSSError("重定向次数过多")

class _Plain(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip = 0
    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "iframe", "object", "template"): self.skip += 1
        elif not self.skip and tag in ("p", "div", "br", "li", "blockquote", "h1", "h2", "h3"): self.parts.append("\n")
    def handle_endtag(self, tag):
        if tag in ("script", "style", "iframe", "object", "template"): self.skip = max(0, self.skip - 1)
    def handle_data(self, data):
        if not self.skip: self.parts.append(data)

def plain(value, limit=24000):
    parser = _Plain()
    parser.feed(str(value or "")[:MAX_BYTES])
    return " ".join("".join(parser.parts).split())[:limit]

def xml(data):
    if len(data) > MAX_BYTES or re.search(br"<!\s*(DOCTYPE|ENTITY)", data, re.I) or b"\0" in data:
        raise RSSError("禁止 DTD/实体或超限 XML")
    try: return ET.fromstring(data)
    except ET.ParseError: raise RSSError("XML 格式无效") from None

def _name(node): return node.tag.rsplit("}",1)[-1].lower()
def _children(node, *names): return [x for x in node if _name(x) in names]
def _field(node, *names):
    for name in names:
        for x in _children(node, name):
            return "".join(x.itertext()).strip()
    return ""
def _date(value):
    if not value: return 0
    try:
        try: dt = datetime.fromisoformat(str(value).replace("Z","+00:00"))
        except ValueError: dt = parsedate_to_datetime(str(value))
        return max(0, int(dt.replace(tzinfo=dt.tzinfo or timezone.utc).timestamp()))
    except (ValueError, TypeError, OverflowError): return 0
def _article_url(base, url):
    try:
        resolved = normalized_url(urljoin(base, url)) if url else ""
        p = urlsplit(resolved)
        # Subscription address and query credentials must not become item links.
        if resolved == base or re.search(r"(?i)(?:token|secret|key|password|auth|signature)=", p.query): return ""
        return resolved
    except RSSError: return ""

def parse(data: bytes, source: dict):
    if len(data) > MAX_BYTES: raise RSSError("响应超过大小限制")
    base = source["url"]
    rows = []
    if data.lstrip().startswith(b"{"):
        try: feed = json.loads(data)
        except (ValueError, UnicodeError): raise RSSError("JSON Feed 格式无效") from None
        if not isinstance(feed, dict) or not str(feed.get("version","")).startswith("https://jsonfeed.org/version/") or not isinstance(feed.get("items"), list):
            raise RSSError("不是 JSON Feed")
        title = plain(feed.get("title"),160)
        for e in feed["items"][:MAX_ITEMS]:
            if isinstance(e, dict):
                rows.append((e.get("id"),e.get("url") or e.get("external_url"),e.get("title"),e.get("content_text") or e.get("content_html") or e.get("summary"),e.get("date_published") or e.get("date_modified")))
    else:
        root = xml(data)
        kind = _name(root)
        channel = next(iter(_children(root,"channel")), root)
        if kind not in ("rss","rdf","feed"):
            raise RSSError("不是 RSS 或 Atom")
        title = plain(_field(channel,"title"),160)
        entries = _children(root if kind in ("feed","rdf") else channel, "entry", "item")
        for e in entries[:MAX_ITEMS]:
            link = _field(e,"link")
            if kind == "feed":
                link = next((x.get("href","") for x in _children(e,"link") if x.get("rel","alternate")=="alternate"),"")
            rows.append((_field(e,"guid","id"),link,_field(e,"title"),_field(e,"encoded","content","description","summary"),_field(e,"published","pubdate","updated","date")))
    out = {}
    source_title = title if source["title"] == urlsplit(base).hostname and title else source["title"] or title or "RSS"
    for guid, link, text_title, body, date in rows:
        url = _article_url(base, str(link or ""))
        body, text_title = plain(body), plain(text_title,300)
        if not (text_title or body or url): continue
        key = str(guid or url or (text_title+"\n"+body))
        digest = hashlib.sha256(key.encode()).hexdigest()[:32]
        ident = source["id"] + ":" + digest
        out[ident] = Item(id="rss:"+ident, platform="rss", raw_id=ident, kind="article", title=text_title or body[:100] or "无标题",
                          text=body, author=source_title, author_id=source["id"], url=url,
                          published_at=_date(date), extra={"source_id": source["id"], "source_title": source_title})
    return list(out.values()), title

def list_sources(store, public=False):
    rows = [dict(r) for r in store.conn.execute("""SELECT s.*, (SELECT count(*) FROM items WHERE platform='rss' AND author_id=s.id) AS count FROM rss_sources s ORDER BY group_name,title,id""")]
    for row in rows:
        row.pop("etag"); row.pop("modified")
        row["enabled"] = bool(row["enabled"])
        row["private_allowed"] = bool(row["private_allowed"])
        if public: row.pop("url")
    return rows

def get_source(store, ident):
    row = store.conn.execute("SELECT * FROM rss_sources WHERE id=?", (ident,)).fetchone()
    if not row: raise RSSError("订阅不存在")
    return dict(row)

def save_source(store, data, ident=None):
    old = get_source(store,ident) if ident else {}
    url = normalized_url(data.get("url",old.get("url","")),data.get("hub",DEFAULT_RSSHUB))
    title = plain(data.get("title",old.get("title","")),160)
    group = plain(data.get("group_name",old.get("group_name","")),100)
    private = data.get("private_allowed") is True if url != old.get("url") else data.get("private_allowed", bool(old.get("private_allowed"))) is True
    enabled = bool(data.get("enabled",old.get("enabled",True)))
    with store._write_lock:
        conn = store.conn
        duplicate = conn.execute("SELECT id FROM rss_sources WHERE url=?", (url,)).fetchone()
        if duplicate and duplicate["id"] != ident: raise RSSError("该地址已经订阅")
        if ident:
            if url != old["url"]:
                conn.execute("UPDATE rss_sources SET etag='',modified='',last_attempt=0,last_success=0,error='' WHERE id=?", (ident,))
            conn.execute("UPDATE rss_sources SET url=?,title=?,group_name=?,enabled=?,private_allowed=? WHERE id=?", (url,title or urlsplit(url).hostname,group,int(enabled),int(private),ident))
        else:
            if conn.execute("SELECT count(*) FROM rss_sources").fetchone()[0] >= MAX_SOURCES: raise RSSError("订阅数量达到上限")
            ident = hashlib.sha256(url.encode()).hexdigest()[:24]
            conn.execute("INSERT INTO rss_sources(id,url,title,group_name,enabled,private_allowed) VALUES(?,?,?,?,?,?)", (ident,url,title or urlsplit(url).hostname,group,int(enabled),int(private)))
        conn.commit()
    return next(r for r in list_sources(store) if r["id"] == ident)

def delete_source(store, ident):
    # Do not delete article history, marks, or summaries.
    get_source(store,ident)
    with store._write_lock:
        store.conn.execute("DELETE FROM rss_sources WHERE id=?", (ident,))
        store.conn.commit()

def refresh(store, ident, fetcher=None):
    from .service import demo_mode
    if not _LOCK.acquire(blocking=False): raise RSSError("已有订阅正在刷新，请稍后")
    try:
        source = get_source(store,ident)
        if not source["enabled"]: raise RSSError("订阅已停用")
        if time.time() - source["last_attempt"] < 15: raise RSSError("刷新过于频繁，请稍后")
        now = int(time.time())
        try:
            if demo_mode():
                from pathlib import Path
                data = (Path(__file__).resolve().parents[1]/"fixtures"/"rss-demo.xml").read_bytes()
                etag, modified = "", ""
            else:
                data, etag, modified = (fetcher or fetch)(source["url"], source["etag"],source["modified"],bool(source["private_allowed"]))
            items = []
            title = ""
            if data is not None:
                items, title = parse(data,source)
                if get_source(store,ident)["url"] != source["url"]:
                    raise RSSError("订阅地址已更改，本次刷新已取消")
                store.upsert_items(items,preserve_hidden=True)
                try:
                    from . import smart
                    smart.cluster(store)
                except Exception:
                    pass
            with store._write_lock:
                store.conn.execute("UPDATE rss_sources SET last_attempt=?,last_success=?,etag=?,modified=?,error='' WHERE id=? AND url=?", (now,now,etag,modified,ident,source["url"]))
                if title and source["title"] == urlsplit(source["url"]).hostname:
                    store.conn.execute("UPDATE rss_sources SET title=? WHERE id=? AND url=? AND title=?", (title,ident,source["url"],source["title"]))
                store.conn.commit()
            return {"ok":True,"count":len(items),"not_modified":data is None}
        except Exception as exc:
            error = str(exc) if isinstance(exc,RSSError) else "订阅刷新失败"
            with store._write_lock:
                store.conn.execute("UPDATE rss_sources SET last_attempt=?,error=? WHERE id=? AND url=?", (now,error,ident,source["url"]))
                store.conn.commit()
            return {"ok":False,"error":error,"count":0}
    finally: _LOCK.release()

def opml_preview(data):
    root = xml(data.encode() if isinstance(data,str) else data)
    if _name(root) != "opml": raise RSSError("不是 OPML 文档")
    body = next(iter(_children(root,"body")), None)
    if body is None: raise RSSError("OPML 缺少 body")
    rows, seen = [], set()
    stack = [(body, "",0)]
    while stack:
        node, group, depth = stack.pop()
        if depth > 15: raise RSSError("OPML 分组太深")
        for e in reversed(_children(node,"outline")):
            name = plain(e.get("title") or e.get("text"),160)
            url = e.get("xmlUrl") or e.get("xmlurl")
            if url:
                try: url = normalized_url(url)
                except RSSError: raise RSSError("OPML 包含无效订阅地址") from None
                if url not in seen:
                    seen.add(url); rows.append({"url":url,"title":name,"group_name":group})
                    if len(rows)>MAX_SOURCES: raise RSSError("OPML 订阅数超过上限")
            else:
                stack.append((e, " / ".join(x for x in (group,name) if x)[:100],depth+1))
    return rows

def opml_export(store):
    root = ET.Element("opml",version="2.0")
    head = ET.SubElement(root,"head")
    ET.SubElement(head,"title").text = "OneFeed"
    body = ET.SubElement(root,"body")
    groups = {}
    for r in list_sources(store):
        parent = body
        if r["group_name"]:
            if r["group_name"] not in groups:
                groups[r["group_name"]] = ET.SubElement(body,"outline",text=r["group_name"],title=r["group_name"])
            parent = groups[r["group_name"]]
        ET.SubElement(parent,"outline",type="rss",text=r["title"],title=r["title"],xmlUrl=r["url"])
    return ET.tostring(root, encoding="unicode", xml_declaration=True)
