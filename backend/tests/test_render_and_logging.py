import logging

import pytest

from app.digest.builder import DigestBuilder, render_html
from app.models.paper import Impact, ScoreBreakdown, ScoredPaper, Summary
from app.utils.logging_setup import setup_logging

pytestmark = pytest.mark.unit


def test_render_html_contains_impact(sample_paper):
    sp = ScoredPaper(
        paper=sample_paper,
        score=ScoreBreakdown(composite=0.91),
        summary=Summary(tldr="一句话", tags=("RAG",)),
        impact=Impact(relevance_reason="因为相关", takeaways=("借鉴A",), action="去读"),
        rank=1,
    )
    digest = DigestBuilder().build([sp], "2026-06-27", 5)
    html = render_html(digest)
    assert sample_paper.title in html
    assert "对我的影响" in html
    assert "因为相关" in html
    assert "借鉴A" in html


def test_setup_logging_idempotent():
    setup_logging("DEBUG")
    setup_logging("INFO")  # 第二次调用应为幂等并重置级别
    assert logging.getLogger().level == logging.INFO
