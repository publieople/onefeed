"""登录闭环：宿主开一个自己的 Chrome 窗口，用户自己扫码/输密码，宿主只拿 cookie。

边界要说清楚（前端也会这么写）：
- 窗口用的是独立 user-data-dir（<状态目录>/login/<插件>），不碰你日常浏览器的 profile；
- 宿主只读 cookie，不读历史、不读密码；cookie 写到 <状态目录>/cookies/<插件>.json；
- 插件永远拿不到明文 cookie，只能在宿主代发请求时被动带上。

为什么用 Playwright 的持久上下文，而不是自己 Popen 一个 Chrome：
在 uv 管理的虚拟环境里直接 Popen Chrome 会让浏览器秒退（退出码 0x80000003），
而 Playwright 自带的驱动进程能把窗口正常拉起来；顺带还能直接读 cookie，
不用再折腾 CDP 端口。Playwright 的 sync API 不能跨线程用，
所以每个登录窗口都有一个自己的后台线程，cookie 轮询和关窗都在那个线程里完成。
"""
from __future__ import annotations

import json
import shutil
import threading
import time
from pathlib import Path
from typing import Any

from plugin_runtime import browser_cdp
from plugin_runtime.paths import state_root

# 每个平台的登录页 + cookie 判据。判据只认"登录后才出现"的 cookie，
# 别用 web_session：小红书游客态也会带 web_session（前面踩过）。
SPECS: dict[str, dict[str, Any]] = {
    "xiaohongshu": {
        "label": "小红书",
        # 直接开登录页：/explore 是游客 feed，看不到二维码，用户没法扫码。
        "url": "https://www.xiaohongshu.com/login",
        "domain": ".xiaohongshu.com",
        "cookies": ("id_token",),
        "impact": "小红书首页推荐需要登录，未登录只能拿到公开页。",
    },
    "douyin": {
        "label": "抖音",
        "url": "https://www.douyin.com/",
        "domain": ".douyin.com",
        "cookies": ("sessionid", "sessionid_ss"),
        "impact": "抖音未登录也能采到网页推荐流；登录后是更贴近你自己的那一条。",
    },
    "zhihu": {
        "label": "知乎",
        "url": "https://www.zhihu.com/",
        "domain": ".zhihu.com",
        "cookies": ("z_c0",),
        "impact": "知乎首页 2026 年起对游客直接跳登录页，推荐流和关注流都要求登录态。",
    },
    "bilibili": {
        "label": "B 站",
        # 统一走宿主 Chrome 扫码；拿到 SESSDATA 后同时写给 bili CLI。
        "url": "https://passport.bilibili.com/login",
        "domain": ".bilibili.com",
        "cookies": ("SESSDATA",),
        "impact": "B 站关注流和个性化推荐需要登录；扫码后凭据会同步给本机 bili CLI，不用再去终端。",
    },
}

# 登录态由外部 CLI 管理的平台，宿主不开窗口，只负责说清楚怎么弄。
CLI_SPECS: dict[str, dict[str, str]] = {
    "bilibili": {
        "label": "B 站",
        "hint": "B 站登录已改走设置页的 Chrome 扫码；这里保留命令给排障用。",
        "command": "bili login",
    },
}

MAX_WAIT_SEC = 600      # 窗口最多替你守 10 分钟
LAUNCH_WAIT_SEC = 60    # 等浏览器出来的上限
POLL_SEC = 2.0

_SESSIONS: dict[str, "_Session"] = {}
_LOCK = threading.Lock()


def _login_dir() -> Path:
    path = state_root() / "login"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _cookie_path(plugin_id: str) -> Path:
    return state_root() / "cookies" / f"{plugin_id}.json"


def _profile_dir(plugin_id: str) -> Path:
    return _login_dir() / plugin_id


# bili CLI 的凭证字段（小写）；Chrome cookie 是大写，落盘前映射。
_BILI_COOKIE_MAP = {
    "sessdata": "SESSDATA",
    "bili_jct": "bili_jct",
    "buvid3": "buvid3",
    "buvid4": "buvid4",
    "dedeuserid": "DedeUserID",
}


def _bili_credential_path() -> Path:
    return state_root() / "toolhome" / "bili-cli" / "credential.json"


def bili_credential_ready() -> bool:
    """bili CLI 是否已有可用的 SESSDATA；只读文件，不启动插件。"""
    path = _bili_credential_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return bool(str(data.get("sessdata") or "").strip())


def _sync_bili_credential(cookies: list[dict[str, Any]]) -> Path | None:
    """把 Chrome 的 B 站 cookie 写成 bili CLI 的 credential.json。

    B 站插件所有 feed 都经 bili CLI，宿主只写 cookie 文件插件并不会用；
    这一步是把「浏览器登录态」翻译成 CLI 能读的格式。
    """
    values: dict[str, str] = {}
    for cookie in cookies:
        name = str(cookie.get("name") or "").casefold()
        value = str(cookie.get("value") or "")
        if name in _BILI_COOKIE_MAP and value:
            values[name] = value
    sessdata = values.get("sessdata", "")
    if not sessdata:
        return None

    path = _bili_credential_path()
    existing: dict[str, Any] = {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            existing = loaded
    except (OSError, json.JSONDecodeError):
        pass
    payload = {
        "sessdata": sessdata,
        "bili_jct": values.get("bili_jct") or str(existing.get("bili_jct") or ""),
        "buvid3": values.get("buvid3") or str(existing.get("buvid3") or ""),
        "buvid4": values.get("buvid4") or str(existing.get("buvid4") or ""),
        "dedeuserid": values.get("dedeuserid") or str(existing.get("dedeuserid") or ""),
        # ac_time_value 不在 cookie 里；已有就保留，没有就写 null（CLI 接受）。
        "ac_time_value": existing.get("ac_time_value"),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    tmp.replace(path)
    return path


SNAPSHOT_KEEP = 5


def _snapshot_dir() -> Path:
    return state_root() / "cookies" / "snapshots"


def _write_snapshot(plugin_id: str, payload: dict[str, Any]) -> Path:
    """登录成功后另存一份带时间戳的 cookie 快照，档案坏了/换机时能对照恢复。"""
    folder = _snapshot_dir()
    folder.mkdir(parents=True, exist_ok=True)
    # 用纳秒做后缀：同一秒里连续登录两次也不能互相覆盖
    path = folder / f"{plugin_id}-{time.time_ns()}.json"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    tmp.replace(path)
    # 只留最近几份：快照是为了回滚，不是备份整个历史
    olds = sorted(folder.glob(f"{plugin_id}-*.json"), key=lambda p: p.name, reverse=True)
    for stale in olds[SNAPSHOT_KEEP:]:
        try:
            stale.unlink()
        except OSError:
            pass
    return path


def list_snapshots(plugin_id: str) -> list[dict[str, Any]]:
    """已有的 cookie 快照（新的在前），设置页/排障用。"""
    rows: list[dict[str, Any]] = []
    folder = _snapshot_dir()
    if not folder.is_dir():
        return rows
    for path in sorted(folder.glob(f"{plugin_id}-*.json"), reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        rows.append({
            "name": path.name,
            "saved_at": data.get("saved_at"),
            "cookies": len(data.get("cookies") or []),
            "bytes": path.stat().st_size,
        })
    return rows


def _write_cookie_file(plugin_id: str, cookies: list[dict[str, Any]]) -> Path:
    keep = []
    for c in cookies:
        name = str(c.get("name") or "")
        if not name:
            continue
        keep.append({
            "name": name, "value": c.get("value", ""),
            "domain": c.get("domain", ""), "path": c.get("path", "/"),
            "expires": c.get("expires", -1),
            "httpOnly": bool(c.get("httpOnly")),
            "secure": bool(c.get("secure")),
            "sameSite": c.get("sameSite", "Lax"),
        })
    payload = {"plugin": plugin_id, "saved_at": int(time.time()),
               "source": "browser-login", "cookies": keep}
    path = _cookie_path(plugin_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        _write_snapshot(plugin_id, payload)
    except OSError:
        pass          # 快照只是兜底，写不进去不能拖累登录本身
    return path


def _cookie_names(plugin_id: str) -> list[str]:
    path = _cookie_path(plugin_id)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    raw = data.get("cookies") if isinstance(data, dict) and "cookies" in data else data
    if isinstance(raw, dict):
        return list(raw.keys())
    if isinstance(raw, list):
        return [str(c.get("name")) for c in raw if isinstance(c, dict) and c.get("name")]
    return []


def _launch_hint(error: str) -> str:
    """把 Playwright 的原始报错翻成能照着做的一句话。"""
    low = error.lower()
    if "executable doesn't exist" in low or "channel" in low and "not found" in low:
        return ("本机没找到 Chrome：登录窗口用的是系统装的 Chrome，不是 Playwright 自带的 Chromium。"
                "装一个 Chrome 再点一次「打开登录窗口」。" + "（" + error[:160] + "）")
    if "eperm" in low or "mkdtemp" in low:
        return ("临时目录写不进去，Playwright 起不来。把 TMP/TEMP 指到可写目录后重启 OneFeed。"
                + "（" + error[:160] + "）")
    return "浏览器没起来：" + error


class _Session:
    """一个登录窗口 = 一个后台线程 + 一个 Playwright 持久上下文。"""

    def __init__(self, plugin_id: str, spec: dict[str, Any]) -> None:
        self.plugin_id = plugin_id
        self.spec = spec
        # CDP 模式下 profile 属于专用 Chrome，不再是每个插件自己的登录窗口目录。
        self.profile = browser_cdp.profile_dir() if browser_cdp.enabled() else _profile_dir(plugin_id)
        self.state = "opened"
        self.message = "正在打开登录窗口…"
        self.cookies = 0
        self.page_url = str(spec["url"])
        self.path: str | None = None
        self.cookie = ""
        self.error = ""
        self.started_at = int(time.time())
        self.stop = threading.Event()
        self.ready = threading.Event()
        self.thread = threading.Thread(target=self._run, name=f"login-{plugin_id}", daemon=True)

    # ---- 线程内 ----
    def _run(self) -> None:
        if browser_cdp.enabled():
            self._run_cdp()
            return

        from plugin_runtime.paths import ensure_temp_env
        ensure_temp_env()          # Playwright 的临时目录必须可写
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as pw:
                try:
                    ctx = pw.chromium.launch_persistent_context(
                        str(self.profile),
                        channel="chrome",
                        headless=False,
                        viewport={"width": 1280, "height": 900},
                        args=["--no-first-run", "--no-default-browser-check",
                              "--window-size=1280,940"],
                    )
                except Exception as exc:              # 浏览器没起来
                    self.state = "error"
                    self.error = f"{type(exc).__name__}: {exc}"[:300]
                    self.message = _launch_hint(self.error)
                    self.ready.set()
                    return

                self.state = "waiting"
                self.message = f"窗口已打开，请在窗口里登录{self.spec['label']}"
                self.ready.set()
                try:
                    self._poll(ctx)
                finally:
                    try:
                        ctx.close()
                    except Exception:
                        pass
        except Exception as exc:                      # Playwright 自己起不来
            if self.state not in ("ok", "closed"):
                self.state = "error"
                self.error = f"{type(exc).__name__}: {exc}"[:300]
                self.message = "登录窗口出错：" + self.error
        finally:
            self.ready.set()

    def _run_cdp(self) -> None:
        """方案 B：连接专用 Chrome，登录窗口就是它自己的一个标签页。

        登录态留在 sidecar 的 user-data-dir 里；这里不启动新浏览器、不复制 cookie，
        拿到目标 cookie 后仍写一份状态文件，供设置页显示登录状态和兼容旧逻辑。
        """
        from plugin_runtime.paths import ensure_temp_env
        ensure_temp_env()
        page = None
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as pw:
                try:
                    browser_cdp.ensure()
                    _browser, ctx = browser_cdp.connect(pw)
                except Exception as exc:
                    self.state = "error"
                    self.error = f"{type(exc).__name__}: {exc}"[:300]
                    self.message = browser_cdp.launch_hint(self.error)
                    self.ready.set()
                    return

                self.state = "waiting"
                label = str(self.spec["label"])
                self.message = f"请在专用 Chrome 里登录{label}（登录态会留在该浏览器）"
                self.ready.set()
                try:
                    page = ctx.new_page()
                    try:
                        page.bring_to_front()
                    except Exception:
                        pass
                    self._poll(ctx, page)
                finally:
                    if page is not None:
                        try:
                            page.close()
                        except Exception:
                            pass
        except Exception as exc:
            if self.state not in ("ok", "closed"):
                self.state = "error"
                self.error = f"{type(exc).__name__}: {exc}"[:300]
                self.message = "登录窗口出错：" + self.error
        finally:
            self.ready.set()

    def _poll(self, ctx, page=None) -> None:
        if page is None:
            try:
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
            except Exception:
                page = None
        try:
            if page is None:
                page = ctx.new_page()
            try:
                page.bring_to_front()
                page.goto(str(self.spec["url"]), wait_until="domcontentloaded", timeout=30000)
            except Exception:
                pass                                  # 页面慢/被风控拦，让用户自己在窗口里点
        except Exception:
            page = None

        domain = str(self.spec["domain"])
        wanted = {str(n) for n in self.spec["cookies"]}
        deadline = time.time() + MAX_WAIT_SEC
        while not self.stop.is_set():
            if time.time() > deadline:
                self.state = "error"
                self.message = f"等了 {MAX_WAIT_SEC // 60} 分钟没等到登录 cookie，窗口已关掉，重试一次"
                return
            try:
                cookies = ctx.cookies()
            except Exception as exc:
                text = str(exc)
                self.state = "closed"
                self.message = ("登录窗口被关掉了" if "closed" in text.lower()
                               else f"读 cookie 失败：{text}"[:300])
                return
            scoped = [c for c in cookies if str(c.get("domain") or "").endswith(domain)]
            self.cookies = len(scoped)
            try:
                if page is not None:
                    self.page_url = page.url or self.page_url
            except Exception:
                page = None
            probe = next((c for c in scoped
                          if str(c.get("name")) in wanted and str(c.get("value") or "")), None)
            if probe is not None:
                path = _write_cookie_file(self.plugin_id, scoped)
                invalidate_probe(self.plugin_id)
                self.path = str(path)
                self.cookie = str(probe.get("name"))
                self.state = "ok"
                self.message = f"已拿到 {len(scoped)} 个 cookie（含 {probe.get('name')}），窗口已关闭"
                if self.plugin_id == "bilibili":
                    try:
                        cred = _sync_bili_credential(scoped)
                        if cred is not None:
                            self.message += "；B 站凭证已同步给 bili CLI"
                    except OSError as exc:
                        self.message += "；B 站凭证同步失败：" + str(exc)[:120]
                return
            # CDP 模式下关掉的是标签页，context 还活着，ctx.cookies() 不会抛错；
            # 只看 cookie 会把一个已经关掉的登录页当成还开着，一直守满 10 分钟。
            # 先探 cookie：用户登录成功后立刻关页，也可能在关页前已经拿到 sessionid。
            try:
                if page is not None and page.is_closed():
                    self.state = "closed"
                    self.message = "登录窗口被关掉了；重新打开一次就行"
                    return
            except Exception:
                pass
            time.sleep(POLL_SEC)


def _snapshot(session: _Session) -> dict[str, Any]:
    data: dict[str, Any] = {
        "plugin": session.plugin_id,
        "state": session.state,
        "message": session.message,
        "cookies": session.cookies,
        "url": session.page_url,
        "profile": str(session.profile),
        "started_at": session.started_at,
    }
    if session.path:
        data["path"] = session.path
    if session.cookie:
        data["cookie"] = session.cookie
    return data


def start(plugin_id: str) -> dict[str, Any]:
    """打开登录窗口；已经开着就直接复用，不重复弹窗。"""
    spec = SPECS.get(plugin_id)
    if spec is None:
        raise KeyError(f"{plugin_id} 没有内置登录流程")

    with _LOCK:
        live = _SESSIONS.get(plugin_id)
        if live is not None and live.thread.is_alive() and live.state in ("opened", "waiting"):
            return {**_snapshot(live), "reused": True}
        session = _Session(plugin_id, spec)
        _SESSIONS[plugin_id] = session
        session.thread.start()

    if not session.ready.wait(LAUNCH_WAIT_SEC):
        raise RuntimeError("登录窗口迟迟没出来；关掉残留的窗口再试一次")
    if session.state == "error":
        raise RuntimeError(session.error or "登录窗口没起来")
    return {**_snapshot(session), "reused": False}


def check(plugin_id: str) -> dict[str, Any]:
    """查登录进度：窗口开着 → waiting；拿到 cookie → ok；窗口被关 → closed。"""
    spec = SPECS.get(plugin_id)
    if spec is None:
        raise KeyError(f"{plugin_id} 没有内置登录流程")

    session = _SESSIONS.get(plugin_id)
    if session is not None:
        data = _snapshot(session)
        if session.state in ("opened", "waiting"):
            if not session.thread.is_alive():
                data["state"] = "closed"
                data["message"] = "登录窗口已经关了；重新打开一次就行"
        return data

    if plugin_id == "bilibili":
        # 先看 CLI 凭证；没有再看专用 Chrome 里是否已经有登录 cookie。
        # 后者是「用户自己在 sidecar 里登录过、但还没走过 OneFeed 登录按钮」的情况。
        if bili_credential_ready():
            return {"plugin": plugin_id, "state": "ok", "cookies": 0,
                    "path": str(_bili_credential_path()),
                    "message": "已登录（B 站凭证已同步给 bili CLI）"}
        if browser_cdp.enabled():
            try:
                scoped = [c for c in browser_cdp.cookies()
                          if str(c.get("domain") or "").endswith(".bilibili.com")]
                cred = _sync_bili_credential(scoped)
                if cred is not None:
                    return {"plugin": plugin_id, "state": "ok", "cookies": len(scoped),
                            "path": str(cred),
                            "message": f"已登录（从专用 Chrome 同步了 {len(scoped)} 个 cookie）"}
            except Exception:
                pass

    if browser_cdp.enabled():
        names = browser_cdp.cookie_names(str(spec["domain"]))
        if any(n in set(spec["cookies"]) for n in names):
            return {"plugin": plugin_id, "state": "ok", "cookies": len(names),
                    "path": str(_cookie_path(plugin_id)),
                    "message": f"已登录（专用 Chrome 里有 {len(names)} 个 cookie）"}
        if not browser_cdp.alive():
            return {"plugin": plugin_id, "state": "idle", "cookies": len(names),
                    "message": "专用 Chrome 没在运行；打开登录窗口会沿用已保存的 profile"}
        return {"plugin": plugin_id, "state": "idle", "cookies": len(names),
                "message": "专用 Chrome 里还没登录；打开登录窗口扫码"}

    names = _cookie_names(plugin_id)
    if any(n in set(spec["cookies"]) for n in names):
        return {"plugin": plugin_id, "state": "ok", "cookies": len(names),
                "path": str(_cookie_path(plugin_id)), "message": f"已登录（{len(names)} 个 cookie）"}
    return {"plugin": plugin_id, "state": "idle", "cookies": len(names),
            "message": "还没打开登录窗口"}


# ---- 登录判活 -------------------------------------------------------------
# 判 cookie 只证明「有过登录」。要证明「服务端还认」必须去问平台自己的接口，
# 问法跟 MyDouyin 一样：在真实页面的同源环境里 fetch profile/self。

_DOUYIN_SELF_JS = """async () => {
  const out = {status_code: null, status_msg: "", sec_uid: "", nickname: "", captcha: false, http: 0};
  try {
    // 抖音页面上常驻一个隐藏的验证容器，只看「有没有」会误判；必须看是否真的可见。
    const node = document.querySelector(
      'iframe[src*="verifycenter"], #vc_captcha_wrapper, .captcha_verify_container, .captcha-verify-container');
    out.captcha = Boolean(node && node.getBoundingClientRect().width > 0
      && getComputedStyle(node).display !== "none" && getComputedStyle(node).visibility !== "hidden");
  } catch (e) {}
  try {
    const r = await fetch("/aweme/v1/web/user/profile/self/?device_platform=webapp&aid=6383&channel=channel_pc_web", {
      credentials: "include", headers: {accept: "application/json"}
    });
    out.http = r.status;
    const j = await r.json();
    out.status_code = j.status_code;
    out.status_msg = String(j.status_msg || j.message || "");
    const u = j.user || (j.data && j.data.user) || {};
    out.sec_uid = String(u.sec_uid || "");
    out.nickname = String(u.nickname || "");
  } catch (e) { out.error = String(e); }
  return out;
}"""

PROBE_SPECS: dict[str, dict[str, Any]] = {
    "douyin": {
        "url": "https://www.douyin.com/",
        "js": _DOUYIN_SELF_JS,
        "cookies": ("sessionid", "sessionid_ss"),
    },
}

PROBE_MAX_AGE = 6 * 3600      # 判活结果缓存 6 小时：抖音会话本身也就这个量级
_PROBE_LOCKS: dict[str, threading.Lock] = {}
_PROBE_LOCKS_GUARD = threading.Lock()


def _probe_path(plugin_id: str) -> Path:
    return state_root() / "probe" / f"{plugin_id}.json"


def cached_probe(plugin_id: str) -> dict[str, Any] | None:
    """上一次判活的结果；只读文件，不开浏览器。"""
    try:
        data = json.loads(_probe_path(plugin_id).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or not data.get("state"):
        return None
    age = int(time.time()) - int(data.get("checked_at") or 0)
    data["age_sec"] = max(0, age)
    data["fresh"] = age <= PROBE_MAX_AGE
    return data


def _save_probe(plugin_id: str, data: dict[str, Any]) -> dict[str, Any]:
    path = _probe_path(plugin_id)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass
    return data


def invalidate_probe(plugin_id: str) -> None:
    """登录/登出后把判活结果作废：下一次同步或设置页会重新问平台。

    不清的话，刚扫码登录完，同步前还会读到上一次的 invalid，
    用户就会看到「明明登录了却说要我登录」。
    """
    try:
        _probe_path(plugin_id).unlink()
    except OSError:
        pass


def login_gate(plugin_id: str) -> str | None:
    """同步个人化数据前的登录闸：返回要转告用户的话，None 表示放行。

    抖音的 /follow 页对游客会兜底给推荐内容，插件抓下来当关注流返回，
    等于把「推荐」混进了「关注」。所以必须先在宿主这层确认登录有效，
    再让插件开浏览器；探测失败（unknown）时放行，避免因为一次网络抽风
    把同步整个挡死。
    """
    if plugin_id not in PROBE_SPECS:
        return None
    cached = cached_probe(plugin_id)
    data = cached if cached and cached.get("fresh") else probe(plugin_id)
    state = str((data or {}).get("state") or "")
    message = str((data or {}).get("message") or "").strip()
    if state == "invalid":
        return message or "登录已失效，需要重新扫码"
    if state == "captcha":
        return message or "平台要求先过人机验证"
    return None


def _classify_douyin(value: dict[str, Any], has_cookie: bool = True) -> tuple[str, str]:
    """把 profile/self 的答复翻成四态：ok / invalid / captcha / unknown。

    判定顺序很重要：status_code=8 是「没登录/已失效」的权威答复，
    不能被页面上残留的验证容器推翻。
    """
    if value.get("error"):
        return "unknown", "页面里没能发出判活请求：" + str(value.get("error"))[:160]
    code = value.get("status_code")
    msg = str(value.get("status_msg") or "").strip()
    if code == 8:
        if has_cookie:
            return "invalid", "登录已失效：抖音返回 status_code=8，需要重新扫码"
        return "invalid", "抖音未登录：本机没有可用的登录 cookie，先扫码"
    if code == 0 and value.get("sec_uid"):
        name = str(value.get("nickname") or "").strip()
        return "ok", "登录有效" + (f"（{name}）" if name else "")
    if code == 2154 or "验证" in msg:
        return "captcha", "抖音要求先过人机验证" + (f"（{msg}）" if msg else "")
    if value.get("captcha"):
        return "captcha", "抖音弹了人机验证；去专用 Chrome 里完成验证再点一次「检查登录」"
    if code is None:
        return "unknown", "抖音没返回可解析的 JSON" + (f"（HTTP {value.get('http')}）" if value.get("http") else "")
    return "unknown", f"抖音没给明确答复（status_code={code}" + (f"，{msg}" if msg else "") + "）"


def probe(plugin_id: str) -> dict[str, Any]:
    """真去平台问一次「我还登录着吗」，结果落盘供设置页复用。"""
    spec = SPECS.get(plugin_id)
    if spec is None:
        raise KeyError(f"{plugin_id} 没有内置登录流程")
    probe_spec = PROBE_SPECS.get(plugin_id)
    now = int(time.time())
    if probe_spec is None:
        return {"plugin": plugin_id, "state": "unknown", "supported": False,
                "message": "这个平台还没有在线判活接口，只能确认 cookie 是否存在",
                "checked_at": now}

    with _PROBE_LOCKS_GUARD:
        lock = _PROBE_LOCKS.setdefault(plugin_id, threading.Lock())
    if not lock.acquire(blocking=False):
        cached = cached_probe(plugin_id) or {}
        return {**cached, "plugin": plugin_id, "busy": True,
                "message": "正在检查登录态，稍等几秒再看"}
    # 有 cookie 文件（或 CDP 档案里有 sessionid）才算「登录过」；
    # 没有的话 status_code=8 要说「未登录」，而不是「失效」。
    has_cookie = False
    try:
        cookie_path = _cookie_path(plugin_id)
        if plugin_id in ("douyin",):
            has_cookie = bool(set(_cookie_names(plugin_id)) & set(probe_spec["cookies"]))
        else:
            has_cookie = cookie_path.is_file()
        if not has_cookie and browser_cdp.enabled():
            names = {n.lower() for n in browser_cdp.cookie_names(str(spec["domain"]))}
            has_cookie = any(str(c).lower() in names for c in probe_spec["cookies"])
    except Exception:
        has_cookie = _cookie_path(plugin_id).is_file()

    try:
        from plugin_runtime.capabilities import probe_page

        try:
            result = probe_page(
                plugin_id=plugin_id,
                url=str(probe_spec["url"]),
                js=str(probe_spec["js"]),
                cookie_file=cookie_path if cookie_path.is_file() else None,
                cookie_domain=str(spec["domain"]),
            )
        except Exception as exc:
            state, message = "unknown", "打不开页面，无法确认登录态：" + f"{type(exc).__name__}: {exc}"[:200]
            value: dict[str, Any] = {}
        else:
            value = result.get("value") if isinstance(result, dict) else {}
            if not isinstance(value, dict):
                value = {}
            state, message = _classify_douyin(value, has_cookie=has_cookie)

        data: dict[str, Any] = {"plugin": plugin_id, "state": state, "message": message,
                                "checked_at": int(time.time()), "supported": True}
        if value.get("sec_uid"):
            data["sec_uid"] = str(value.get("sec_uid"))
        if value.get("nickname"):
            data["nickname"] = str(value.get("nickname"))
        if value.get("status_code") is not None:
            data["status_code"] = value.get("status_code")
        return _save_probe(plugin_id, data)
    finally:
        lock.release()

def session_state(plugin_id: str) -> str | None:
    session = _SESSIONS.get(plugin_id)
    return session.state if session is not None else None


def logout(plugin_id: str) -> dict[str, Any]:
    removed = []
    with _LOCK:
        session = _SESSIONS.pop(plugin_id, None)
    if session is not None:
        session.stop.set()
        session.thread.join(8)
        removed.append("登录窗口")

    cookie_path = _cookie_path(plugin_id)
    if cookie_path.exists():
        cookie_path.unlink()
        removed.append("cookie")
    invalidate_probe(plugin_id)

    if plugin_id == "bilibili":
        cred_path = _bili_credential_path()
        if cred_path.exists():
            cred_path.unlink()
            removed.append("bili CLI 凭证")

    if browser_cdp.enabled():
        spec = SPECS.get(plugin_id)
        result = browser_cdp.clear_cookies(str(spec["domain"])) if spec else False
        cleared = result is True
        clear_failed = result is None
        if cleared:
            removed.append("专用 Chrome cookie")

        # 别用 removed 判断“都清了”：sidecar 没运行时 clear_cookies() 会直接
        # 返回 False，但状态文件可能已经删掉，这时要说清楚 profile 里的登录态还在。
        running = browser_cdp.alive()
        parts: list[str] = []
        if "登录窗口" in removed:
            parts.append("登录窗口已关")
        if "cookie" in removed:
            parts.append("状态文件已删")
        if cleared:
            parts.append("专用 Chrome 的登录 cookie 已清")
        if clear_failed:
            parts.append("专用 Chrome 清理时出错，登录态可能还在")
        elif not running and browser_cdp.profile_dir().exists():
            parts.append("专用 Chrome 没在运行，profile 里的登录态还在")
        elif running and not cleared:
            parts.append("专用 Chrome 里没有清到该站点的 cookie（可能本来就没登录）")
        return {"plugin": plugin_id, "removed": removed,
                "message": "已退出：" + "；".join(parts) if parts else "本来就没有登录态"}

    profile = _profile_dir(plugin_id)
    profile_removed = False
    if profile.exists():
        for attempt in range(5):        # 窗口刚关时文件还被占着，等一下重试
            try:
                shutil.rmtree(profile)
                removed.append("登录 profile")
                profile_removed = True
                break
            except OSError:
                time.sleep(0.4)

    # 和 CDP 分支一样按实际结果说话：只删了 cookie 文件就别宣称 profile 也删了。
    parts: list[str] = []
    if "登录窗口" in removed:
        parts.append("登录窗口已关")
    if "cookie" in removed:
        parts.append("状态文件已删")
    if profile_removed:
        parts.append("登录窗口 profile 已删")
    elif profile.exists():
        parts.append("登录窗口 profile 没删掉（可能被占用）")
    return {"plugin": plugin_id, "removed": removed,
            "message": "已退出：" + "；".join(parts) if parts else "本来就没有登录态"}


def describe(plugin_id: str) -> dict[str, Any]:
    """给 /api/auth/<id> 用的静态说明，不触网。"""
    if plugin_id in SPECS:
        spec = SPECS[plugin_id]
        return {"plugin": plugin_id, "can_login": True, "label": spec["label"],
                "login_url": spec["url"], "impact": spec["impact"],
                "cookie_names": list(spec["cookies"])}
    if plugin_id in CLI_SPECS:
        spec = CLI_SPECS[plugin_id]
        return {"plugin": plugin_id, "can_login": False, "cli": True,
                "label": spec["label"], "hint": spec["hint"], "command": spec["command"]}
    return {"plugin": plugin_id, "can_login": False}