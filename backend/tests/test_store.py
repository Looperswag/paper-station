import numpy as np
import pytest

from app.models.paper import Impact, ScoreBreakdown, ScoredPaper, Summary
from app.persistence.store import Store

pytestmark = pytest.mark.unit


def test_paper_roundtrip(store: Store, sample_paper):
    store.upsert_paper(sample_paper)
    got = store.get_paper(sample_paper.id)
    assert got is not None
    assert got.title == sample_paper.title
    assert got.authors == ("Alice", "Bob")
    assert got.sources == ("arxiv", "huggingface")
    assert got.metrics["hf_upvotes"] == 10.0


def test_summary_impact_roundtrip(store: Store, sample_paper):
    store.upsert_paper(sample_paper)
    store.save_summary(
        sample_paper.id,
        Summary(tldr="hi", summary="三句话概要。第二句。第三句。", contributions=("a", "b"), model="x"),
    )
    store.save_impact(sample_paper.id, Impact(relevance_reason="why", takeaways=("t",), relevance_score=0.8))
    got = store.get_summary(sample_paper.id)
    assert got.contributions == ("a", "b")
    assert got.summary == "三句话概要。第二句。第三句。"
    assert store.get_impact(sample_paper.id).relevance_score == 0.8


def test_embedding_roundtrip(store: Store, sample_paper):
    store.upsert_paper(sample_paper)
    vec = np.arange(8, dtype=np.float32)
    store.save_embedding(sample_paper.id, vec, "bge")
    got = store.get_embedding(sample_paper.id)
    assert np.allclose(got, vec)
    assert store.get_embeddings([sample_paper.id])[sample_paper.id].shape == (8,)


def test_scores_and_digest(store: Store, sample_paper):
    store.upsert_paper(sample_paper)
    sp = ScoredPaper(paper=sample_paper, score=ScoreBreakdown(composite=0.9), rank=1)
    store.save_scores("2026-06-27", [sp])
    store.save_digest("2026-06-27", [sample_paper.id], ["email"])
    entries = store.get_digest_scored("2026-06-27")
    assert len(entries) == 1
    assert entries[0].rank == 1
    assert entries[0].score.composite == 0.9
    assert store.latest_digest_date() == "2026-06-27"


def test_profile_roundtrip(store: Store):
    centroid = np.ones(4, dtype=np.float32)
    store.save_profile(["agent", "rag"], centroid, {"text": "hi"})
    prof = store.get_profile()
    assert prof["keywords"] == ["agent", "rag"]
    assert np.allclose(prof["centroid"], centroid)
    assert prof["config"]["text"] == "hi"
