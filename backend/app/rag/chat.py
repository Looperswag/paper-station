"""基于论文原文的二次问答（RAG）。

产出事件流（dict）：sources -> delta* -> done，供 API 层包装成 SSE。
无 LLM key 时降级为「返回最相关原文片段」的抽取式回答，问答功能不至于不可用。
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Iterator, List, Optional

from app.analysis.llm.client import LLMClient
from app.embeddings.embedding_service import EmbeddingService
from app.models.paper import Paper, Summary
from app.persistence.store import Store
from app.rag.retriever import RetrievedChunk, Retriever

logger = logging.getLogger(__name__)

_CHAT_SYSTEM = (
    "你是基于给定论文片段回答用户问题的科研助理。严格依据【论文片段】作答，"
    "可用 [编号] 标注引用来源。若材料不足以回答，请直说而不要编造。"
    "回答用中文，简洁、准确、有条理。"
)
_CHUNK_CHARS = 700
_MAX_HISTORY = 6


class ChatService:
    def __init__(self, store: Store, embedder: EmbeddingService, llm: LLMClient) -> None:
        self.store = store
        self.retriever = Retriever(store, embedder)
        self.llm = llm

    def answer(
        self,
        paper_id: str,
        query: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> Iterator[Dict[str, Any]]:
        paper = self.store.get_paper(paper_id)
        if not paper:
            yield {"type": "error", "message": "未找到该论文"}
            return

        chunks = self.retriever.retrieve(paper, query, k=5)
        yield {
            "type": "sources",
            "sources": [
                {"seq": c.seq, "snippet": c.text[:160].strip(), "score": round(c.score, 3)}
                for c in chunks
            ],
        }

        if self.llm.available:
            messages = _build_messages(paper, self.store.get_summary(paper_id), chunks, query, history)
            streamed = False
            for delta in self.llm.stream(messages):
                streamed = True
                yield {"type": "delta", "text": delta}
            if not streamed:  # LLM 中途失败 -> 抽取式兜底
                yield {"type": "delta", "text": _extractive(chunks)}
        else:
            yield {"type": "delta", "text": _extractive(chunks)}

        yield {"type": "done"}


def _build_messages(
    paper: Paper,
    summary: Optional[Summary],
    chunks: List[RetrievedChunk],
    query: str,
    history: Optional[List[Dict[str, str]]],
) -> List[Dict[str, str]]:
    messages: List[Dict[str, str]] = [{"role": "system", "content": _CHAT_SYSTEM}]
    for turn in (history or [])[-_MAX_HISTORY:]:
        role = turn.get("role")
        content = turn.get("content", "")
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})

    context = "\n\n".join(f"[{c.seq}] {c.text[:_CHUNK_CHARS]}" for c in chunks)
    parts = [f"【论文标题】{paper.title}"]
    if summary and summary.tldr:
        parts.append(f"【一句话结论】{summary.tldr}")
    parts.append("【论文片段】\n" + (context or "（无可用片段，请基于标题与常识谨慎回答）"))
    parts.append(f"【问题】{query}")
    messages.append({"role": "user", "content": "\n\n".join(parts)})
    return messages


def _extractive(chunks: List[RetrievedChunk]) -> str:
    if not chunks:
        return "（未检索到相关原文片段，建议先在阅读器中打开全文。）"
    lines = ["（未配置 LLM，以下为与问题最相关的原文片段）", ""]
    for c in chunks[:3]:
        snippet = c.text[:400].strip()
        lines.append(f"[{c.seq}] {snippet}…")
        lines.append("")
    return "\n".join(lines).strip()
