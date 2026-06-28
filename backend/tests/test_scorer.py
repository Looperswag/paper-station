from datetime import timedelta

import pytest

from app.models.paper import Impact, Paper, ScoreBreakdown, ScoredPaper, utcnow
from app.ranking.scorer import Scorer
from app.ranking.weights import Weights

pytestmark = pytest.mark.unit


def _scored(pid: str, cos_rel: float, llm_score: float, model: str = "deepseek-v4-pro") -> ScoredPaper:
    return ScoredPaper(
        paper=_paper(pid),
        score=ScoreBreakdown(
            relevance=cos_rel, engagement=0.5, authority=0.5,
            recency=0.5, novelty=0.5, composite=0.0,
        ),
        impact=Impact(relevance_score=llm_score, model=model),
    )


def _paper(pid: str, *, metrics=None, published=None, source="arxiv") -> Paper:
    return Paper(
        id=pid,
        source=source,
        url=f"https://x/{pid}",
        title=pid,
        abstract="abstract",
        published_at=published or utcnow(),
        metrics=metrics or {},
    )


@pytest.fixture
def scorer() -> Scorer:
    return Scorer(Weights())


def test_engagement_increases_score(scorer):
    now = utcnow()
    papers = [_paper("low"), _paper("high", metrics={"stars": 500.0})]
    ranked = scorer.score_papers(papers, {}, None, (), now)
    by_id = {sp.paper.id: sp for sp in ranked}
    assert by_id["high"].score.engagement > by_id["low"].score.engagement
    assert by_id["high"].score.composite > by_id["low"].score.composite


def test_recency_decays(scorer):
    now = utcnow()
    papers = [
        _paper("fresh", published=now),
        _paper("old", published=now - timedelta(hours=72)),
    ]
    ranked = scorer.score_papers(papers, {}, None, (), now)
    by_id = {sp.paper.id: sp for sp in ranked}
    assert by_id["fresh"].score.recency > by_id["old"].score.recency


def test_seen_penalized_by_novelty(scorer):
    now = utcnow()
    papers = [_paper("seen", published=now), _paper("new", published=now)]
    ranked = scorer.score_papers(papers, {}, None, recent_ids=("seen",), now=now)
    by_id = {sp.paper.id: sp for sp in ranked}
    assert by_id["seen"].score.novelty < by_id["new"].score.novelty
    assert by_id["new"].rank == 1


def test_ranks_are_contiguous(scorer):
    now = utcnow()
    papers = [_paper(f"p{i}", metrics={"stars": float(i)}) for i in range(5)]
    ranked = scorer.score_papers(papers, {}, None, (), now)
    assert [sp.rank for sp in ranked] == [1, 2, 3, 4, 5]
    composites = [sp.score.composite for sp in ranked]
    assert composites == sorted(composites, reverse=True)


# ----------------------------------------------------- 两段式 LLM 重排
def test_rescore_promotes_high_llm_score():
    scorer = Scorer(Weights(llm_relevance_blend=0.6))
    # A 余弦高但 LLM 判低相关；B 余弦低但 LLM 判高相关 -> B 应被提到前面
    a = _scored("A", cos_rel=0.9, llm_score=0.1)
    b = _scored("B", cos_rel=0.3, llm_score=0.95)
    ranked = scorer.rescore_with_llm([a, b])
    assert ranked[0].paper.id == "B"
    assert [sp.rank for sp in ranked] == [1, 2]
    by_id = {sp.paper.id: sp for sp in ranked}
    assert by_id["B"].score.relevance > by_id["A"].score.relevance


def test_rescore_skips_heuristic_and_none():
    scorer = Scorer(Weights(llm_relevance_blend=0.6))
    h = _scored("H", cos_rel=0.8, llm_score=0.0, model="heuristic")
    n = ScoredPaper(paper=_paper("N"), score=ScoreBreakdown(relevance=0.7), impact=None)
    ranked = scorer.rescore_with_llm([h, n])
    by_id = {sp.paper.id: sp for sp in ranked}
    assert by_id["H"].score.relevance == 0.8  # 启发式不混合
    assert by_id["N"].score.relevance == 0.7  # 无 impact 不混合


def test_rescore_blend_zero_is_noop():
    scorer = Scorer(Weights(llm_relevance_blend=0.0))
    a = _scored("A", cos_rel=0.9, llm_score=0.1)
    b = _scored("B", cos_rel=0.3, llm_score=0.95)
    ranked = scorer.rescore_with_llm([a, b])
    assert [sp.paper.id for sp in ranked] == ["A", "B"]  # 原样返回，不重排
    assert ranked[0].score.relevance == 0.9
