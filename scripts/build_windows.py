"""打 Windows 免安装包：PyInstaller onedir + 前端产物 + 随包插件 + 冒烟测试。

用法（仓库根目录）：
    uv run --with pyinstaller python scripts/build_windows.py
    uv run --with pyinstaller python scripts/build_windows.py --skip-smoke

产物：dist/OneFeed/OneFeed.exe（目录），以及 dist/OneFeed-<版本>-win64.zip。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

# CI 的 Windows runner 默认 cp1252 控制台，中文打印会直接抛 UnicodeEncodeError
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parents[1]
STAGING = ROOT / "packaging" / ".staging"
DIST = ROOT / "dist"
APP = DIST / "OneFeed"


def version() -> str:
    sys.path.insert(0, str(ROOT))
    import onefeed
    return onefeed.__version__


def stage_plugins() -> int:
    # 把插件仓库（或本仓库 plugins/）拷进 staging，忽略缓存与测试残留。
    source = ROOT.parent / "onefeed-plugins" / "plugins"
    if not source.is_dir():
        source = ROOT / "plugins"
    target = STAGING / "plugins"
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    count = 0
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules", ".git", "tests")
    for child in sorted(source.iterdir()):
        if not (child / "plugin.json").is_file():
            continue
        shutil.copytree(child, target / child.name, ignore=ignore)
        count += 1
    return count


def build() -> None:
    cmd = [sys.executable, "-m", "PyInstaller", str(ROOT / "packaging" / "OneFeed.spec"),
           "--noconfirm", "--distpath", str(DIST), "--workpath", str(ROOT / "build")]
    subprocess.run(cmd, cwd=str(ROOT), check=True)


def smoke() -> None:
    exe = APP / "OneFeed.exe"
    if not exe.is_file():
        raise SystemExit(f"没有产物：{exe}")
    # 不用系统临时目录：本机 %TEMP% 与 E:\tmp 都被拒写（sqlite 直接报
    # "unable to open database file"），冒烟会假失败。放仓库内、跑完删掉。
    home = ROOT / ".onefeed" / f"smoke-{os.getpid()}"
    shutil.rmtree(home, ignore_errors=True)
    home.mkdir(parents=True)
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    env = dict(os.environ, ONEFEED_HOME=str(home), ONEFEED_DEMO="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen([str(exe), "--no-browser", "--port", str(port)],
                            cwd=str(APP), env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace")
    base = f"http://127.0.0.1:{port}"
    health = None
    try:
        for _ in range(90):
            if proc.poll() is not None:
                raise SystemExit("进程提前退出：\n" + (proc.stdout.read() or "")[-3000:])
            try:
                with urllib.request.urlopen(base + "/api/health", timeout=2) as resp:
                    health = json.loads(resp.read().decode("utf-8"))
                break
            except Exception:
                time.sleep(1)
        if not health:
            raise SystemExit("90 秒内 /api/health 没起来")
        if health.get("version")!=version() or Path(health.get("db") or "").resolve()!= (home/"onefeed.db").resolve():
            raise SystemExit("冒烟端口不是本次隔离进程或数据库")
        print("  health: version",health.get("version"),"demo",health.get("demo"))
        for path,key in (("/api/watch/tasks","tasks"),("/api/watch/notifications?summary=true","unread"),
                         ("/api/rss/discovery/settings","rsshub_url"),("/api/agent/memory","notes"),("/api/plugin-drafts","drafts")):
            with urllib.request.urlopen(base+path,timeout=5) as resp:
                if key not in json.loads(resp.read().decode("utf-8")):
                    raise SystemExit("信息工作台 API 不可用："+path)
        with urllib.request.urlopen(base+"/workbench",timeout=5) as resp:
            if '<div id="root">' not in resp.read().decode("utf-8","replace"):
                raise SystemExit("信息工作台前端未打包")
        with urllib.request.urlopen(base + "/", timeout=5) as resp:
            body = resp.read().decode("utf-8", "replace")
        if '<div id="root">' not in body:
            raise SystemExit("首页不像前端产物，可能没打进去 web/dist")
        plugins = [p for p in health.get("platforms") or [] if p.get("state") != "missing"]
        print(f"  首页 OK · 平台 {len(plugins)} 个")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(home, ignore_errors=True)


def zip_package(ver: str) -> Path:
    target = DIST / f"OneFeed-{ver}-win64.zip"
    if target.exists():
        target.unlink()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(APP.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(DIST))
    return target


def find_iscc() -> Path | None:
    candidates = [
        os.environ.get("INNO_SETUP_ISCC"),
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe"),
        r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        r"C:\Program Files\Inno Setup 6\ISCC.exe",
    ]
    for raw in candidates:
        if raw and Path(raw).is_file():
            return Path(raw)
    return None


def installer(ver: str) -> Path | None:
    iscc = find_iscc()
    if not iscc:
        print("  没找到 Inno Setup（ISCC.exe），跳过 Setup.exe")
        return None
    cmd = [str(iscc), f"/DAppVersion={ver}", str(ROOT / "packaging" / "OneFeed.iss")]
    subprocess.run(cmd, cwd=str(ROOT / "packaging"), check=True)
    target = DIST / f"OneFeed-Setup-{ver}-win64.exe"
    return target if target.is_file() else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-smoke", action="store_true")
    parser.add_argument("--skip-installer", action="store_true")
    args = parser.parse_args()

    if not (ROOT / "web" / "dist" / "index.html").is_file():
        raise SystemExit("缺 web/dist/index.html：先在 web/ 里 npm run build")
    plugins = stage_plugins()
    print(f"  随包插件 {plugins} 个")
    build()
    if not args.skip_smoke:
        smoke()
    ver = version()
    zipped = zip_package(ver)
    size = zipped.stat().st_size / 1024 / 1024
    print(f"  产物 {zipped}（{size:.1f} MB）")
    if not args.skip_installer:
        setup = installer(ver)
        if setup:
            print(f"  安装包 {setup}（{setup.stat().st_size / 1024 / 1024:.1f} MB）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())