"""把每日 digest 另存为本地 Markdown（含链接），便于归档与离线查看。"""
from __future__ import annotations

import logging
import os
from pathlib import Path

from app.digest.builder import render_markdown
from app.models.paper import Digest

logger = logging.getLogger(__name__)


def default_output_dir() -> str:
    """默认归档目录：仓库根下的 digests/。"""
    repo_root = Path(__file__).resolve().parents[3]
    return str(repo_root / "digests")


def save_markdown(digest: Digest, output_dir: str = "") -> Path:
    """写入 `<output_dir>/<date>.md`，返回路径。"""
    target_dir = output_dir or default_output_dir()
    os.makedirs(target_dir, exist_ok=True)
    path = Path(target_dir) / f"{digest.date}.md"
    path.write_text(render_markdown(digest), encoding="utf-8")
    logger.info("已归档 Markdown：%s", path)
    return path
