import pytest

from app.models.paper import canonical_id
from app.pipeline.dedup import dedup
from tests.conftest import make_raw

pytestmark = pytest.mark.unit


def test_canonical_id_strips_arxiv_version():
    a = canonical_id("arxiv", "2401.01234v2", "", "")
    b = canonical_id("huggingface", "2401.01234", "", "")
    assert a == b == "arxiv:2401.01234"


def test_cross_source_merge_by_arxiv_id():
    items = [
        make_raw("arxiv", "2401.01234", "Cool Paper", summary_text="long abstract here"),
        make_raw("huggingface", "2401.01234", "Cool Paper", metrics={"hf_upvotes": 42.0}),
    ]
    papers = dedup(items)
    assert len(papers) == 1
    paper = papers[0]
    assert set(paper.sources) == {"arxiv", "huggingface"}
    assert paper.metrics["hf_upvotes"] == 42.0
    assert paper.abstract == "long abstract here"  # 取最长摘要


def test_title_near_duplicate_merge():
    pytest.importorskip("rapidfuzz")
    items = [
        make_raw("arxiv", "2401.00001", "Scaling Laws for Neural Language Models"),
        make_raw("blog:openai", "post-1", "Scaling Laws for Neural Language Models!"),
    ]
    papers = dedup(items)
    assert len(papers) == 1
    assert papers[0].source == "arxiv"  # 主源优先级


def test_distinct_papers_not_merged():
    items = [
        make_raw("arxiv", "2401.00001", "Paper About Cats"),
        make_raw("arxiv", "2401.00002", "Totally Different Work On Compilers"),
    ]
    assert len(dedup(items)) == 2


def test_distinct_arxiv_ids_not_title_merged():
    # 两篇不同 arXiv id、标题高度相似（仅编号不同），不应被合并（id 权威）
    pytest.importorskip("rapidfuzz")
    items = [
        make_raw("arxiv", "2401.00001", "Scaling Laws for Language Models Part 1"),
        make_raw("arxiv", "2401.00002", "Scaling Laws for Language Models Part 2"),
    ]
    assert len(dedup(items)) == 2
