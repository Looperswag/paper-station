"""HuggingFace Daily Papers 采集器。

`https://huggingface.co/api/daily_papers` 返回社区精选论文（多为 arXiv），自带
upvotes/comments 社区热度。其 source_id 用 arXiv id，可与 arXiv 源去重合并，
upvotes 直接成为该论文的 engagement 信号。
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, List

from app.collectors.base import BaseCollector, parse_iso
from app.models.paper import RawItem, utcnow
from app.utils.config import Config

logger = logging.getLogger(__name__)

_API = "https://huggingface.co/api/daily_papers"


class HuggingFaceCollector(BaseCollector):
    name = "huggingface"

    def __init__(self, config: Config, http=None) -> None:
        super().__init__(config, http)
        self.max_results = config.get_int("COLLECT_MAX_PER_SOURCE", 80)

    def collect(self, since: datetime) -> List[RawItem]:
        # HF Daily Papers 本身就是「人工精选近期」的新鲜度闸门（约 50 篇、有上限），
        # 不再叠加严格的 since 过滤（其精选批次可能比 arXiv firehose 晚几天），
        # 时效由排名的 recency 维度自然处理。
        data = self.http.get_json(_API)
        if not isinstance(data, list):
            logger.warning("HF daily_papers 返回非列表，降级跳过。")
            return []

        items: List[RawItem] = []
        for entry in data:
            item = self._to_item(entry)
            if item is not None:
                items.append(item)
            if len(items) >= self.max_results:
                break
        return items

    def _to_item(self, entry: Dict[str, Any]):
        paper = entry.get("paper") or entry
        paper_id = str(paper.get("id") or "").strip()
        title = (paper.get("title") or entry.get("title") or "").strip()
        if not paper_id or not title:
            return None

        authors = tuple(
            a.get("name", "")
            for a in paper.get("authors", [])
            if isinstance(a, dict) and a.get("name")
        )
        # published_at 取 arXiv 原始发表日（供时效打分），缺失则回退精选日
        published = parse_iso(paper.get("publishedAt") or entry.get("publishedAt"))
        upvotes = float(paper.get("upvotes", entry.get("upvotes", 0)) or 0)
        comments = float(entry.get("numComments", 0) or 0)
        looks_arxiv = paper_id[:4].isdigit() and "." in paper_id

        return RawItem(
            source="huggingface",
            source_id=paper_id,
            url=f"https://huggingface.co/papers/{paper_id}",
            title=title,
            summary_text=(paper.get("summary") or "").strip(),
            authors=authors,
            published_at=published,
            pdf_url=f"https://arxiv.org/pdf/{paper_id}" if looks_arxiv else None,
            metrics={"hf_upvotes": upvotes, "hf_comments": comments},
            extra={"hf_url": f"https://huggingface.co/papers/{paper_id}"},
            collected_at=utcnow(),
        )
