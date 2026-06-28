"""结构化总结：LLM 优先，缺失时抽取式降级。"""
from __future__ import annotations

import logging
import re
from typing import List

from app.analysis.llm.client import LLMClient
from app.analysis.llm.prompts import SUMMARY_SYSTEM, build_summary_user
from app.models.paper import Paper, Summary

logger = logging.getLogger(__name__)

_SENT_SPLIT = re.compile(r"(?<=[。.!?！？])\s+")


class Summarizer:
    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    def summarize(self, paper: Paper) -> Summary:
        if self.llm.available:
            summary = self._summarize_llm(paper)
            if summary is not None:
                return summary
        return _extractive(paper)

    def _summarize_llm(self, paper: Paper):
        data = self.llm.complete_json(SUMMARY_SYSTEM, build_summary_user(paper))
        if not data:
            return None
        return Summary(
            tldr=str(data.get("tldr", "")).strip(),
            summary=str(data.get("summary", "")).strip(),
            contributions=_as_str_tuple(data.get("contributions")),
            method=str(data.get("method", "")).strip(),
            results=str(data.get("results", "")).strip(),
            limitations=str(data.get("limitations", "")).strip(),
            tags=_as_str_tuple(data.get("tags")),
            model=self.llm.model,
        )


def _as_str_tuple(value) -> tuple:
    if isinstance(value, (list, tuple)):
        return tuple(str(v).strip() for v in value if str(v).strip())
    if isinstance(value, str) and value.strip():
        return (value.strip(),)
    return ()


def _extractive(paper: Paper) -> Summary:
    """无 LLM 时的兜底：取摘要前 3~4 句作概要（不截断词），首句作 TL;DR。"""
    abstract = (paper.abstract or "").strip()
    sentences: List[str] = [s.strip() for s in _SENT_SPLIT.split(abstract) if s.strip()]
    if not sentences:
        tldr = paper.title.strip()
        return Summary(tldr=tldr, summary=tldr, tags=tuple(paper.categories[:5]), model="extractive")

    summary = " ".join(sentences[:4]).strip()
    tldr = _clip(sentences[0], 100)
    return Summary(
        tldr=tldr,
        summary=summary,
        contributions=(),
        method="",
        results="",
        limitations="",
        tags=tuple(paper.categories[:5]),
        model="extractive",
    )


def _clip(text: str, limit: int) -> str:
    """按词边界裁剪，避免截断到半个单词。"""
    text = text.strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    space = cut.rfind(" ")
    return (cut[:space] if space > limit * 0.6 else cut).rstrip() + "…"
