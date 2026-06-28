#!/usr/bin/env python3
"""常驻定时调度：白天按 COLLECT_HOURS 增量采集；每晚 DIGEST_PUSH_HOUR:MINUTE
出 Top5 并推送（邮件 + 微信）+ 本地归档 Markdown。

用法（在 backend/ 下，需先 `pip install APScheduler`）：
    python scripts/run_scheduler.py
常驻后台：
    nohup python scripts/run_scheduler.py > scheduler.log 2>&1 &
（或用 launchd / tmux。机器在 22:00 需保持开机；休眠错过会在唤醒后补跑一次。）
"""
from __future__ import annotations

import os
import signal
import sys
import time

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _BACKEND_DIR)
os.chdir(_BACKEND_DIR)

from app.digest.scheduler import start_scheduler  # noqa: E402
from app.persistence.store import Store  # noqa: E402
from app.utils.config import Config  # noqa: E402
from app.utils.logging_setup import setup_logging  # noqa: E402


def main() -> int:
    env_file = os.path.join(_BACKEND_DIR, ".env")
    config = Config.load(env_file if os.path.exists(env_file) else None)
    setup_logging(config.get("LOG_LEVEL", "INFO"))
    store = Store(config.get("DB_URL", "sqlite:///data/runtime/paper_station.db"))

    scheduler = start_scheduler(config, store)
    if scheduler is None:
        print("调度器未启动（缺少 APScheduler？请 `pip install APScheduler`）")
        store.close()
        return 1

    print(
        f"调度器已启动：每日 {config.get_int('DIGEST_PUSH_HOUR', 22):02d}:"
        f"{config.get_int('DIGEST_PUSH_MINUTE', 0):02d} 推送 Top{config.get_int('DIGEST_TOP_N', 5)}"
        f"（邮件+微信+本地归档）。Ctrl+C 退出。"
    )

    stop = {"flag": False}

    def _handle(*_):
        stop["flag"] = True

    signal.signal(signal.SIGINT, _handle)
    signal.signal(signal.SIGTERM, _handle)
    try:
        while not stop["flag"]:
            time.sleep(1)
    finally:
        scheduler.shutdown(wait=False)
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
