"""排名权重与源权威先验（均可由 .env 覆盖）。"""
from __future__ import annotations

from dataclasses import dataclass

from app.utils.config import Config

# 源权威先验（0~1）。大厂官方博客最高，社区与预印本次之。
_AUTHORITY = {
    "blog:anthropic": 0.97,
    "blog:openai": 0.97,
    "blog:deepmind": 0.96,
    "blog:googleai": 0.93,
    "blog:googleresearch": 0.93,
    "blog:metaai": 0.93,
    "blog": 0.9,
    "huggingface": 0.72,
    "arxiv": 0.6,
    "github": 0.55,
    "x": 0.5,
}
_AUTHORITY_DEFAULT = 0.5


@dataclass(frozen=True)
class Weights:
    relevance: float = 0.35
    engagement: float = 0.20
    authority: float = 0.15
    recency: float = 0.15
    novelty: float = 0.15
    recency_halflife_hours: float = 36.0
    # 两段式重排：相关性 = (1-β)*余弦 + β*LLM自评（仅对有 LLM 影响分析的论文）
    llm_relevance_blend: float = 0.6

    @classmethod
    def from_config(cls, config: Config) -> "Weights":
        return cls(
            relevance=config.get_float("RANK_W_RELEVANCE", 0.35),
            engagement=config.get_float("RANK_W_ENGAGEMENT", 0.20),
            authority=config.get_float("RANK_W_AUTHORITY", 0.15),
            recency=config.get_float("RANK_W_RECENCY", 0.15),
            novelty=config.get_float("RANK_W_NOVELTY", 0.15),
            recency_halflife_hours=config.get_float("RANK_RECENCY_HALFLIFE_HOURS", 36.0),
            llm_relevance_blend=config.get_float("RANK_LLM_RELEVANCE_BLEND", 0.6),
        )

    @property
    def total(self) -> float:
        return (
            self.relevance
            + self.engagement
            + self.authority
            + self.recency
            + self.novelty
        ) or 1.0


def authority_for(source: str) -> float:
    """按源精确匹配，再退化到大类前缀匹配。"""
    if source in _AUTHORITY:
        return _AUTHORITY[source]
    prefix = source.split(":")[0]
    return _AUTHORITY.get(prefix, _AUTHORITY_DEFAULT)
