"""Opt-in Windows portable 0.4.0 -> 0.5.0 upgrade check. Never installs an app.

Run with native Windows Python, two separately extracted/build portable applications,
and an explicit writable scratch parent. Each invocation creates new synthetic state.
No regular user's OneFeed data, registry, browser profile, or settings are accessed.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import sqlite3
import subprocess
import tempfile
import threading
import time
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

NOTE = "OneFeed portable upgrade synthetic acceptance favorite"
PREFERENCES = {"per_plugin_limit": 17, "comments_limit": 13,
               "default_sort": "engagement", "following_layout": "compact"}


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class RegistryFixture(BaseHTTPRequestHandler):
    def do_GET(self):
        payload = b'{"plugins":[]}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


@contextmanager
def local_registry():
    server = ThreadingHTTPServer(("127.0.0.1", 0), RegistryFixture)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/registry.json"
    finally:
        server.shutdown()
        server.server_close()


def api(base: str, path: str, method: str = "GET", payload: dict | None = None):
    request = Request(base + path, method=method,
                      headers={"Content-Type": "application/json"},
                      data=json.dumps(payload).encode() if payload is not None else None)
    with urlopen(request, timeout=10) as response:
        raw = response.read()
        return json.loads(raw) if "application/json" in response.headers.get("Content-Type", "") else raw.decode("utf-8")


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def clean_env(home: Path, registry: str) -> dict:
    # Drop inherited app overrides and model credentials; do not print or copy their values.
    keys = ("ONEFEED_", "OPENAI_", "DEEPSEEK_", "ANTHROPIC_", "GEMINI_", "GOOGLE_API_KEY",
            "AZURE_OPENAI_", "ALL_PROXY", "HTTP_PROXY", "HTTPS_PROXY")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(keys)}
    env.update(ONEFEED_HOME=str(home), ONEFEED_DEMO="1", ONEFEED_REGISTRY=registry,
               PYTHONIOENCODING="utf-8", PYTHONUTF8="1", NO_PROXY="127.0.0.1,localhost")
    return env


def wait_health(proc, base: str, home: Path, version: str, require_items=True):
    started = time.monotonic()
    while time.monotonic() - started < 100:
        if proc.poll() is not None:
            raise RuntimeError(f"portable {version} exited: {proc.returncode}")
        try:
            h = api(base, "/api/health")
            if h.get("version") != version or not h.get("demo") or Path(h["db"]).resolve() != (home / "onefeed.db").resolve():
                raise AssertionError("port does not belong to isolated portable instance")
            if not h.get("refreshing") and (not require_items or h["items"] > 0):
                return h
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(.4)
    raise RuntimeError(f"portable {version} health did not settle")


@contextmanager
def running(exe: Path, home: Path, registry: str, version: str, log: Path, require_items=True):
    home.mkdir(parents=True, exist_ok=True)
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    with log.open("w", encoding="utf-8") as out:
        proc = subprocess.Popen([str(exe), "--no-browser", "--port", str(port)],
                                cwd=exe.parent, env=clean_env(home, registry),
                                stdout=out, stderr=subprocess.STDOUT,
                                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        try:
            yield base, wait_health(proc, base, home, version, require_items=require_items)
        finally:
            if proc.poll() is None:
                try:
                    proc.send_signal(signal.CTRL_BREAK_EVENT)
                    proc.wait(timeout=12)
                except (OSError, subprocess.TimeoutExpired):
                    proc.terminate()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=5)


def seed_synthetic_items(home: Path):
    """Offline fixture rows dated now; the old release's packaged samples may age out."""
    assert home.parent.name.startswith("portable-upgrade-"), home
    now = int(time.time())
    with sqlite3.connect(home / "onefeed.db", timeout=10) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 11
        for n, platform in enumerate(("bilibili", "juejin", "zhihu")):
            conn.execute("""INSERT INTO items
                (id,platform,kind,title,text,author,author_id,url,published_at,fetched_at,engage_score)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (platform+":synthetic-upgrade-"+str(n),platform,"article",
                 "Synthetic upgrade test item "+str(n),"Local compatibility fixture only",
                 "Upgrade test","synthetic-upgrade","https://example.org/onefeed-fixture/"+str(n),
                 now-n,now,n*10))


def db_snapshot(home: Path) -> dict:
    with sqlite3.connect(home / "onefeed.db") as c:
        schema = list(c.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name"))
        return {"version": c.execute("PRAGMA user_version").fetchone()[0],
                "integrity": c.execute("PRAGMA integrity_check").fetchone()[0],
                "schema": schema, "dump": list(c.iterdump()),
                "items": list(c.execute("SELECT * FROM items ORDER BY id")),
                "favorites": list(c.execute("SELECT * FROM item_favorites ORDER BY item_id")),
                "marks": list(c.execute("SELECT * FROM item_marks ORDER BY item_id")),
                "plugins": [tuple(r) for r in c.execute("SELECT id,version,enabled FROM plugins ORDER BY id")]}


def backup(home: Path, dest: Path):
    dest.mkdir()
    src = sqlite3.connect(home / "onefeed.db")
    dst = sqlite3.connect(dest / "onefeed.db")
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    shutil.copy2(home / "settings.json", dest / "settings.json")


def clone_backup(source: Path, target: Path):
    target.mkdir()
    for file in ("onefeed.db", "settings.json"):
        shutil.copy2(source / file, target / file)


def test_preserved(base, h, ident, plugin_off, item_ids):
    assert h["plugins"] == 7, h["plugins"]
    assert set(h["plugin_ids"]) == item_ids, h["plugin_ids"]
    conf = api(base, "/api/settings")["settings"]
    for key, value in PREFERENCES.items():
        assert conf[key] == value, key
    fav = api(base, "/api/favorites")["items"]
    assert any(r.get("id", r.get("item_id")) == ident and r.get("favorite_note") == NOTE for r in fav), fav
    plugins = api(base, "/api/plugins")["installed"]
    assert len(plugins) == 7
    assert any(p["id"] == plugin_off and not p["enabled"] for p in plugins)
    assert h["demo"] and h["ok"]


def verify_web(base, chrome: Path, dest: Path):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=str(chrome), headless=True,
                                    args=["--no-sandbox", "--disable-background-networking"])
        page = browser.new_page(viewport={"width": 1440, "height": 960}, reduced_motion="reduce")
        # Only the isolated local server; old demo media URLs are never loaded externally.
        page.route("**/*", lambda route: route.continue_() if urlsplit(route.request.url).hostname == "127.0.0.1" else route.abort())
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base)
        nav = page.locator('nav[aria-label="主导航"] a')
        nav.first.wait_for()
        assert nav.count() == 4
        page.get_by_role("button", name="订阅来源：RSS 来源").wait_for()
        page.get_by_role("button", name="订阅来源：RSS 来源").click()
        page.get_by_role("listbox", name="订阅来源").wait_for()
        page.keyboard.press("Escape")
        page.goto(base + "/collect")
        page.get_by_text(NOTE, exact=False).wait_for()
        page.screenshot(path=str(dest / "new-collection.png"))
        page.goto(base + "/settings?section=appearance")
        page.get_by_label("默认排序").wait_for()
        assert page.get_by_label("默认排序").input_value() == PREFERENCES["default_sort"]
        page.screenshot(path=str(dest / "new-settings.png"))
        assert not errors, errors
        browser.close()


def failing_start(exe, home, registry, log):
    with log.open("w", encoding="utf-8") as out:
        proc = subprocess.Popen([str(exe), "--no-browser", "--port", str(free_port())],
                                cwd=exe.parent, env=clean_env(home, registry),
                                stdout=out, stderr=subprocess.STDOUT,
                                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        try:
            code = proc.wait(timeout=40)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=10)
            raise AssertionError("faulty migration unexpectedly stayed running")
    assert code != 0, "faulty migration unexpectedly succeeded"
    text = log.read_text(encoding="utf-8", errors="replace")
    assert "已撤销本次新增迁移" in text, text[-2400:]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--old-exe", type=Path, required=True)
    parser.add_argument("--new-exe", type=Path, required=True)
    parser.add_argument("--scratch-parent", type=Path, required=True)
    parser.add_argument("--chrome", type=Path)
    args = parser.parse_args()
    if os.name != "nt":
        raise SystemExit("This check must run via native Windows Python")
    old, new = args.old_exe.resolve(), args.new_exe.resolve()
    assert old.is_file() and new.is_file() and old != new
    parent = args.scratch_parent.resolve()
    parent.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="portable-upgrade-", dir=parent))
    home, saved = root/"state", root/"backup-v11"
    print("Synthetic workdir:", root, flush=True)
    with local_registry() as registry:
        with running(old, home, registry, "0.4.0", root/"v04.log", require_items=False) as (base, health):
            seed_synthetic_items(home)
            health = api(base,"/api/health")
            items = api(base, "/api/feed?limit=5")["items"]
            ident = items[0]["id"]
            api(base, "/api/favorites/"+quote(ident, safe=""), "PUT", {"note": NOTE})
            api(base, "/api/agent/mark", "POST", {"id": ident, "saved": True, "read": True})
            api(base, "/api/settings", "PUT", PREFERENCES)
            ids = set(health["plugin_ids"])
            assert len(ids) == 7 and health["plugins"] == 7
            off = sorted(ids)[-1]
            api(base, "/api/plugins/"+quote(off, safe=""), "PATCH", {"enabled": False})
            test_preserved(base, health, ident, off, ids)
            print("Official v0.4.0:", health["items"], "items, 7 plugins, test favorite+mark+preferences seeded", flush=True)
        before = db_snapshot(home)
        assert before["version"] == 11 and before["integrity"] == "ok"
        backup(home, saved)
        digest = [sha(saved/n) for n in ("onefeed.db","settings.json")]
        before_settings = (home/"settings.json").read_bytes()
        assert db_snapshot(saved)["dump"] == before["dump"]
        with running(new, home, registry, "0.5.0", root/"v05.log") as (base, health):
            test_preserved(base, health, ident, off, ids)
            for path,key in (("/api/rss/sources","sources"), ("/api/watch/tasks","tasks"),
                             ("/api/agent/memory","notes"), ("/api/plugin-drafts","drafts")):
                assert key in api(base, path)
            if args.chrome:
                verify_web(base, args.chrome, root)
        after = db_snapshot(home)
        assert after["version"] == 14 and after["integrity"] == "ok"
        for key in ("items","favorites","marks","plugins"):
            assert after[key] == before[key], key
        assert (home/"settings.json").read_bytes() == before_settings
        print("0.5.0 migration v11→14: old items/favorite/marks/settings identical; plugin rows",after["plugins"],flush=True)
        with running(new, home, registry, "0.5.0", root/"v05-restart.log") as (base,health):
            test_preserved(base, health, ident, off, ids)
        assert db_snapshot(home)["dump"] == after["dump"],"restart changed persisted database"
        # A broken intermediate-schema fixture is constructed only on a backup clone.
        fail_home = root/"failed-clone"
        clone_backup(saved,fail_home)
        with sqlite3.connect(fail_home/"onefeed.db") as c:
            c.execute("CREATE TABLE watch_tasks (id TEXT PRIMARY KEY)")
            c.commit()
        failed_before = db_snapshot(fail_home)
        failing_start(new,fail_home,registry,root/"failure.log")
        assert db_snapshot(fail_home) == failed_before
        assert (fail_home/"settings.json").read_bytes() == before_settings
        # Original backup remains intact; restore to an independent directory and open the old EXE.
        restore = root/"restored-v11"
        clone_backup(saved,restore)
        assert db_snapshot(restore)["version"] == 11
        with running(old, restore, registry,"0.4.0",root/"restore-v04.log") as (base,health):
            test_preserved(base,health,ident,off,ids)
        assert db_snapshot(restore)["dump"] == before["dump"]
        assert [sha(saved/n) for n in ("onefeed.db","settings.json")] == digest
        print("Atomic startup failure rollback, original backup unchanged and official old EXE restore OK",flush=True)
    print("PASS: isolated portable upgrade; not an Inno installation or production upgrade",flush=True)


if __name__ == "__main__":
    main()
