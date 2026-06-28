"""从用户现有 .md 研究笔记（及可选 interests 文件）构建兴趣画像。

产出：
- keywords：高频主题词（用于可读画像与可解释性）；
- centroid：笔记文本的平均向量（用于论文相关性打分）；
- text：喂给影响分析 LLM 的简短画像描述。
无笔记时返回通用画像，不影响流程。
"""
from __future__ import annotations

import logging
import re
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, List, Optional, Tuple

import numpy as np

from app.embeddings.embedding_service import EmbeddingService
from app.utils.config import Config

if TYPE_CHECKING:
    from app.persistence.store import Store

logger = logging.getLogger(__name__)

_MAX_NOTES = 40
_MAX_NOTE_CHARS = 4000
_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9\-]{2,}|[一-鿿]{2,}")
_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "are", "was", "can", "use",
    "using", "from", "have", "という", "https", "http", "com", "www",
    "我们", "这个", "可以", "一个", "进行", "通过", "因为", "所以", "如果", "就是",
    "这样", "他们", "什么", "目前", "已经", "对于", "以及", "或者", "并且",
}


@dataclass(frozen=True)
class Profile:
    keywords: Tuple[str, ...]
    centroid: Optional[np.ndarray]
    text: str


class ProfileBuilder:
    def __init__(
        self, config: Config, embedder: EmbeddingService, store: Optional["Store"] = None
    ) -> None:
        self.config = config
        self.embedder = embedder
        self.store = store  # 提供时叠加行为反馈质心；测试可省略

    def _default_dir(self) -> Path:
        # backend/profile（本文件位于 backend/app/profile/builder.py）
        return Path(__file__).resolve().parents[2] / "profile"

    def _notes_dir(self) -> Path:
        configured = self.config.get("PROFILE_NOTES_DIR", "")
        if configured:
            return Path(configured)
        # 默认改为项目内手挑的兴趣笔记目录；不存在则回退通用画像，绝不再吞仓库根 *.md
        return self._default_dir() / "notes"

    def _interests_path(self) -> Path:
        configured = self.config.get("INTERESTS_FILE", "")
        if configured:
            return Path(configured)
        return self._default_dir() / "interests.md"

    def interests_path(self) -> Path:
        """显式兴趣文件路径（供 API 读取/编辑）。"""
        return self._interests_path()

    def _read_interests(self) -> List[str]:
        """显式兴趣文件，按空行分段返回（多主题不被糊成一坨）。"""
        path = self._interests_path()
        if not path.exists():
            return []
        raw = path.read_text(encoding="utf-8", errors="ignore").strip()
        return [seg.strip() for seg in re.split(r"\n\s*\n", raw) if seg.strip()]

    def _read_notes(self) -> List[Tuple[str, float]]:
        """手挑的兴趣笔记目录。返回 (文本, mtime) 以支持近期衰减。"""
        notes_dir = self._notes_dir()
        if not notes_dir.exists():
            return []
        notes: List[Tuple[str, float]] = []
        for md in sorted(notes_dir.glob("*.md"))[:_MAX_NOTES]:
            try:
                text = md.read_text(encoding="utf-8", errors="ignore")[:_MAX_NOTE_CHARS]
                notes.append((text, md.stat().st_mtime))
            except OSError:
                continue
        return notes

    def build(self) -> Profile:
        interest_segs = self._read_interests()
        notes = self._read_notes()

        interest_weight = self.config.get_float("PROFILE_INTEREST_WEIGHT", 3.0)
        halflife = max(1.0, self.config.get_float("PROFILE_NOTE_HALFLIFE_DAYS", 120.0))
        now = time.time()

        docs: List[str] = list(interest_segs)
        weights: List[float] = [interest_weight] * len(interest_segs)
        for text, mtime in notes:
            age_days = max(0.0, (now - mtime) / 86400.0)
            docs.append(text)
            weights.append(0.5 ** (age_days / halflife))

        static_centroid = self._centroid(docs, weights) if docs else None
        centroid = self._blend_behavior(static_centroid)  # 叠加行为反馈（若有 store）

        if not docs:
            # 无显式兴趣/笔记：用通用文案，但保留可能存在的行为质心
            if centroid is None:
                logger.info("未找到兴趣文件/笔记且无行为反馈，使用通用画像。")
            return Profile(
                keywords=(),
                centroid=centroid,
                text="通用 AI 从业者，关注大模型、Agent、RAG、强化学习等前沿进展。",
            )

        keywords = self._extract_keywords(docs)
        text = self._compose_text(interest_segs, keywords, len(notes))
        logger.info(
            "画像构建完成：兴趣 %d 段 + 笔记 %d 篇%s，关键词 %s",
            len(interest_segs), len(notes),
            "（含行为反馈）" if self.store is not None else "",
            keywords[:8],
        )
        return Profile(keywords=keywords, centroid=centroid, text=text)

    def _blend_behavior(self, static_centroid: Optional[np.ndarray]) -> Optional[np.ndarray]:
        """把反馈聚合（打开/批注/喜欢为正、忽略为负）转成行为质心并与静态质心融合。

        combined = (1-α)·静态 + α·归一化行为；冷启动（无静态）时直接用行为质心。
        """
        if self.store is None:
            return static_centroid
        alpha = self.config.get_float("PROFILE_BEHAVIOR_WEIGHT", 0.3)
        if alpha <= 0:
            return static_centroid
        halflife = self.config.get_float("PROFILE_FEEDBACK_HALFLIFE_DAYS", 30.0)
        agg = self.store.get_feedback_aggregate(halflife)
        if not agg:
            return static_centroid

        behavior: Optional[np.ndarray] = None
        for pid, w in agg.items():
            vec = self.store.get_embedding(pid)
            if vec is None:
                continue
            if static_centroid is not None and vec.shape != static_centroid.shape:
                continue
            contrib = vec.astype(np.float32) * float(w)
            behavior = contrib if behavior is None else behavior + contrib
        if behavior is None:
            return static_centroid
        bnorm = float(np.linalg.norm(behavior))
        if bnorm == 0.0:
            return static_centroid
        behavior = behavior / bnorm
        if static_centroid is None:
            return behavior.astype(np.float32)
        combined = (1.0 - alpha) * static_centroid + alpha * behavior
        cnorm = float(np.linalg.norm(combined))
        return (combined / cnorm).astype(np.float32) if cnorm > 0 else static_centroid

    def _extract_keywords(self, corpus: List[str], top_n: int = 24) -> Tuple[str, ...]:
        counter: Counter = Counter()
        for doc in corpus:
            for token in _TOKEN_RE.findall(doc.lower()):
                if token in _STOPWORDS or token.isdigit():
                    continue
                counter[token] += 1
        return tuple(word for word, _ in counter.most_common(top_n))

    def _centroid(
        self, docs: List[str], weights: List[float]
    ) -> Optional[np.ndarray]:
        """加权质心：各文档单位向量按权重求和后 L2 归一。"""
        if not docs:
            return None
        vectors = self.embedder.encode(docs)  # 已 L2 归一
        if vectors.shape[0] == 0:
            return None
        w = np.asarray(weights, dtype=np.float32).reshape(-1, 1)
        weighted = (vectors * w).sum(axis=0)
        norm = float(np.linalg.norm(weighted))
        if norm == 0.0:
            return None
        return (weighted / norm).astype(np.float32)

    def _compose_text(
        self, interest_segs: List[str], keywords: Tuple[str, ...], note_count: int
    ) -> str:
        parts: List[str] = []
        if interest_segs:
            parts.append(f"显式研究兴趣：{' '.join(interest_segs)[:300]}")
        if keywords:
            parts.append("近期阅读笔记高频主题：" + "、".join(keywords[:14]))
        parts.append(f"（共参考 {note_count} 篇个人笔记）")
        return "\n".join(parts)
