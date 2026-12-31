"""FastAPI 应用（003 T30）。

一个进程同时干两件事：托管前端静态文件、提供 /api。
绑定地址由入口 __main__ 控制，这里默认只给 127.0.0.1。
"""
from __future__ import annotations

from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from plugin_runtime.host import PluginHost

from . import __version__, market, settings as settings_mod
from .api import router
from .following import AccountsRunner, FollowingRunner
from .service import RefreshRunner, sync_installed
from .store import Store

WEB_DIST = Path(__file__).resolve().parents[1] / "web" / "dist"


def create_app(store: Store | None = None, plugins_dir: Path | None = None) -> FastAPI:
    from .watch import Scheduler
    from .harness import recover_runs
    @asynccontextmanager
    async def lifespan(app):
        recover_runs(app.state.store)
        app.state.scheduler.start()
        try: yield
        finally:
            app.state.scheduler.stop()
            recover_runs(app.state.store,shutdown=True)
    app = FastAPI(title="OneFeed", version=__version__, docs_url="/api/docs",
                  openapi_url="/api/openapi.json",lifespan=lifespan)
    app.state.store = store or Store()
    conf = settings_mod.load()
    app.state.settings = conf
    plugins_dir = Path(plugins_dir) if plugins_dir is not None \
        else settings_mod.resolve_plugins_dir(conf.get("plugins_dir", ""))
    # 这是本次进程真正认的插件目录：安装/更新后的重新发现必须回到这里。
    # 以前 _reload_plugins 重新读 settings，会把 create_app(plugins_dir=...) 传入的
    # 目录覆盖回默认目录；CI 没有默认 plugins/ 时，目录刷新就整段失效。
    app.state.plugins_dir = plugins_dir
    # 上次进程如果在换插件目录的中途被强杀，先把隐藏备份恢复/收尾，再登记插件。
    market.recover_installs(app.state.store, plugins_dir)
    sync_installed(app.state.store, plugins_dir)
    app.state.refresher = RefreshRunner(
        app.state.store,
        host=PluginHost(plugins_dir=plugins_dir),
        limit=int(conf.get("per_plugin_limit") or 12),
        prune_days=int(conf.get("prune_days") or 14),
        auto_update=bool(conf.get("auto_update")),
    )
    # 关注流与主信息流共用同一个插件宿主，但进度/冷却/失败完全分开：
    # 关注页自己的同步按钮只推动 following 那一套。
    app.state.store.recover_following_runs()
    app.state.store.recover_following_runs("accounts")
    app.state.store.recover_following_runs("collect")
    app.state.following = FollowingRunner(
        app.state.store,
        host=app.state.refresher.host,
        limit=int(conf.get("per_plugin_limit") or 12),
    )
    # 收藏是第三条个人化流：和关注流同一个同步器，只是 feed 标签换成 collect。
    app.state.collect = FollowingRunner(
        app.state.store,
        host=app.state.refresher.host,
        limit=int(conf.get("per_plugin_limit") or 12),
        feed="collect",
    )
    # 关注名单是另一条账本：谁被我关注了，和「他们发了什么」分开同步。
    app.state.accounts = AccountsRunner(app.state.store, host=app.state.refresher.host)

    app.state.scheduler = Scheduler(app.state.store)
    app.include_router(router)
    _install_error_handlers(app)
    if WEB_DIST.is_dir():
        assets = WEB_DIST / "assets"
        if assets.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

        @app.get("/{full_path:path}")
        def _spa(full_path: str) -> FileResponse:
            """单页应用兜底：/market、/settings 这些前端路由都回 index.html。"""
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not Found")
            candidate = (WEB_DIST / full_path).resolve()
            if full_path and candidate.is_file() and WEB_DIST.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(WEB_DIST / "index.html")
    else:
        @app.get("/")
        def _no_web() -> dict:
            return {"ok": True, "hint": "前端还没构建：在 web/ 下跑 npm run build"}
    return app


def _error(code: str, message: str, hint: str, status: int) -> JSONResponse:
    return JSONResponse(status_code=status,
                        content={"error": {"code": code, "message": message, "hint": hint}})


def _install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail
        if isinstance(detail, dict) and "code" in detail:
            return _error(detail["code"], detail.get("message", ""), detail.get("hint", ""),
                          exc.status_code)
        return _error("http_error", str(detail), "", exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(x) for x in first.get("loc", [])[1:]) or "参数"
        return _error("bad_request", f"{field}: {first.get('msg', '参数不合法')}",
                      str(first.get("ctx") or ""), 422)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        return _error("internal_error", f"{type(exc).__name__}: {exc}",
                      "看服务端控制台日志", 500)