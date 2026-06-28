"""跨源去重与合并：RawItem[] -> Paper[]。

两步：
1. 按 canonical_id 分组（arXiv 与 HuggingFace 因共用 arXiv id 自动合并，
   HF 的 upvotes 成为该论文的 engagement 信号）；
2. 对结果再做标题近重复合并（rapidfuzz），消解「同一工作不同来源不同 id」。
合并遵循不可变约定：始终构造新对象，不修改输入。
"""
from __future__ import annotations

import logging
import re
from typing import Dict, List, Sequence

from app.models.paper import Paper, RawItem, utcnow

logger = logging.getLogger(__name__)

# 主源优先级（数值小者优先作为元数据基准）。
_SOURCE_PRIORITY = {"arxiv": 0, "huggingface": 1, "blog": 2, "github": 3, "x": 4}
_TITLE_DUP_THRESHOLD = 92  # rapidfuzz token_set_ratio
_NORM_RE = re.compile(r"[^a-z0-9一-鿿]+")


def _source_rank(source: str) -> int:
    return _SOURCE_PRIORITY.get(source.split(":")[0], 9)


def _norm_title(title: str) -> str:
    return _NORM_RE.sub(" ", (title or "").lower()).strip()


def _can_title_merge(a: Paper, b: Paper) -> bool:
    """两篇都是 arXiv 且 id 不同时，视为不同论文，禁止按标题合并（id 是权威）。"""
    if a.id.startswith("arxiv:") and b.id.startswith("arxiv:") and a.id != b.id:
        return False
    return True


def _merge_metrics(items: Sequence[RawItem]) -> Dict[str, float]:
    """同名指标取最大值（同一论文被多源报告，取最高热度）。"""
    merged: Dict[str, float] = {}
    for item in items:
        for key, value in item.metrics.items():
            merged[key] = max(merged.get(key, 0.0), float(value))
    return merged


def _merge_group(items: Sequence[RawItem]) -> Paper:
    """把同一 canonical_id 的若干 RawItem 合并为一个 Paper。"""
    ordered = sorted(items, key=lambda it: _source_rank(it.source))
    primary = ordered[0]

    abstract = max((it.summary_text for it in ordered), key=len, default="")
    authors = max((it.authors for it in ordered), key=len, default=())
    pdf_url = next((it.pdf_url for it in ordered if it.pdf_url), None)
    published = min(
        (it.published_at for it in ordered if it.published_at), default=None
    )
    categories = tuple(
        dict.fromkeys(c for it in ordered for c in it.categories)
    )
    sources = tuple(dict.fromkeys(it.source for it in ordered))
    extra: Dict[str, object] = {}
    for it in ordered:
        extra.update(it.extra)

    return Paper(
        id=primary.canonical_id,
        source=primary.source,
        url=primary.url,
        title=primary.title,
        abstract=abstract,
        authors=tuple(authors),
        published_at=published,
        pdf_url=pdf_url,
        categories=categories,
        sources=sources,
        metrics=_merge_metrics(ordered),
        extra=extra,
        collected_at=utcnow(),
    )


def _merge_papers(a: Paper, b: Paper) -> Paper:
    """把近重复的两个 Paper 合并（保留主源优先者为基准）。"""
    primary, other = sorted((a, b), key=lambda p: _source_rank(p.source))
    metrics = dict(primary.metrics)
    for key, value in other.metrics.items():
        metrics[key] = max(metrics.get(key, 0.0), float(value))
    extra = {**other.extra, **primary.extra}
    return Paper(
        id=primary.id,
        source=primary.source,
        url=primary.url,
        title=primary.title,
        abstract=max(primary.abstract, other.abstract, key=len),
        authors=primary.authors or other.authors,
        affiliations=primary.affiliations or other.affiliations,
        published_at=min(
            [d for d in (primary.published_at, other.published_at) if d],
            default=None,
        ),
        pdf_url=primary.pdf_url or other.pdf_url,
        full_text=primary.full_text or other.full_text,
        categories=tuple(dict.fromkeys(primary.categories + other.categories)),
        sources=tuple(dict.fromkeys(primary.sources + other.sources)),
        metrics=metrics,
        extra=extra,
        collected_at=utcnow(),
    )


def dedup(items: Sequence[RawItem]) -> List[Paper]:
    """去重主入口。"""
    # 第一步：按 canonical_id 分组合并
    groups: Dict[str, List[RawItem]] = {}
    for item in items:
        groups.setdefault(item.canonical_id, []).append(item)
    papers = [_merge_group(group) for group in groups.values()]

    # 第二步：标题近重复合并
    try:
        from rapidfuzz import fuzz
    except ImportError:
        logger.info("未安装 rapidfuzz，跳过标题近重复合并。")
        return papers

    merged: List[Paper] = []
    norm_titles: List[str] = []
    for paper in papers:
        norm = _norm_title(paper.title)
        hit = -1
        for idx, existing in enumerate(norm_titles):
            if not (existing and norm):
                continue
            if fuzz.token_set_ratio(norm, existing) < _TITLE_DUP_THRESHOLD:
                continue
            if not _can_title_merge(merged[idx], paper):
                continue
            hit = idx
            break
        if hit >= 0:
            merged[hit] = _merge_papers(merged[hit], paper)
        else:
            merged.append(paper)
            norm_titles.append(norm)
    if len(merged) < len(papers):
        logger.info("标题近重复合并：%d -> %d", len(papers), len(merged))
    return merged
