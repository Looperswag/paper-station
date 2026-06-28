"""统一日志初始化。模块内一律用 logging 而非 print。"""
from __future__ import annotations

import logging
import sys

_CONFIGURED = False


def setup_logging(level: str = "INFO") -> None:
    """配置根日志器（幂等）。"""
    global _CONFIGURED
    if _CONFIGURED:
        logging.getLogger().setLevel(level.upper())
        return

    handler = logging.StreamHandler(stream=sys.stderr)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
            datefmt="%H:%M:%S",
        )
    )
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())
    # 抑制第三方库的噪声
    for noisy in ("urllib3", "requests", "httpx", "trafilatura"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    _CONFIGURED = True
