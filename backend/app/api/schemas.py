"""API 响应 DTO（Pydantic v2），与领域模型解耦。"""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel

from app.models.paper import Digest, ScoredPaper


class SummaryDTO(BaseModel):
    tldr: str = ""
    summary: str = ""
    contributions: List[str] = []
    method: str = ""
    results: str = ""
    limitations: str = ""
    tags: List[str] = []
    model: str = ""


class ImpactDTO(BaseModel):
    relevance_reason: str = ""
    takeaways: List[str] = []
    action: str = ""
    relevance_score: float = 0.0


class ScoreDTO(BaseModel):
    relevance: float = 0.0
    engagement: float = 0.0
    authority: float = 0.0
    recency: float = 0.0
    novelty: float = 0.0
    composite: float = 0.0


class PaperCardDTO(BaseModel):
    """列表/头版用的精简卡片。"""

    id: str
    rank: int
    title: str
    url: str
    source: str
    sources: List[str] = []
    authors: List[str] = []
    published_at: Optional[datetime] = None
    composite: float = 0.0
    tldr: str = ""
    tags: List[str] = []
    impact_reason: str = ""

    @classmethod
    def from_scored(cls, sp: ScoredPaper) -> "PaperCardDTO":
        return cls(
            id=sp.paper.id,
            rank=sp.rank,
            title=sp.paper.title,
            url=sp.paper.url,
            source=sp.paper.source,
            sources=list(sp.paper.sources or (sp.paper.source,)),
            authors=list(sp.paper.authors[:8]),
            published_at=sp.paper.published_at,
            composite=sp.score.composite,
            tldr=sp.summary.tldr if sp.summary else "",
            tags=list(sp.summary.tags) if sp.summary else list(sp.paper.categories[:5]),
            impact_reason=sp.impact.relevance_reason if sp.impact else "",
        )


class PaperDetailDTO(BaseModel):
    id: str
    title: str
    url: str
    pdf_url: Optional[str] = None
    source: str
    sources: List[str] = []
    authors: List[str] = []
    affiliations: List[str] = []
    published_at: Optional[datetime] = None
    abstract: str = ""
    categories: List[str] = []
    has_full_text: bool = False
    summary: Optional[SummaryDTO] = None
    impact: Optional[ImpactDTO] = None
    score: Optional[ScoreDTO] = None

    @classmethod
    def from_scored(cls, sp: ScoredPaper) -> "PaperDetailDTO":
        p = sp.paper
        return cls(
            id=p.id,
            title=p.title,
            url=p.url,
            pdf_url=p.pdf_url,
            source=p.source,
            sources=list(p.sources or (p.source,)),
            authors=list(p.authors),
            affiliations=list(p.affiliations),
            published_at=p.published_at,
            abstract=p.abstract,
            categories=list(p.categories),
            has_full_text=bool(p.full_text),
            summary=SummaryDTO(**sp.summary.__dict__) if sp.summary else None,
            impact=ImpactDTO(
                relevance_reason=sp.impact.relevance_reason,
                takeaways=list(sp.impact.takeaways),
                action=sp.impact.action,
                relevance_score=sp.impact.relevance_score,
            )
            if sp.impact
            else None,
            score=ScoreDTO(**sp.score.__dict__) if sp.score else None,
        )


class PaperContentDTO(BaseModel):
    """阅读器正文。"""

    id: str
    title: str
    url: str
    pdf_url: Optional[str] = None
    content: str = ""
    is_full_text: bool = False
    lang: str = "zh"  # 当前返回语种
    translated: bool = False  # zh 时是否为机器翻译（false 表示回退原文）


class DigestDTO(BaseModel):
    date: str
    generated_at: Optional[datetime] = None
    channels_pushed: List[str] = []
    entries: List[PaperCardDTO] = []

    @classmethod
    def from_digest(cls, digest: Digest) -> "DigestDTO":
        return cls(
            date=digest.date,
            generated_at=digest.generated_at,
            channels_pushed=list(digest.channels_pushed),
            entries=[PaperCardDTO.from_scored(sp) for sp in digest.entries],
        )


class ChatTurn(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    paper_id: str
    query: str
    history: List[ChatTurn] = []


# ----------------------------------------------------------------- 批注
class AnnotationDTO(BaseModel):
    id: str
    paper_id: str
    type: str  # highlight | note | pen | box
    anchor: dict = {}  # 文本类: {lang, start, end, quote}
    geometry: dict = {}  # 画笔: {points}; 框选: {rect}
    color: str = ""
    comment: str = ""
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class AnnotationCreate(BaseModel):
    paper_id: str
    type: str
    anchor: dict = {}
    geometry: dict = {}
    color: str = ""
    comment: str = ""


class AnnotationUpdate(BaseModel):
    color: Optional[str] = None
    comment: Optional[str] = None


# ----------------------------------------------------------------- 反馈 / 画像
class FeedbackCreate(BaseModel):
    paper_id: str
    event: str  # like | dismiss | open | ask | annotate


class FeedbackEventDTO(BaseModel):
    paper_id: str
    event: str
    weight: float
    created_at: Optional[str] = None


class ProfileDTO(BaseModel):
    keywords: List[str] = []
    interests: str = ""  # 显式兴趣文件原文（可编辑）
    dim: Optional[int] = None
    signature: str = ""  # 当前画像质心所用向量模型签名
    feedback_counts: dict = {}  # 各类反馈累计次数


class InterestsUpdate(BaseModel):
    text: str
