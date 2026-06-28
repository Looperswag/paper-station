#!/usr/bin/env python3
"""用当前向量模型全量重嵌入，清除旧/混合向量缓存。

切换 Embedding 模型（如从 hashing 降级切到 BGE-M3）后必须跑一次，否则库内
会残留旧模型向量、与新向量混用导致相关性失真。降级模式下会拒绝运行。

用法（在 backend/ 下）：
    python scripts/reembed.py            # 仅当签名失配时重嵌
    python scripts/reembed.py --force    # 强制全量重嵌
"""
from __future__ import annotations

import argparse
import os
import sys

# 让 `import app...` 生效，并统一以 backend/ 为工作目录（.env、data/ 一致）。
_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _BACKEND_DIR)
os.chdir(_BACKEND_DIR)

from app.persistence.store import Store  # noqa: E402
from app.services.pipeline_service import PipelineService  # noqa: E402
from app.utils.config import Config  # noqa: E402
from app.utils.logging_setup import setup_logging  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="全量重嵌入论文向量")
    parser.add_argument("--force", action="store_true", help="即使签名一致也强制重嵌")
    args = parser.parse_args()

    env_file = os.path.join(_BACKEND_DIR, ".env")
    config = Config.load(env_file if os.path.exists(env_file) else None)
    setup_logging(config.get("LOG_LEVEL", "INFO"))

    store = Store(config.get("DB_URL", "sqlite:///data/runtime/paper_station.db"))
    try:
        service = PipelineService(config, store)
        if service.embedder.is_fallback:
            print("✗ 当前为 hashing 降级模式，拒绝重嵌入。请先安装 sentence-transformers。")
            return 1
        print(f"向量模型签名：{service.embedder.signature}")
        print(f"重嵌前各模型计数：{store.count_embeddings_by_model()}")
        result = service.reembed_all(force=args.force)
        print(f"结果：{result}")
        print(f"重嵌后各模型计数：{store.count_embeddings_by_model()}")
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
