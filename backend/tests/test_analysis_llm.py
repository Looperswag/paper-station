"""LLM 成功路径：用假 LLM 客户端覆盖 summarizer / impact / prompts。"""
import pytest

from app.analysis.impact_analyzer import ImpactAnalyzer
from app.analysis.summarizer import Summarizer
from app.models.paper import Summary

pytestmark = pytest.mark.unit


class _FakeLLM:
    available = True
    model = "fake-model"

    def __init__(self, payload):
        self._payload = payload

    def complete_json(self, system, user):
        return self._payload


def test_summarizer_uses_llm(sample_paper):
    payload = {
        "tldr": "核心结论",
        "summary": "这是三到四句话的核心总结。第二句补充方法。第三句给出结果。",
        "contributions": ["c1", "c2"],
        "method": "m",
        "results": "r",
        "limitations": "l",
        "tags": ["RAG", "agent"],
    }
    summary = Summarizer(_FakeLLM(payload)).summarize(sample_paper)
    assert summary.model == "fake-model"
    assert summary.tldr == "核心结论"
    assert summary.summary.startswith("这是三到四句话")
    assert summary.contributions == ("c1", "c2")
    assert summary.tags == ("RAG", "agent")


def test_summarizer_falls_back_when_llm_returns_none(sample_paper):
    assert Summarizer(_FakeLLM(None)).summarize(sample_paper).model == "extractive"


def test_impact_uses_llm(sample_paper):
    payload = {
        "relevance_reason": "很相关",
        "takeaways": ["t1", "t2"],
        "action": "去读",
        "relevance_score": 0.9,
    }
    impact = ImpactAnalyzer(_FakeLLM(payload), "我的画像").analyze(sample_paper, Summary(tldr="x"))
    assert impact.relevance_reason == "很相关"
    assert impact.takeaways == ("t1", "t2")
    assert impact.relevance_score == 0.9
    assert impact.model == "fake-model"


def test_impact_clamps_score(sample_paper):
    payload = {"relevance_reason": "r", "relevance_score": 5}
    impact = ImpactAnalyzer(_FakeLLM(payload), "").analyze(sample_paper, None)
    assert impact.relevance_score == 1.0


def test_impact_fallback_when_none(sample_paper):
    assert ImpactAnalyzer(_FakeLLM(None), "").analyze(sample_paper, None).model == "heuristic"
