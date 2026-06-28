"""核心领域模型：原始条目 -> 规范化论文 -> 分析结果 -> 评分 -> 日报。

设计约定：
- 全部 frozen dataclass，列表字段一律用 tuple，保证不可变与可哈希友好；
- metrics/extra 等开放字段用 dict，按「只读」约定使用，绝不就地修改；
- 时间统一为 UTC 的 timezone-aware datetime。
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple


def utcnow() -> datetime:
    """当前 UTC 时间（timezone-aware）。"""
    return datetime.now(timezone.utc)


_ARXIV_RE = re.compile(r"(\d{4}\.\d{4,5})(v\d+)?")


def canonical_id(source: str, source_id: str, url: str, title: str) -> str:
    """生成跨源稳定的论文 ID。

    - arXiv 统一抹掉版本号（2401.01234v2 -> arxiv:2401.01234），便于多源合并；
    - 其它源回退为 url（规范化）或 标题 的短哈希。
    """
    match = _ARXIV_RE.search(source_id) or _ARXIV_RE.search(url)
    if match:
        return f"arxiv:{match.group(1)}"
    basis = (url or source_id or title).strip().lower().rstrip("/")
    digest = hashlib.sha1(basis.encode("utf-8")).hexdigest()[:16]
    return f"{source.split(':')[0]}:{digest}"


@dataclass(frozen=True)
class RawItem:
    """采集器统一输出的原始条目（未去重、未增强）。"""

    source: str  # arxiv / huggingface / github / blog:openai / x ...
    source_id: str  # 源内唯一标识（arxiv id / repo full_name / 文章 url）
    url: str
    title: str
    summary_text: str = ""  # 摘要 / 描述
    authors: Tuple[str, ...] = ()
    published_at: Optional[datetime] = None
    pdf_url: Optional[str] = None
    categories: Tuple[str, ...] = ()
    metrics: Dict[str, float] = field(default_factory=dict)  # stars/likes/comments...
    extra: Dict[str, Any] = field(default_factory=dict)
    collected_at: datetime = field(default_factory=utcnow)

    @property
    def canonical_id(self) -> str:
        return canonical_id(self.source, self.source_id, self.url, self.title)


@dataclass(frozen=True)
class Paper:
    """跨源去重 + 正文增强后的规范化论文。"""

    id: str
    source: str  # 主源
    url: str
    title: str
    abstract: str = ""
    authors: Tuple[str, ...] = ()
    affiliations: Tuple[str, ...] = ()
    published_at: Optional[datetime] = None
    pdf_url: Optional[str] = None
    full_text: Optional[str] = None
    categories: Tuple[str, ...] = ()
    sources: Tuple[str, ...] = ()  # 出现过的所有源
    metrics: Dict[str, float] = field(default_factory=dict)
    extra: Dict[str, Any] = field(default_factory=dict)
    collected_at: datetime = field(default_factory=utcnow)

    @property
    def text_for_embedding(self) -> str:
        """供向量化 / 相关性计算的代表性文本。"""
        return f"{self.title}\n\n{self.abstract}".strip()


@dataclass(frozen=True)
class Summary:
    """结构化总结（LLM 或抽取式）。"""

    tldr: str = ""  # 一句话结论（列表/卡片用）
    summary: str = ""  # 3~4 句核心总结（日报/阅读器主展示）
    contributions: Tuple[str, ...] = ()
    method: str = ""
    results: str = ""
    limitations: str = ""
    tags: Tuple[str, ...] = ()
    model: str = ""  # 产出模型名，或 "extractive"


@dataclass(frozen=True)
class Impact:
    """对用户的个性化影响分析。"""

    relevance_reason: str = ""
    takeaways: Tuple[str, ...] = ()
    action: str = ""
    relevance_score: float = 0.0  # LLM 自评相关性 0~1（可选）
    model: str = ""


@dataclass(frozen=True)
class ScoreBreakdown:
    """综合评分及各维度分项（均归一到 0~1）。"""

    relevance: float = 0.0
    engagement: float = 0.0
    authority: float = 0.0
    recency: float = 0.0
    novelty: float = 0.0
    composite: float = 0.0


@dataclass(frozen=True)
class ScoredPaper:
    """论文 + 分析 + 评分 + 名次（digest / 列表的统一载体）。"""

    paper: Paper
    score: ScoreBreakdown
    summary: Optional[Summary] = None
    impact: Optional[Impact] = None
    rank: int = 0


@dataclass(frozen=True)
class Digest:
    """某日的 Top-N 日报。"""

    date: str  # YYYY-MM-DD（本地时区）
    entries: Tuple[ScoredPaper, ...] = ()
    generated_at: datetime = field(default_factory=utcnow)
    channels_pushed: Tuple[str, ...] = ()
