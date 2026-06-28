#!/usr/bin/env python3
"""立即推送「最新一期」Top5（邮件 + 微信）并本地归档 Markdown。

用于验证推送链路或手动补发当日榜单（不重新采集/分析）。用法（backend/ 下）：
    python scripts/push_now.py
"""
from __future__ import annotations

import os
import sys

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _BACKEND_DIR)
os.chdir(_BACKEND_DIR)

from app.digest.file_output import save_markdown  # noqa: E402
from app.digest.push.base import build_pushers, push_all  # noqa: E402
from app.models.paper import Digest  # noqa: E402
from app.persistence.store import Store  # noqa: E402
from app.utils.config import Config  # noqa: E402
from app.utils.logging_setup import setup_logging  # noqa: E402


def main() -> int:
    config = Config.load(".env" if os.path.exists(".env") else None)
    setup_logging(config.get("LOG_LEVEL", "INFO"))
    store = Store(config.get("DB_URL", "sqlite:///data/runtime/paper_station.db"))
    try:
        date = store.latest_digest_date()
        if not date:
            print("暂无 digest，请先运行 scripts/run_once.py")
            return 1
        digest = Digest(date=date, entries=tuple(store.get_digest_scored(date)))
        path = save_markdown(digest, config.get("DIGEST_OUTPUT_DIR", ""))
        print(f"已本地归档：{path}")

        results = push_all(build_pushers(config), digest)
        if not results:
            print("（无已启用的推送渠道；配置 SMTP_* / SERVERCHAN_KEY 后生效）")
        for r in results:
            print(f"  {r.channel}: {'✓ 成功' if r.ok else '✗ 失败'}  {r.detail}")
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
