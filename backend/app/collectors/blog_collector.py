"""大厂官方博客采集器（RSS 优先）。

覆盖 OpenAI / Anthropic / Google(AI·DeepMind·Research) / Meta AI。RSS 地址随官网
改版可能失效，故逐源容错：单个 feed 失败仅记 warning 跳过。可通过 .env 的
BLOG_FEEDS（JSON: {label: url}）覆盖默认清单。
"""
from __future__ import annotations

import html
import logging
import re
from datetime import datetime
from typing import Dict, List

from app.collectors.base import BaseCollector, parse_struct_time
from app.models.paper import RawItem, utcnow
from app.utils.config import Config

logger = logging.getLogger(__name__)

# 默认 feed（best-effort；失效可在 .env BLOG_FEEDS 覆盖）。
_DEFAULT_FEEDS: Dict[str, str] = {
    "openai": "https://openai.com/news/rss.xml",
    "anthropic": "https://www.anthropic.com/rss.xml",
    "googleai": "https://blog.google/technology/ai/rss/",
    "deepmind": "https://deepmind.google/blog/rss.xml",
    "googleresearch": "https://research.google/blog/rss/",
    "metaai": "https://ai.meta.com/blog/rss/",
}

_TAG_RE = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def _strip_html(text: str) -> str:
    return _WS.sub(" ", html.unescape(_TAG_RE.sub(" ", text or ""))).strip()


class BlogCollector(BaseCollector):
    name = "blog"

    def __init__(self, config: Config, http=None) -> None:
        super().__init__(config, http)
        override = config.get("BLOG_FEEDS")
        self.feeds: Dict[str, str] = (
            dict(override) if isinstance(override, dict) and override else dict(_DEFAULT_FEEDS)
        )
        self.max_per_feed = max(5, config.get_int("COLLECT_MAX_PER_SOURCE", 80) // 6)

    def collect(self, since: datetime) -> List[RawItem]:
        try:
            import feedparser
        except ImportError:
            logger.warning("未安装 feedparser，博客采集降级跳过。")
            return []

        items: List[RawItem] = []
        for label, url in self.feeds.items():
            try:
                text = self.http.get_text(url)
            except Exception as exc:
                logger.warning("博客源 %s 抓取失败（跳过）：%s", label, exc)
                continue
            feed = feedparser.parse(text)
            count = 0
            for entry in feed.entries:
                if count >= self.max_per_feed:
                    break
                published = parse_struct_time(
                    getattr(entry, "published_parsed", None)
                    or getattr(entry, "updated_parsed", None)
                )
                if published and published < since:
                    continue
                items.append(self._to_item(label, entry, published))
                count += 1
        return items

    def _to_item(self, label: str, entry, published) -> RawItem:
        summary = _strip_html(
            getattr(entry, "summary", "") or getattr(entry, "description", "")
        )
        authors = ()
        if getattr(entry, "author", ""):
            authors = (entry.author,)
        return RawItem(
            source=f"blog:{label}",
            source_id=getattr(entry, "link", "") or getattr(entry, "id", ""),
            url=getattr(entry, "link", ""),
            title=_strip_html(getattr(entry, "title", "")),
            summary_text=summary,
            authors=authors,
            published_at=published,
            metrics={},
            extra={"blog": label},
            collected_at=utcnow(),
        )
