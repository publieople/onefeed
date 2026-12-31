"""Offline native RSS acceptance; no external network, accounts or models."""
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
import socket
import time
from fastapi.testclient import TestClient
from onefeed import rss, actions
from onefeed.store import Store
from onefeed.app import create_app

RSS = b"""<rss version="2.0"><channel><title>Testing</title>
<item><guid>item-a</guid><title>Python</title><link>https://example.org/a</link>
<description><![CDATA[<p>hello</p><script>malicious</script>]]></description>
<pubDate>Tue, 29 Dec 2026 12:00:00 GMT</pubDate></item>
<item><guid>item-a</guid><title>Python updated</title><link>https://example.org/a</link><description>hello</description></item>
</channel></rss>"""
ATOM = b'<feed xmlns="http://www.w3.org/2005/Atom"><title>Atom</title><entry><id>atom</id><title>Atom item</title><link rel="alternate" href="https://example.org/b"/><content type="html">&lt;b&gt;text&lt;/b&gt;&lt;script&gt;malicious&lt;/script&gt;</content><updated>2026-12-29T00:00:00Z</updated></entry></feed>'
JSON = b'{"version":"https://jsonfeed.org/version/1.1","title":"JSON","items":[{"id":"json","url":"https://example.org/c","title":"JSON item","content_html":"<p>json</p><script>malicious</script>"}]}'
OPML = '<opml version="2.0"><body><outline text="News"><outline text="News feed" xmlUrl="https://example.org/news.xml"/></outline></body></opml>'

def blocked(fn, *args):
    try: fn(*args)
    except rss.RSSError: return
    raise AssertionError("unsafe request accepted")

def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with patch.dict(os.environ, {"ONEFEED_HOME": tmp, "ONEFEED_DEMO":"0"}):
            store = Store(root/"db.sqlite")
            source = rss.save_source(store, {"url":"https://example.org/feed?token=TESTSECRET", "title":"Testing", "group_name":"Tech"})
            ident = source["id"]
            assert rss.normalized_url("rsshub://telegram/channel/example") == "https://rsshub.app/telegram/channel/example"
            blocked(rss.normalized_url, "https://user:password@example.org/")
            assert len(rss.parse(RSS, source)[0])==1
            assert rss.parse(ATOM,source)[0][0].text=="text"
            assert rss.parse(JSON,source)[0][0].text=="json"
            blocked(rss.xml, b'<!DOCTYPE rss [<!ENTITY x SYSTEM "file:///etc/passwd">]><rss>&x;</rss>')
            blocked(rss.xml, b'<rss>' + b'x'*rss.MAX_BYTES + b'</rss>')
            for addr in ("127.0.0.1","169.254.169.254","10.0.0.1","100.64.0.1","::1"):
                result = [(socket.AF_INET6 if ":" in addr else socket.AF_INET,socket.SOCK_STREAM,0,"",(addr,443))]
                with patch.object(socket,"getaddrinfo",return_value=result):
                    blocked(rss._safe_ips,"test",443)
            # The network client revalidates each redirect and passes vetted addresses
            # into its pinned connection factory, not the original hostname.
            dns_calls=[]
            def fake_dns(host,port,**kw):
                dns_calls.append(host)
                ip="93.184.216.34" if host=="public.example" else "10.1.2.3"
                return [(socket.AF_INET,socket.SOCK_STREAM,0,"",(ip,port))]
            class Redirect:
                status=302
                def getheader(self,k,default=None): return "http://priv.example/admin" if k=="Location" else default
            class Connection:
                def __init__(self,*args,**kwargs): pass
                def request(self,*args,**kw): pass
                def getresponse(self): return Redirect()
                def close(self): pass
            with patch.object(socket,"getaddrinfo",side_effect=fake_dns), patch.object(rss.http.client,"HTTPConnection",Connection):
                blocked(rss.fetch,"http://public.example/feed")
                assert dns_calls==["public.example","priv.example"]
            assert rss.refresh(store,ident,lambda *_:(RSS,'"etag"',"date"))["ok"]
            assert store.count("rss")==1
            assert store.page(source_id=ident)[0][0]["title"]=="Python updated"
            rows=store.search_items(terms=["Python"],source_id=ident)
            assert len(rows)==1
            item_id=rows[0]["id"];store.mark_item(item_id,saved=True)
            store.conn.execute("UPDATE rss_sources SET last_attempt=0");store.conn.commit()
            def conditional(url,etag,modified,private):
                assert etag=='"etag"' and modified=="date"
                return None,etag,modified
            assert rss.refresh(store,ident,conditional)["not_modified"]
            assert store.get_mark(item_id)["saved"]
            store.conn.execute("UPDATE rss_sources SET last_attempt=0");store.conn.commit()
            assert not rss.refresh(store,ident,lambda *_: (_ for _ in ()).throw(rss.RSSError("offline")))["ok"]
            assert store.count("rss")==1
            tools=actions.Ctx(store)
            assert "TESTSECRET" not in str(actions.call(tools,"list_sources",{}))
            assert actions.call(tools,"search_items",{"source_id":ident,"terms":["Python"]})["count"]==1
            try: actions.call(tools,"refresh_source",{"source_id":ident})
            except actions.ConfirmRequired: pass
            else: raise AssertionError("agent refresh without confirmation")
            # Run the actual typed Agent tool loop with a local scripted model.
            from pydantic_ai.messages import ModelResponse, ToolCallPart, ToolReturnPart
            from pydantic_ai.models.function import FunctionModel
            from onefeed import agent_runtime as runtime
            def scripted(messages, info):
                returned = [p for m in messages for p in getattr(m,"parts",[]) if isinstance(p,ToolReturnPart)]
                if not returned: return ModelResponse(parts=[ToolCallPart("list_sources",{})])
                if len(returned)==1: return ModelResponse(parts=[ToolCallPart("search_items",{"source_id":ident,"terms":["Python"]})])
                return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name,{"reply":"found","picks":[{"id":item_id,"reason":"RSS source"}]})])
            result=runtime.run(store,"查这个订阅",chain=[{"model":"stub"}],model=FunctionModel(scripted),timeout=15)
            assert result["engine"]=="agent" and result["count"]==1 and result["plan"]["source_id"]==ident
            def request_mark(messages,info):
                returned=[p for m in messages for p in getattr(m,"parts",[]) if isinstance(p,ToolReturnPart)]
                if not returned: return ModelResponse(parts=[ToolCallPart("mark_read",{"ids":[item_id],"state":"read"})])
                return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name,{"reply":"done","picks":[]})])
            for allow in (False,True):
                running=runtime.start(store,"标为已读",chain=[{"model":"stub"}],model=FunctionModel(request_mark),timeout=20)
                run_id=running["run_id"]
                for _ in range(100):
                    events=store.get_agent_run(run_id)["events"]
                    confirm=next((e for e in events if e["kind"]=="need_confirm"),None)
                    if confirm: break
                    time.sleep(.05)
                assert confirm, "confirmation missing"
                assert runtime.resolve_confirm(run_id,confirm["data"]["confirm_id"],allow)
                for _ in range(100):
                    if store.get_agent_run(run_id)["status"] not in ("running","queued"): break
                    time.sleep(.05)
                assert store.get_mark(item_id)["read"] is allow
            assert rss.opml_preview(OPML)[0]["group_name"]=="News"
            assert rss.opml_preview(rss.opml_export(store))[0]["group_name"]=="Tech"
            client=TestClient(create_app(store,root/"plugins"))
            with patch.object(rss,"fetch",side_effect=AssertionError("unexpected fetch")),patch.dict(os.environ,{"ONEFEED_DEMO":"1"}):
                assert client.post("/api/rss/opml/preview",json={"opml":OPML}).json()["sources"][0]["existing"] is False
                assert client.post("/api/rss/opml/import",json={"opml":OPML}).json()["imported"]==1
                new=next(s for s in client.get("/api/rss/sources").json()["sources"] if s["title"]=="News feed")
                assert client.post("/api/rss/sources/"+new["id"]+"/refresh").json()["ok"]
                response=client.get("/api/feed",params={"source_id":new["id"]}).json()
                assert len(response["items"])==2
                row=response["items"][0];assert row["platform"]=="rss"
                assert client.get("/api/item/"+row["id"]+"/detail").json()["detail"]["body"]["value"]
                assert client.delete("/api/rss/sources/"+new["id"]).json()["ok"]
                assert store.get_item(row["id"]) is not None
            store.close_all()
    print("RSS: parsing, source filters, cache/ETag, local marks, denial, OPML, offline API OK")
    return 0

if __name__=="__main__": raise SystemExit(main())
