"""论文级混合检索：懒分块 + 向量(余弦) + BM25 关键词，归一后加权。

分块在首次需要时生成并落库（paper_chunks），后续命中复用。规模小（单篇几十块），
暴力打分足够。BM25 弥补降级 hashing 向量的语义不足。
"""
from __future__ import annotations

import logging
import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Dict, List

import numpy as np

from app.embeddings.embedding_service import EmbeddingService, cosine
from app.models.paper import Paper
from app.persistence.store import Store
from app.pipeline.chunk import chunk_text

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9\-]+|[一-鿿]")
_VECTOR_W = 0.55
_BM25_W = 0.45


@dataclass(frozen=True)
class RetrievedChunk:
    seq: int
    text: str
    score: float


def _tokenize(text: str) -> List[str]:
    return _TOKEN_RE.findall((text or "").lower())


class _BM25:
    """单篇文档集上的精简 BM25。"""

    def __init__(self, docs: List[List[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.docs = docs
        self.k1 = k1
        self.b = b
        self.n = len(docs)
        self.avgdl = (sum(len(d) for d in docs) / self.n) if self.n else 0.0
        df: Counter = Counter()
        for doc in docs:
            for term in set(doc):
                df[term] += 1
        self.idf = {
            term: math.log(1 + (self.n - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

    def scores(self, query: List[str]) -> np.ndarray:
        out = np.zeros(self.n, dtype=np.float32)
        if not self.avgdl:
            return out
        for i, doc in enumerate(self.docs):
            tf = Counter(doc)
            dl = len(doc)
            score = 0.0
            for term in query:
                if term not in tf:
                    continue
                idf = self.idf.get(term, 0.0)
                freq = tf[term]
                denom = freq + self.k1 * (1 - self.b + self.b * dl / self.avgdl)
                score += idf * (freq * (self.k1 + 1)) / denom
            out[i] = score
        return out


def _minmax(values: np.ndarray) -> np.ndarray:
    if values.size == 0:
        return values
    lo, hi = float(values.min()), float(values.max())
    if hi - lo < 1e-9:
        return np.zeros_like(values)
    return (values - lo) / (hi - lo)


class Retriever:
    def __init__(self, store: Store, embedder: EmbeddingService) -> None:
        self.store = store
        self.embedder = embedder

    def ensure_chunks(self, paper: Paper) -> List[Dict]:
        """确保论文已分块入库；返回分块（含向量）。"""
        if self.store.count_chunks(paper.id) > 0:
            return self.store.get_chunks(paper.id)
        text = paper.full_text or paper.abstract or paper.title
        pieces = chunk_text(text, size=1000, overlap=120)
        if not pieces:
            return []
        vectors = self.embedder.encode(pieces)
        rows = [(i, piece, vectors[i]) for i, piece in enumerate(pieces)]
        self.store.save_chunks(paper.id, rows)
        logger.info("论文 %s 分块 %d 段并向量化", paper.id, len(pieces))
        return [{"seq": s, "text": t, "vector": v} for s, t, v in rows]

    def retrieve(self, paper: Paper, query: str, k: int = 5) -> List[RetrievedChunk]:
        chunks = self.ensure_chunks(paper)
        if not chunks:
            return []
        query_vec = self.embedder.encode_one(query)
        vector_scores = np.array(
            [cosine(query_vec, c["vector"]) if c["vector"] is not None else 0.0 for c in chunks],
            dtype=np.float32,
        )
        bm25 = _BM25([_tokenize(c["text"]) for c in chunks])
        bm25_scores = bm25.scores(_tokenize(query))

        hybrid = _VECTOR_W * _minmax(vector_scores) + _BM25_W * _minmax(bm25_scores)
        order = np.argsort(hybrid)[::-1][:k]
        return [
            RetrievedChunk(seq=chunks[i]["seq"], text=chunks[i]["text"], score=float(hybrid[i]))
            for i in order
        ]
