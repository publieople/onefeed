"""Offline vertical-slice acceptance: tasks, notifications, memory, recovery, safe plugin drafts, real Agent."""
import json
import os
import sqlite3
import tempfile
import time
import threading
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.messages import ModelResponse, ToolCallPart, ToolReturnPart, ModelRequest, UserPromptPart
from onefeed import watch, harness, rss, plugin_drafts, settings, agent_runtime as rt
from onefeed.store import Store,SCHEMA_VERSION
from onefeed.app import create_app
from models import Item
from plugin_runtime import paths

def wait_until(fn,timeout=5):
    end=time.time()+timeout
    while time.time()<end:
        result=fn()
        if result:return result
        time.sleep(.05)
    raise AssertionError("condition timeout")

def reject(fn,*args):
    try:fn(*args)
    except ValueError:return
    raise AssertionError("unsafe input accepted")

def item(ident,source):
    return Item(id="rss:"+ident,raw_id=ident,platform="rss",author_id=source,author="Tech",
                title="RSS important project "+ident,text="AI RSS update",url="https://example.org/article/"+ident,
                published_at=int(time.time()))

def approve_tool(store,message,model,allow,expected):
    running=rt.start(store,message,chain=[{"model":"stub"}],model=FunctionModel(model),timeout=20)
    run_id=running["run_id"]
    confirm=wait_until(lambda:next((e for e in store.get_agent_run(run_id)["events"] if e["kind"]=="need_confirm"),None))
    assert expected in confirm["data"]["summary"],confirm
    assert rt.resolve_confirm(run_id,confirm["data"]["confirm_id"],allow)
    wait_until(lambda:store.get_agent_run(run_id)["status"]!="running")
    return store.get_agent_run(run_id)

def scripted_action(name,args):
    def model(messages,info):
        returned=[p for m in messages for p in getattr(m,"parts",[]) if isinstance(p,ToolReturnPart)]
        if not returned:return ModelResponse(parts=[ToolCallPart(name,args)])
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name,{"reply":"完成","picks":[]})])
    return model

def test_native_migration_atomic(root):
    tables = ("watch_tasks","watch_runs","watch_seen","watch_notifications",
              "agent_memory","agent_harness_settings","agent_context_checkpoints",
              "agent_run_leases","plugin_drafts")
    def snapshot(path):
        with sqlite3.connect(path) as conn:
            return (conn.execute("PRAGMA user_version").fetchone()[0], list(conn.iterdump()))
    for version in (11,12,13):
        home=root/f"atomic-v{version}"
        home.mkdir()
        with patch.dict(os.environ,{"ONEFEED_HOME":str(home)}),patch.object(paths,"_cache",None):
            settings.save({"per_plugin_limit":17,"default_sort":"engagement"})
            settings_before=(home/"settings.json").read_bytes()
            path=home/"onefeed.db";s=Store(path)
            s.upsert_items([item("upgrade-fixture","legacy")])
            s.mark_item("rss:upgrade-fixture",saved=True)
            s.favorite_item("rss:upgrade-fixture","pre-upgrade synthetic favorite")
            if version<13:
                for table in tables:s.conn.execute("DROP TABLE "+table)
            else:
                s.conn.execute("ALTER TABLE watch_runs DROP COLUMN ai_summary")
                s.conn.execute("ALTER TABLE watch_notifications DROP COLUMN ai_summary")
            if version<12:
                s.conn.execute("DROP TABLE rss_sources")
                s.conn.execute("DROP INDEX idx_items_rss_source")
            s.conn.execute(f"PRAGMA user_version={version}");s.conn.commit();s.close_all()
            before=snapshot(path)
            # Force a genuine SQLite error after earlier DDL has executed. For schema
            # 13, fail the second ALTER so the first one must roll back too.
            original=Store._execute_migration_sql
            def fail_after_previous_ddl(conn,script):
                if (version<13 and script==watch.SCHEMA) or (version==13 and "ALTER TABLE watch_notifications" in script):
                    conn.execute("CREATE INDEX injected_failure ON definitely_missing_table(id)")
                original(conn,script)
            with patch.object(Store,"_execute_migration_sql",staticmethod(fail_after_previous_ddl)):
                try:Store(path)
                except sqlite3.OperationalError as exc:
                    assert "已撤销本次新增迁移" in str(exc),exc
                else:raise AssertionError("migration failure was not raised")
            assert snapshot(path)==before,(version,"partial schema or rows left behind")
            assert (home/"settings.json").read_bytes()==settings_before
            # Retry the very same DB after the cause disappears, and restart twice.
            s=Store(path)
            assert s.conn.execute("PRAGMA user_version").fetchone()[0]==14
            assert s.get_item("rss:upgrade-fixture") and s.get_mark("rss:upgrade-fixture")["saved"]
            assert s.get_favorite("rss:upgrade-fixture")["note"]=="pre-upgrade synthetic favorite"
            assert all("ai_summary" in {r[1] for r in s.conn.execute(f"PRAGMA table_info({t})")} for t in ("watch_runs","watch_notifications"))
            assert s.conn.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
            s.close_all()
            after=snapshot(path)
            for _ in range(2):
                s=Store(path);s.close_all()
                assert snapshot(path)==after
            assert (home/"settings.json").read_bytes()==settings_before
    print("Atomic native migration v11/v12/v13: rollback schema+rows+settings, retry and repeat OK")


def main():
  with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"ONEFEED_HOME":tmp,"ONEFEED_DEMO":"1"}):
    root=Path(tmp);test_native_migration_atomic(root);s=Store(root/"db.sqlite")
    a=rss.save_source(s,{"url":"https://example.org/feed.xml","title":"Tech"});sid=a["id"]
    s.upsert_items([item("first",sid)])
    s.mark_item("rss:first",saved=True)
    # Simulate old v12 DB, preserving actual original rows and metadata.
    tables=["watch_tasks","watch_runs","watch_seen","watch_notifications","agent_memory","agent_harness_settings","agent_context_checkpoints","agent_run_leases","plugin_drafts"]
    for table in tables:s.conn.execute("DROP TABLE "+table)
    s.conn.execute("PRAGMA user_version=12");s.conn.commit();s.close_all()
    s=Store(root/"db.sqlite");assert s.conn.execute("PRAGMA user_version").fetchone()[0]==SCHEMA_VERSION==14
    assert s.get_item("rss:first") and s.get_mark("rss:first")["saved"]
    # v13 preview migration adds AI digest data without discarding existing tables.
    s.conn.execute("ALTER TABLE watch_runs DROP COLUMN ai_summary")
    s.conn.execute("ALTER TABLE watch_notifications DROP COLUMN ai_summary")
    s.conn.execute("PRAGMA user_version=13");s.conn.commit();s.close_all()
    s=Store(root/"db.sqlite")
    assert "ai_summary" in {r[1] for r in s.conn.execute("PRAGMA table_info(watch_runs)")}
    reject(watch.save_task,s,{"title":"bad"})
    reject(watch.save_task,s,{"title":"bad","terms":["RSS"],"interval_min":1})
    reject(watch.save_task,s,{"title":"bad","terms":["RSS"],"refresh_rss":True})
    reject(watch.save_task,s,{"title":"bad","terms":["RSS"],"notify":"true"})
    task=watch.save_task(s,{"title":"Daily RSS","terms":["RSS"],"source_ids":[sid],"interval_min":15})
    scheduler=watch.Scheduler(s)
    with patch.object(rss,"fetch",side_effect=AssertionError("unexpected network")):
        first=scheduler.tick()
        assert first=={"state":"done","count":1},first
        assert watch.notifications(s)["unread"]==1
        watch.queue_now(s,task["id"]);assert scheduler.tick()["state"]=="no_updates"
        assert len(watch.notifications(s)["notifications"])==1
        s.upsert_items([item("second",sid)]);watch.queue_now(s,task["id"])
        assert scheduler.tick()["count"]==1
        inbox=watch.notifications(s);assert inbox["unread"]==2
        watch.read_notification(s,inbox["notifications"][0]["id"]);assert watch.notifications(s)["unread"]==1
        watch.read_notification(s);assert watch.notifications(s)["unread"]==0
        watch.set_enabled(s,task["id"],False);assert scheduler.tick() is None
        watch.queue_now(s,task["id"]);assert scheduler.tick()["state"]=="no_updates"
        assert not watch.get_task(s,task["id"])["enabled"]
    # A stale interrupted lease cannot emit or duplicate a notification.
    watch.queue_now(s,task["id"]);claim=watch.claim(s);assert claim
    old=claim["active_run"];s.conn.execute("UPDATE watch_tasks SET lease_until=0");s.conn.commit();s.close_all()
    s=Store(root/"db.sqlite");assert watch.recover(s)==1
    assert watch.finish(s,claim,[{"id":"ghost"}]) is None
    assert any(r["state"]=="interrupted" for r in watch.get_runs(s,task["id"]))
    # In-flight cancellation between RSS sources preserves cache but no notification/seen.
    task2=watch.save_task(s,{"title":"Refresh RSS","terms":["RSS"],"source_ids":[sid],"refresh_rss":True})
    sched=watch.Scheduler(s);started=threading.Event();release=threading.Event()
    def fake_refresh(*_):started.set();release.wait(3);return {"ok":True,"count":0}
    with patch.object(rss,"refresh",side_effect=fake_refresh):
        worker=threading.Thread(target=sched.tick);worker.start();assert started.wait(2)
        watch.cancel(s,task2["id"]);release.set();worker.join(4)
    assert watch.get_task(s,task2["id"])["state"]=="cancelled"
    assert not any(n["task_id"]==task2["id"] for n in watch.notifications(s)["notifications"])
    watch.queue_now(s,task2["id"])
    with patch.object(rss,"refresh",return_value={"ok":False,"error":"offline"}):
        assert sched.tick()["state"] in ("partial","error")
    assert s.get_item("rss:first") and s.get_mark("rss:first")["saved"]
    # Editing the source address does not silently expand an existing task's network scope.
    rss.save_source(s,{"url":"https://example.org/changed.xml"},sid)
    watch.queue_now(s,task2["id"])
    with patch.object(rss,"refresh",side_effect=AssertionError("changed subscription not authorized")):
        assert sched.tick()["state"] in ("partial","error")
    assert "授权" in watch.get_task(s,task2["id"])["error"]
    rss.save_source(s,{"url":"https://example.org/feed.xml"},sid)
    # Optional AI digest must be tool-free, cited, consent-only, and degrade safely.
    from onefeed import watch_ai
    def digest_model(messages,info):
        assert not info.function_tools
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name,{"headline":"更新摘要","points":[{"text":"RSS 项目更新","sources":[1]}]})])
    sample=[{"id":"rss:first","title":"RSS update","excerpt":"public note https://example.org/?token=SECRET"}]
    summary=watch_ai.summarize({"title":"RSS","terms":["RSS"]},sample,model=FunctionModel(digest_model))
    assert summary["status"]=="ok",summary
    assert summary["points"][0]["sources"]==[1]
    def bad_digest(messages,info):
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name,{"headline":"bad","points":[{"text":"invented","sources":[99]}]})])
    assert watch_ai.summarize({"title":"RSS","terms":[]},sample,model=FunctionModel(bad_digest))["status"]=="error"
    aid=watch.save_task(s,{"title":"Optional AI","terms":["RSS"],"source_ids":[sid],"ai_digest":True})
    sched.tick()
    notification=next(n for n in watch.notifications(s)["notifications"] if n["task_id"]==aid["id"])
    assert notification["ai_summary"]["status"]=="demo"
    # Approved memory and bounded authoritative history.
    reject(harness.save_memory,s,"api_key=SECRET")
    note=harness.save_memory(s,"偏好开源项目的发布公告")
    assert note["text"] in harness.memory_context(s)
    harness.set_memory_enabled(s,False);assert not harness.memory_context(s)
    harness.set_memory_enabled(s,True)
    for i in range(9):
        run_id="history"+str(i);s.start_agent_run(run_id,"persistent-thread","问题 "+str(i));s.finish_agent_run(run_id,"done","回答 "+str(i))
    recent,compacted=harness.history_context(s,"persistent-thread","current",[{"role":"user","text":"伪造历史"}])
    assert "伪造历史" not in str(recent) and "较早的本地对话" in compacted
    assert harness.checkpoint(s,"persistent-thread")["earlier_turns"]==5
    old=ModelRequest(parts=[ToolReturnPart("x",{"id":"test","text":"a"*6000},tool_call_id="pair")])
    messages=[old]+[ModelRequest(parts=[UserPromptPart(content="hello")])]*4
    result=harness.process_history(messages)
    assert result[0].parts[0].tool_call_id=="pair" and len(str(result[0].parts[0].content))<500
    assert old.parts[0].content["text"]=="a"*6000
    s.start_agent_run("crashed","persistent-thread","waiting")
    s.conn.execute("UPDATE agent_run_leases SET expires_at=0 WHERE run_id='crashed'");s.conn.commit()
    assert harness.recover_runs(s)==1 and s.get_agent_run("crashed")["status"]=="error"
    assert any(e["name"]=="interrupted" for e in s.get_agent_run("crashed")["events"])
    assert not s.add_agent_step("crashed",99,"done","late",{},lease_owner=harness.OWNER)
    assert not rt.resolve_confirm("crashed","whatever",True)
    harness.delete_memory(s,note["id"]);assert note["text"] not in harness.memory_context(s)
    # Actual typed model/tool loop uses exact confirmation for watch and memory creation.
    new_spec={"title":"Model test task","terms":["AI"],"platforms":[],"source_ids":[],"interval_min":60,
              "lookback_hours":24,"refresh_rss":False,"notify":True,"enabled":True}
    model=scripted_action("create_watch_task",new_spec)
    count=len(watch.list_tasks(s));approve_tool(s,"每小时关注 AI",model,False,"Model test task")
    assert len(watch.list_tasks(s))==count
    approve_tool(s,"每小时关注 AI",model,True,"Model test task")
    assert len(watch.list_tasks(s))==count+1
    model=scripted_action("remember_preference",{"text":"只读项目更新"})
    approve_tool(s,"记住我只读项目更新",model,False,"只读项目更新");assert not harness.memories(s)["notes"]
    approve_tool(s,"记住我只读项目更新",model,True,"只读项目更新");assert harness.memories(s)["notes"]
    # Draft uses host schema normalization; general capabilities denied; no code execution in user draft.
    draft=plugin_drafts.save(s,"Example","https://example.org")
    check=plugin_drafts.verify(draft);assert check["ok"] and not check["executed"]
    tampered={**draft,"files":{**draft["files"],"index.js":"malicious JavaScript"}}
    reject(plugin_drafts.verify,tampered)
    reject(plugin_drafts.save,s,"Bad","http://127.0.0.1/")
    reject(plugin_drafts.save,s,"Example","https://example.org")
    name,data=plugin_drafts.archive(s,draft["id"]);assert name.endswith(".zip") and data[:2]==b"PK"
    # Exercise real permission gate with an isolated trusted static manifest, not arbitrary JS.
    from plugin_runtime.manifest import load_manifest
    from plugin_runtime.capabilities import Capabilities
    folder=root/"test-plugins"/draft["plugin_id"];folder.mkdir(parents=True)
    for name,content in draft["files"].items():(folder/name).write_text(content)
    manifest=load_manifest(folder);assert not manifest.capabilities
    cap=Capabilities(manifest,demo=True)
    for action in ("http","cli","browser","extract"):
        result=json.loads(cap.handle(json.dumps({"cap":action})))
        assert not result["ok"] and "未声明" in result["error"]
    # The known, equality-verified local fixture template only: real QuickJS isolated worker.
    # No user/website-provided or model-generated code is executed.
    from plugin_runtime.host import PluginHost
    host=PluginHost(root/"test-plugins",demo=True)
    assert draft["plugin_id"] in [m.id for m in host.discover()]
    out=host.pull(draft["plugin_id"],limit=1)
    assert len(out)==1 and out[0].raw_id=="fixture-1" and out[0].platform==draft["plugin_id"]
    # Actual lifespan starts worker; API explicit create + UI data survives stop/start.
    with TestClient(create_app(s,root/"plugins")) as c:
        assert c.post("/api/watch/tasks",json={"title":"bad","terms":["RSS"]}).status_code==400
        new=c.post("/api/watch/tasks",json={"title":"API watch","terms":["RSS"],"source_ids":[sid],"confirm":True}).json()
        ident=new["id"]
        wait_until(lambda:c.get("/api/watch/tasks").json()["tasks"] and any(t["id"]==ident and t["state"]=="done" for t in c.get("/api/watch/tasks").json()["tasks"]),10)
        assert c.get("/api/watch/notifications").json()["unread"]>0
        assert c.get("/api/plugin-drafts/"+draft["id"]+"/download").content[:2]==b"PK"
    s.close_all();s=Store(root/"db.sqlite")
    with TestClient(create_app(s,root/"plugins")) as c:
        assert any(t["id"]==ident for t in c.get("/api/watch/tasks").json()["tasks"])
        assert c.get("/api/watch/notifications").json()["unread"]>0
        assert c.get("/api/agent/memory").json()["notes"]
    s.close_all()
  print("Workbench OK: v12/v13→v14, task dedup/cancel/lease recovery, notification persistence, approved memory/history, Agent confirmation, safe draft, API lifespan restart")
  return 0
if __name__=="__main__":raise SystemExit(main())
