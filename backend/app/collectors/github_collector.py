"""GitHub 采集器：近期新建、按 star 排序的 AI 相关仓库（常含开源论文实现）。

用 Search API（无 token 也能跑，限额较低；配 GITHUB_TOKEN 提升限额）。
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List

from app.collectors.base import BaseCollector, parse_iso
from app.models.paper import RawItem, utcnow
from app.utils.config import Config

logger = logging.getLogger(__name__)

_API = "https://api.github.com/search/repositories"
_TOPICS = ["llm", "large-language-models", "agents", "diffusion-models", "rag"]


class GithubCollector(BaseCollector):
    name = "github"

    def __init__(self, config: Config, http=None) -> None:
        super().__init__(config, http)
        self.token = config.get("GITHUB_TOKEN", "")
        self.per_topic = max(5, config.get_int("COLLECT_MAX_PER_SOURCE", 80) // len(_TOPICS))

    def _headers(self) -> Dict[str, str]:
        headers = {"Accept": "application/vnd.github+json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def collect(self, since: datetime) -> List[RawItem]:
        # 取稍宽的创建时间窗口，避免漏掉近几日新建仓库
        created_after = (since - timedelta(days=2)).strftime("%Y-%m-%d")
        seen: Dict[str, RawItem] = {}
        for topic in _TOPICS:
            params = {
                "q": f"topic:{topic} created:>={created_after}",
                "sort": "stars",
                "order": "desc",
                "per_page": self.per_topic,
            }
            try:
                data = self.http.get_json(_API, params=params, headers=self._headers())
            except Exception as exc:
                logger.warning("GitHub topic=%s 查询失败（跳过）：%s", topic, exc)
                continue
            for repo in data.get("items", []):
                item = self._to_item(repo)
                if item is not None:
                    seen[item.source_id] = item  # 跨 topic 去重
        return list(seen.values())

    def _to_item(self, repo: Dict[str, Any]):
        full_name = repo.get("full_name")
        if not full_name:
            return None
        owner = (repo.get("owner") or {}).get("login", "")
        return RawItem(
            source="github",
            source_id=full_name,
            url=repo.get("html_url", ""),
            title=full_name,
            summary_text=(repo.get("description") or "").strip(),
            authors=(owner,) if owner else (),
            published_at=parse_iso(repo.get("created_at")),
            categories=tuple(repo.get("topics", []) or ()),
            metrics={
                "stars": float(repo.get("stargazers_count", 0) or 0),
                "forks": float(repo.get("forks_count", 0) or 0),
            },
            extra={
                "language": repo.get("language") or "",
                "updated_at": repo.get("updated_at") or "",
            },
            collected_at=utcnow(),
        )
