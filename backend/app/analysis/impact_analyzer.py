"""个性化影响分析：吃用户画像 + 论文要点，产出「对我的影响」。LLM 优先，降级兜底。"""
from __future__ import annotations

import logging
from typing import Optional

from app.analysis.llm.client import LLMClient
from app.analysis.llm.prompts import IMPACT_SYSTEM, build_impact_user
from app.models.paper import Impact, Paper, Summary

logger = logging.getLogger(__name__)


class ImpactAnalyzer:
    def __init__(self, llm: LLMClient, profile_text: str = "") -> None:
        self.llm = llm
        self.profile_text = profile_text

    def analyze(self, paper: Paper, summary: Optional[Summary]) -> Impact:
        if self.llm.available:
            impact = self._analyze_llm(paper, summary)
            if impact is not None:
                return impact
        return _fallback(paper, summary)

    def _analyze_llm(self, paper: Paper, summary: Optional[Summary]):
        data = self.llm.complete_json(
            IMPACT_SYSTEM, build_impact_user(self.profile_text, paper, summary)
        )
        if not data:
            return None
        takeaways = data.get("takeaways")
        if isinstance(takeaways, (list, tuple)):
            takeaways = tuple(str(t).strip() for t in takeaways if str(t).strip())
        elif isinstance(takeaways, str) and takeaways.strip():
            takeaways = (takeaways.strip(),)
        else:
            takeaways = ()
        try:
            score = float(data.get("relevance_score", 0.0))
        except (TypeError, ValueError):
            score = 0.0
        return Impact(
            relevance_reason=str(data.get("relevance_reason", "")).strip(),
            takeaways=takeaways,
            action=str(data.get("action", "")).strip(),
            relevance_score=max(0.0, min(1.0, score)),
            model=self.llm.model,
        )


def _fallback(paper: Paper, summary: Optional[Summary]) -> Impact:
    """无 LLM 时的兜底影响：给出方向性提示，相关性交由 embedding 排名承担。"""
    topic = "、".join(paper.categories[:3]) or "前沿 AI"
    return Impact(
        relevance_reason=f"属于你关注的 {topic} 方向，值得快速浏览其核心结论。",
        takeaways=(),
        action="点开阅读器查看要点，必要时用右侧问答深入。",
        relevance_score=0.0,
        model="heuristic",
    )
