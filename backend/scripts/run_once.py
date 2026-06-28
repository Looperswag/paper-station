#!/usr/bin/env python3
"""手动跑一次完整流水线（脱离调度，便于测试与首跑）。

用法（在 backend/ 下）：
    python scripts/run_once.py                # 采集->排名->分析->生成 digest，打印 Markdown
    python scripts/run_once.py --limit 8      # 仅对前 8 篇做 LLM 分析（控时/控成本）
    python scripts/run_once.py --no-enrich    # 跳过全文抓取（更快）
    python scripts/run_once.py --push         # 同时通过已配置渠道推送
    python scripts/run_once.py --rebuild-profile  # 重建兴趣画像
"""
from __future__ import annotations

import argparse
import os
import sys

# 让 `import app...` 生效，并统一以 backend/ 为工作目录（.env、data/ 一致）。
_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _BACKEND_DIR)
os.chdir(_BACKEND_DIR)

from app.digest.builder import render_markdown  # noqa: E402
from app.persistence.store import Store  # noqa: E402
from app.services.pipeline_service import PipelineService  # noqa: E402
from app.utils.config import Config  # noqa: E402
from app.utils.logging_setup import setup_logging  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="跑一次论文情报流水线")
    parser.add_argument("--limit", type=int, default=None, help="LLM 分析的前 N 篇（默认取配置）")
    parser.add_argument("--no-enrich", action="store_true", help="跳过全文抓取")
    parser.add_argument("--push", action="store_true", help="推送到已配置渠道")
    parser.add_argument("--rebuild-profile", action="store_true", help="重建兴趣画像")
    parser.add_argument("--reembed", action="store_true", help="先全量重嵌入（切换向量模型后用）")
    args = parser.parse_args()

    env_file = os.path.join(_BACKEND_DIR, ".env")
    config = Config.load(env_file if os.path.exists(env_file) else None)
    setup_logging(config.get("LOG_LEVEL", "INFO"))

    store = Store(config.get("DB_URL", "sqlite:///data/runtime/paper_station.db"))
    try:
        service = PipelineService(config, store)
        if args.reembed:
            print(f"重嵌入：{service.reembed_all()}")
        digest = service.run(
            analyze_n=args.limit,
            enrich=not args.no_enrich,
            rebuild_profile=args.rebuild_profile,
            push=args.push,
        )
    finally:
        store.close()

    print("\n" + "=" * 70)
    print(render_markdown(digest))
    if not digest.entries:
        print("（本轮无结果：可能是网络受限或时间窗口内无新内容。）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
