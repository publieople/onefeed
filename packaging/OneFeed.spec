# -*- mode: python ; coding: utf-8 -*-
"""OneFeed 的 onedir 打包描述。

onedir 而不是 onefile：启动快，插件 worker 复用同一个 exe，杀进程也干净。
前端产物与插件都放进 _internal/，因为运行时路径是 Path(__file__).parents[1]
（冻结后 = _internal），和仓库里的 web/dist、plugins/ 一一对应。
"""
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

# SPECPATH 是 spec 所在目录（packaging/），仓库根在它上一层。
ROOT = Path(SPECPATH).resolve().parent
STAGING = ROOT / 'packaging' / '.staging'

datas = [
    (str(ROOT / 'web' / 'dist'), 'web/dist'),
    (str(ROOT / 'fixtures'), 'fixtures'),
]
# playwright 的 node driver 是普通数据文件，不收集的话浏览器采集在打包版里直接报错。
datas += collect_data_files('playwright')
if (STAGING / 'plugins').is_dir():
    datas.append((str(STAGING / 'plugins'), 'plugins'))

binaries = collect_dynamic_libs('quickjs')

hiddenimports = [
    'playwright',
    'playwright.sync_api',
    'quickjs',
    'uvicorn.logging',
    'uvicorn.loops.auto',
    'uvicorn.protocols.http.auto',
    'uvicorn.protocols.websockets.auto',
    'uvicorn.lifespan.on',
]

a = Analysis(
    [str(ROOT / 'packaging' / 'entry.py')],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=['tkinter', '_tkinter', 'pytest'],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='OneFeed',
    debug=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='OneFeed',
)