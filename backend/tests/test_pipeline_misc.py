import time
from datetime import datetime

import pytest

from app.analysis.llm.client import LLMClient
from app.analysis.summarizer import Summarizer
from app.collectors.base import parse_iso, parse_struct_time, run_collectors
from app.digest.builder import DigestBuilder, render_markdown, render_wechat
from app.models.paper import ScoreBreakdown, ScoredPaper
from app.pipeline.chunk import chunk_text
from app.utils.config import Config

pytestmark = pytest.mark.unit


# ----------------------------------------------------------------- chunk
def test_chunk_empty():
    assert chunk_text("") == []


def test_chunk_splits_long_text():
    text = "\n\n".join("段落" * 200 for _ in range(5))
    chunks = chunk_text(text, size=500, overlap=50)
    assert len(chunks) >= 2
    assert all(len(c) <= 600 for c in chunks)


# ----------------------------------------------------------- collectors base
class _BoomCollector:
    name = "boom"

    def collect(self, since):
        raise RuntimeError("source down")


class _GoodCollector:
    name = "good"

    def collect(self, since):
        from tests.conftest import make_raw

        return [make_raw("arxiv", "1", "ok")]


def test_run_collectors_degrades_on_failure():
    items = run_collectors([_BoomCollector(), _GoodCollector()], datetime.now())
    assert len(items) == 1  # 失败源被跳过，正常源照常返回


def test_parse_struct_time():
    st = time.struct_time((2024, 1, 20, 10, 0, 0, 0, 0, 0))
    dt = parse_struct_time(st)
    assert dt is not None and dt.year == 2024 and dt.tzinfo is not None


def test_parse_iso_with_z():
    dt = parse_iso("2024-01-20T10:00:00Z")
    assert dt is not None and dt.tzinfo is not None


# ----------------------------------------------------------- summarizer fallback
def test_summarizer_extractive_without_llm(sample_paper):
    summarizer = Summarizer(LLMClient(Config(config_dict={"LLM_API_KEY": ""})))
    summary = summarizer.summarize(sample_paper)
    assert summary.model == "extractive"
    assert summary.tldr  # 从摘要首句抽取
    assert summary.summary  # 3~4 句概要
    assert "method" in summary.summary.lower()  # 覆盖到第二句


# ----------------------------------------------------------- digest render
def test_digest_render(sample_paper):
    sp = ScoredPaper(
        paper=sample_paper,
        score=ScoreBreakdown(composite=0.88),
        rank=1,
    )
    digest = DigestBuilder().build([sp], "2026-06-27", top_n=5)
    md = render_markdown(digest)
    assert sample_paper.title in md
    assert "2026-06-27" in md
    assert sample_paper.url in render_wechat(digest)
