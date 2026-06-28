"""arXiv 采集器（官方 Atom API，免 key）。

文档：https://info.arxiv.org/help/api/index.html
按配置的分类拉取最近提交，按时间下界过滤。礼貌：单次请求即可，无需高频轮询。
"""
from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import List

from app.collectors.base import BaseCollector, parse_struct_time
from app.models.paper import RawItem, utcnow
from app.utils.config import Config

logger = logging.getLogger(__name__)

_API = "http://export.arxiv.org/api/query"
_WS = re.compile(r"\s+")
_ARXIV_ID = re.compile(r"(\d{4}\.\d{4,5}(?:v\d+)?)")


class ArxivCollector(BaseCollector):
    name = "arxiv"

    def __init__(self, config: Config, http=None) -> None:
        super().__init__(config, http)
        self.categories = config.get_list(
            "ARXIV_CATEGORIES", ["cs.AI", "cs.CL", "cs.LG", "cs.CV"]
        )
        self.max_results = config.get_int("COLLECT_MAX_PER_SOURCE", 80)

    def collect(self, since: datetime) -> List[RawItem]:
        try:
            import feedparser
        except ImportError:
            logger.warning("未安装 feedparser，arXiv 采集降级跳过。")
            return []

        # 用空格连接，交由 requests 编码为 '+'；切勿写死 '+OR+'（会被二次编码为 %2B）
        query = " OR ".join(f"cat:{c}" for c in self.categories)
        params = {
            "search_query": query,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
            "start": 0,
            "max_results": self.max_results,
        }
        text = self.http.get_text(_API, params=params)
        feed = feedparser.parse(text)

        items: List[RawItem] = []
        for entry in feed.entries:
            published = parse_struct_time(getattr(entry, "published_parsed", None))
            if published and published < since:
                continue  # 已按时间倒序，可在更早条目处提前停止，但保守起见全量过滤
            items.append(self._to_item(entry, published))
        return items

    def _to_item(self, entry, published) -> RawItem:
        raw_id = getattr(entry, "id", "") or ""
        match = _ARXIV_ID.search(raw_id)
        arxiv_id = match.group(1) if match else raw_id

        pdf_url = None
        for link in getattr(entry, "links", []):
            if getattr(link, "type", "") == "application/pdf":
                pdf_url = link.href
        if not pdf_url and match:
            pdf_url = f"https://arxiv.org/pdf/{arxiv_id}"

        authors = tuple(
            a.get("name", "") for a in getattr(entry, "authors", []) if a.get("name")
        )
        categories = tuple(
            t.get("term", "") for t in getattr(entry, "tags", []) if t.get("term")
        )
        primary = getattr(entry, "arxiv_primary_category", {}) or {}
        return RawItem(
            source="arxiv",
            source_id=arxiv_id,
            url=getattr(entry, "link", raw_id),
            title=_WS.sub(" ", getattr(entry, "title", "")).strip(),
            summary_text=_WS.sub(" ", getattr(entry, "summary", "")).strip(),
            authors=authors,
            published_at=published,
            pdf_url=pdf_url,
            categories=categories,
            metrics={},
            extra={
                "primary_category": primary.get("term", "") if isinstance(primary, dict) else "",
                "comment": getattr(entry, "arxiv_comment", ""),
            },
            collected_at=utcnow(),
        )
