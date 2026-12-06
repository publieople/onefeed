"""PyInstaller 入口：一个 exe 同时当主程序和插件 worker。

冻结后 sys.executable 是 OneFeed.exe，宿主用 ["OneFeed.exe", "--plugin-worker", 插件目录,
方法, 参数JSON] 起子进程；这里先把这个分支拦下来交给 worker.main，其余参数原样给主程序。
"""
from __future__ import annotations

import multiprocessing
import sys


def main() -> int:
    argv = sys.argv[1:]
    if argv[:1] == ["--plugin-worker"]:
        from plugin_runtime.worker import main as worker_main
        return worker_main(argv[1:])
    from onefeed.__main__ import main as app_main
    return app_main(argv)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())