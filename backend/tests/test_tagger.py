import pytest

from app.analysis.tagger import derive_tags
from app.models.paper import Summary

pytestmark = pytest.mark.unit


def test_derive_tags_dedup_and_cap(sample_paper):
    summary = Summary(tags=("RAG", "agent", "rag", "memory", "rl", "moe", "extra1", "extra2"))
    tags = derive_tags(sample_paper, summary)
    assert tags[0] == "RAG"
    assert sum(1 for t in tags if t.lower() == "rag") == 1  # 大小写去重
    assert len(tags) <= 6


def test_derive_tags_includes_categories(sample_paper):
    tags = derive_tags(sample_paper, None)
    assert "cs.AI" in tags  # 无总结时回退到源类别
