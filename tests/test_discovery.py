"""Agent discovery: public web safety, documented routes, candidate consent, offline and mock."""
import json
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelResponse, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel
from onefeed import discovery as d, actions, agent_runtime as rt, settings
from onefeed.store import Store
from onefeed.app import create_app

def reject(fn,*args):
    try: fn(*args)
    except (d.DiscoveryError,actions.ActionError,actions.ConfirmRequired): return
    raise AssertionError("unsafe operation accepted")

def main():
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"ONEFEED_HOME":tmp,"ONEFEED_DEMO":"1"}):
        store=Store(Path(tmp)/"db.sqlite")
        for q in ["https://site.test/feed?token=VERYSECRET","10.0.0.8","alice@example.org","api_key=SHORT","myserver.ts.net"]:
            reject(d.public_query,q)
        for url in ["https://site.test/feed?token=SECRET","http://10.0.0.8/a","http://localhost/feed","file:///etc/passwd"]:
            reject(d.public_url,url)
        assert "SECRET" not in d.redact_agent_message("https://x.org/?token=SECRET")
        assert "SHORT" not in d.redact_agent_message("api_key=SHORT")
        assert len(d.web_search("GitHub")["results"])==1
        native=d.discover_feed("https://example.org/blog")["candidates"][0]
        assert native["evidence"]["type"]=="html_alternate" and native["count"]==2
        assert d.discover_feed("https://example.org/feed.xml")["candidates"][0]["evidence"]["type"]=="direct_feed"
        routes=d.routes_lookup("bilibili","https://space.bilibili.com/123456")["routes"]
        route=next(r for r in routes if "dynamic" in r["template"])
        assert "/123456" in route["derived_path"]
        verified=d.verify_route(route)["candidates"][0]
        assert verified["kind"]=="rsshub" and verified["url"].endswith("/123456")
        no_match=next(r for r in d.routes_lookup("bilibili")["routes"] if "dynamic" in r["template"])
        reject(d.verify_route,no_match,{"uid":"123456"},"随便")
        assert d.verify_route(no_match,{"uid":"123456"},"订阅 UID 123456")["ok"]
        # Configured search provider receives only sanitized necessary query; no default external request.
        with patch.dict(os.environ,{"ONEFEED_DEMO":"0"}):
            reject(d.web_search,"GitHub",{"web_search_url":""})
            with patch.object(d,"_document",return_value=(json.dumps({"results":[{"title":"good","url":"https://example.org/blog"},{"title":"bad","url":"http://10.1.1.1/feed"}]}).encode(),"https://search.example.org/search","application/json")) as network:
                r=d.web_search("GitHub",{"web_search_url":"https://search.example.org","web_search_private":False})
                assert len(r["results"])==1
                assert network.call_args[0][0].endswith("/search?q=GitHub&format=json&language=all") and network.call_args.kwargs["redirect"] is False
                reject(d.web_search,"https://x.org/?token=SECRET",{"web_search_url":"https://search.example.org"})
                assert network.call_count==1
        ctx=actions.Ctx(store,user_message="给我订阅 https://example.org/blog")
        reject(actions.call,ctx,"add_subscription",{"candidate_id":"fake"})
        reject(actions.call,ctx,"discover_feed",{"url":"https://other.example.org"})
        result=actions.call(ctx,"discover_feed",{"url":"https://example.org/blog"})
        cid=result["candidates"][0]["id"]
        reject(actions.call,ctx,"add_subscription",{"candidate_id":cid})
        assert not d.rss.list_sources(store)
        ctx.confirmed.add("add_subscription")
        assert not actions.call(ctx,"add_subscription",{"candidate_id":cid})["duplicate"]
        assert actions.call(ctx,"add_subscription",{"candidate_id":cid})["duplicate"]
        # Actual typed agent receives web search -> discovery -> confirmation; explicit denied/approved.
        def scripted(messages,info):
            returned=[p for m in messages for p in getattr(m,"parts",[]) if isinstance(p,ToolReturnPart)]
            names=[p.tool_name for p in returned]
            if "web_search" not in names: return ModelResponse(parts=[ToolCallPart("web_search",{"query":"OneFeed"})])
            if "discover_feed" not in names: return ModelResponse(parts=[ToolCallPart("discover_feed",{"url":"https://example.org/onefeed-blog"})])
            if "add_subscription" not in names:
                r=next(p.content for p in returned if p.tool_name=="discover_feed")
                return ModelResponse(parts=[ToolCallPart("add_subscription",{"candidate_id":r["candidates"][0]["id"]})])
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name,{"reply":"完成","picks":[]})])
        existing=d.rss.list_sources(store)[0];d.rss.delete_source(store,existing["id"])
        for allow in (False,True):
            running=rt.start(store,"请订阅 OneFeed 博客",chain=[{"model":"stub"}],model=FunctionModel(scripted),timeout=20)
            run_id=running["run_id"]
            confirm=None
            for _ in range(120):
                events=store.get_agent_run(run_id)["events"]
                confirm=next((e for e in events if e["kind"]=="need_confirm"),None)
                if confirm: break
                time.sleep(.05)
            assert confirm, events
            assert "https://example.org/feed.xml" in confirm["data"]["summary"]
            assert rt.resolve_confirm(run_id,confirm["data"]["confirm_id"],allow)
            for _ in range(100):
                if store.get_agent_run(run_id)["status"] not in ("running","queued"): break
                time.sleep(.05)
            assert bool(d.rss.list_sources(store)) is allow
            assert store.count("rss")==0, "adding must not auto-refresh"
        client=TestClient(create_app(store,Path(tmp)/"plugins"))
        r=client.post("/api/rss/discover",json={"url":"https://example.org/test"}).json()
        assert r["candidates"]
        cid=r["candidates"][0]["id"]
        assert client.post("/api/rss/discovery/add",json={"candidate_id":cid}).status_code==400
        assert client.post("/api/rss/discovery/add",json={"candidate_id":cid,"confirm":True}).json()["duplicate"]
        assert client.put("/api/rss/discovery/settings",json={"rsshub_url":"https://test.example.org","rsshub_private":True}).status_code==200
        assert client.put("/api/rss/discovery/settings",json={"rsshub_url":"https://other.example.org"}).json()["rsshub_private"] is False
        store.close_all()
    print("Discovery OK: search privacy, HTML feed, route evidence, real Agent allow/deny, duplicate, API demo")
    return 0
if __name__=="__main__": raise SystemExit(main())
