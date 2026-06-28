"""标签归一：合并总结标签与源类别，去重截断。"""
from __future__ import annotations

from typing import Optional, Tuple

from app.models.paper import Paper, Summary

_MAX_TAGS = 6


def derive_tags(paper: Paper, summary: Optional[Summary]) -> Tuple[str, ...]:
    candidates = list(summary.tags) if summary else []
    candidates.extend(paper.categories)
    seen = set()
    result = []
    for tag in candidates:
        key = tag.strip().lower()
        if key and key not in seen:
            seen.add(key)
            result.append(tag.strip())
        if len(result) >= _MAX_TAGS:
            break
    return tuple(result)
