"""综合评分器：把多维信号归一并加权成 composite，产出排序后的 ScoredPaper。"""
from __future__ import annotations

import logging
import math
from dataclasses import replace
from datetime import datetime
from typing import Dict, List, Optional, Sequence

import numpy as np

from app.embeddings.embedding_service import cosine
from app.models.paper import Paper, ScoreBreakdown, ScoredPaper, utcnow
from app.ranking.weights import Weights, authority_for

logger = logging.getLogger(__name__)

# engagement 各指标的相对权重（社区点赞比 star 更稀缺、信号更强）。
_METRIC_WEIGHTS = {
    "hf_upvotes": 3.0,
    "hf_comments": 2.0,
    "stars": 1.0,
    "forks": 0.5,
    "x_likes": 1.5,
    "x_reposts": 2.0,
}
_SEEN_NOVELTY = 0.2  # 近期已推送过的论文，新颖度降权


class Scorer:
    def __init__(self, weights: Weights) -> None:
        self.weights = weights

    def score_papers(
        self,
        papers: Sequence[Paper],
        embeddings: Dict[str, np.ndarray],
        profile_centroid: Optional[np.ndarray],
        recent_ids: Sequence[str] = (),
        now: Optional[datetime] = None,
    ) -> List[ScoredPaper]:
        if not papers:
            return []
        now = now or utcnow()
        recent = set(recent_ids)

        raw_engagement = [self._raw_engagement(p) for p in papers]
        max_raw = max(raw_engagement) if raw_engagement else 0.0

        scored: List[ScoredPaper] = []
        for paper, raw_eng in zip(papers, raw_engagement):
            relevance = self._relevance(paper, embeddings, profile_centroid)
            engagement = self._normalize_engagement(raw_eng, max_raw)
            authority = authority_for(paper.source)
            recency = self._recency(paper, now)
            novelty = _SEEN_NOVELTY if paper.id in recent else 1.0

            composite = self._composite(relevance, engagement, authority, recency, novelty)
            scored.append(
                ScoredPaper(
                    paper=paper,
                    score=ScoreBreakdown(
                        relevance=round(relevance, 4),
                        engagement=round(engagement, 4),
                        authority=round(authority, 4),
                        recency=round(recency, 4),
                        novelty=round(novelty, 4),
                        composite=round(composite, 4),
                    ),
                )
            )

        return self._sorted_ranked(scored)

    def rescore_with_llm(self, ranked: List[ScoredPaper]) -> List[ScoredPaper]:
        """两段式重排：对已有 LLM 影响分析的论文，把余弦相关性与 LLM 自评相关性
        混合后重算综合分并整体重排。无 LLM 分（启发式兜底）的论文保持不变。

        召回阶段（score_papers）用余弦排出 shortlist；本阶段用 LLM 的画像感知判断
        在 shortlist 内做精排，弥补纯余弦的精度不足。
        """
        beta = self.weights.llm_relevance_blend
        if beta <= 0:
            return ranked
        rescored: List[ScoredPaper] = []
        for sp in ranked:
            impact = sp.impact
            if impact is None or impact.model == "heuristic":
                rescored.append(sp)
                continue
            s = sp.score
            blended = (1 - beta) * s.relevance + beta * impact.relevance_score
            composite = self._composite(
                blended, s.engagement, s.authority, s.recency, s.novelty
            )
            rescored.append(
                replace(
                    sp,
                    score=replace(
                        s, relevance=round(blended, 4), composite=round(composite, 4)
                    ),
                )
            )
        return self._sorted_ranked(rescored)

    def _composite(
        self, relevance: float, engagement: float, authority: float,
        recency: float, novelty: float,
    ) -> float:
        w = self.weights
        return (
            w.relevance * relevance
            + w.engagement * engagement
            + w.authority * authority
            + w.recency * recency
            + w.novelty * novelty
        ) / w.total

    def _sorted_ranked(self, scored: List[ScoredPaper]) -> List[ScoredPaper]:
        """按综合分降序，重排名次（dataclass 不可变，重建带 rank 的对象）。"""
        scored = sorted(scored, key=lambda sp: sp.score.composite, reverse=True)
        return [replace(sp, rank=i) for i, sp in enumerate(scored, start=1)]

    def _relevance(
        self,
        paper: Paper,
        embeddings: Dict[str, np.ndarray],
        centroid: Optional[np.ndarray],
    ) -> float:
        if centroid is None:
            return 0.5  # 无画像时相关性中性，不左右排名
        vec = embeddings.get(paper.id)
        if vec is None:
            return 0.5
        return max(0.0, cosine(vec, centroid))

    def _raw_engagement(self, paper: Paper) -> float:
        return sum(
            _METRIC_WEIGHTS.get(key, 0.3) * float(value)
            for key, value in paper.metrics.items()
        )

    def _normalize_engagement(self, raw: float, max_raw: float) -> float:
        if max_raw <= 0:
            return 0.0
        return math.log1p(max(0.0, raw)) / math.log1p(max_raw)

    def _recency(self, paper: Paper, now: datetime) -> float:
        published = paper.published_at or paper.collected_at
        if not published:
            return 0.5
        age_hours = max(0.0, (now - published).total_seconds() / 3600.0)
        return 0.5 ** (age_hours / max(1.0, self.weights.recency_halflife_hours))
