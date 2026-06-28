"""向量化服务。

优先用 sentence-transformers 的 BGE-M3（语义向量）；未安装则降级为
feature-hashing 伪向量（基于词/字 n-gram，提供词面相关信号）。两种模式输出同维度、
均 L2 归一化，因此余弦相似度可直接用，且同一部署内向量互相可比。
"""
from __future__ import annotations

import hashlib
import logging
import re
from typing import List, Optional

import numpy as np

from app.utils.config import Config

logger = logging.getLogger(__name__)

# 拉丁词 + 单个 CJK 字
_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9\-]+|[一-鿿]")


class EmbeddingService:
    """文本 -> 向量。线程安全（仅读模型）。"""

    def __init__(self, config: Optional[Config] = None) -> None:
        self.config = config or Config.load()
        self.dim: int = self.config.get_int("EMBEDDING_DIM", 1024)
        self.model_name: str = self.config.get("EMBEDDING_MODEL", "BAAI/bge-m3")
        self._model = self._load_model()
        self.is_fallback = self._model is None
        if self.is_fallback:
            logger.warning(
                "Embedding 走 hashing 降级（dim=%d）。安装 sentence-transformers 可启用 BGE-M3 语义向量。",
                self.dim,
            )

    @property
    def signature(self) -> str:
        """模型签名：标识向量由哪种模型生成（降级 vs 真实），含维度。

        用于检测库内向量是否与当前模型一致——dim 相同但模型不同（如 hash 1024
        与 BGE-M3 1024）时，仅靠 dim 无法区分，靠 signature 才能发现失配。
        """
        return f"hash:{self.dim}" if self.is_fallback else f"{self.model_name}:{self.dim}"

    def _load_model(self) -> Optional[object]:
        if self.config.get_bool("EMBEDDING_FORCE_FALLBACK", False):
            return None  # 显式强制兜底（测试/低资源；不加载模型）
        try:
            from sentence_transformers import SentenceTransformer  # 延迟导入
        except ImportError:
            return None
        try:
            model = SentenceTransformer(self.model_name)
            self.dim = model.get_sentence_embedding_dimension()
            logger.info("已加载 Embedding 模型 %s（dim=%d）", self.model_name, self.dim)
            return model
        except Exception as exc:  # pragma: no cover - 模型下载/加载失败
            logger.warning("加载 %s 失败：%s，改用降级向量。", self.model_name, exc)
            return None

    def encode(self, texts: List[str]) -> np.ndarray:
        """批量编码，返回 (n, dim) float32，L2 归一化。"""
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        if self._model is not None:
            vectors = self._model.encode(
                texts, normalize_embeddings=True, convert_to_numpy=True
            )
            return np.asarray(vectors, dtype=np.float32)
        return np.vstack([self._hash_embed(t) for t in texts])

    def encode_one(self, text: str) -> np.ndarray:
        """单条编码，返回 (dim,) float32。"""
        return self.encode([text])[0]

    def _hash_embed(self, text: str) -> np.ndarray:
        """feature hashing 降级向量：词/字 + 相邻 CJK bigram，带符号哈希。"""
        vec = np.zeros(self.dim, dtype=np.float32)
        tokens = _TOKEN_RE.findall((text or "").lower())
        # 追加 CJK bigram，增强中文区分度
        cjk = [t for t in tokens if "一" <= t <= "鿿"]
        bigrams = [cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1)]
        for token in tokens + bigrams:
            digest = hashlib.md5(token.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if digest[4] & 1 else -1.0
            vec[idx] += sign
        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return vec


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    """两个（建议已归一化）向量的余弦相似度，鲁棒处理零向量。"""
    if a is None or b is None or a.shape != b.shape:
        return 0.0
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)
