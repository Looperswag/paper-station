"""Phase 0：向量签名、重嵌入与防污染守卫。"""
from __future__ import annotations

import numpy as np
import pytest

from app.embeddings.embedding_service import EmbeddingService
from app.models.paper import Paper, utcnow
from app.persistence.store import Store
from app.services.pipeline_service import PipelineService
from app.utils.config import Config

pytestmark = pytest.mark.unit


class _FakeEmbedder:
    """非降级的假向量器：确定性、可控签名，避免加载真实模型。"""

    is_fallback = False
    dim = 8
    model_name = "fake-model"
    signature = "fake-model:8"

    def encode(self, texts):
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, t in enumerate(texts):
            out[i, len(t) % self.dim] = 1.0  # 确定性单位向量
        return out


def _paper(pid: str) -> Paper:
    return Paper(
        id=pid, source="arxiv", url=f"https://arxiv.org/abs/{pid}",
        title=f"Paper {pid}", abstract="method and results",
        published_at=utcnow(), collected_at=utcnow(),
    )


def _service(notes_dir: str = "/nonexistent-profile-dir") -> tuple[PipelineService, Store]:
    cfg = Config(config_dict={
        "DB_URL": "sqlite:///:memory:", "LLM_API_KEY": "",
        "EMBEDDING_DIM": 8, "PROFILE_NOTES_DIR": notes_dir,
    })
    store = Store("sqlite:///:memory:")
    return PipelineService(cfg, store), store


# ---------------------------------------------------------------- signature
def test_signature_fallback_vs_real(monkeypatch):
    monkeypatch.setenv("EMBEDDING_FORCE_FALLBACK", "1")
    emb = EmbeddingService(Config(config_dict={"EMBEDDING_DIM": 32}))
    assert emb.is_fallback is True
    assert emb.signature == "hash:32"
    # 非降级时签名含模型名（用属性直接验证逻辑，不加载真实模型）
    emb.is_fallback = False
    emb.model_name = "BAAI/bge-m3"
    emb.dim = 1024
    assert emb.signature == "BAAI/bge-m3:1024"


# ---------------------------------------------------------------- store 辅助
def test_store_vector_helpers(store):
    for pid in ("p1", "p2", "p3"):
        store.upsert_paper(_paper(pid))
    store.save_embedding("p1", np.ones(8, dtype=np.float32), "hash:8")
    store.save_embedding("p2", np.ones(8, dtype=np.float32), "BAAI/bge-m3:8")
    assert store.count_embeddings_by_model() == {"hash:8": 1, "BAAI/bge-m3:8": 1}
    assert sorted(store.all_paper_ids()) == ["p1", "p2", "p3"]
    assert store.clear_embeddings() == 2
    assert store.count_embeddings_by_model() == {}


# ---------------------------------------------------------------- reembed_all
def test_reembed_refuses_in_fallback(monkeypatch):
    monkeypatch.setenv("EMBEDDING_FORCE_FALLBACK", "1")
    service, store = _service()
    try:
        store.upsert_paper(_paper("p1"))
        store.save_embedding("p1", np.ones(8, dtype=np.float32), "BAAI/bge-m3:8")  # 异签名
        assert service.embedder.is_fallback is True
        with pytest.raises(RuntimeError):
            service.reembed_all()
    finally:
        store.close()


def test_reembed_clears_mixed_to_single_signature_and_is_idempotent():
    service, store = _service()
    try:
        service.embedder = _FakeEmbedder()  # 非降级假向量器
        for pid in ("p1", "p2", "p3"):
            store.upsert_paper(_paper(pid))
        # 制造混存：旧 hash + 旧 BGE
        store.save_embedding("p1", np.ones(8, dtype=np.float32), "")
        store.save_embedding("p2", np.ones(8, dtype=np.float32), "BAAI/bge-m3:8")
        result = service.reembed_all()
        assert result["reembedded"] == 3
        assert store.count_embeddings_by_model() == {"fake-model:8": 3}
        # 幂等：再次调用应识别为 already current，不再重嵌
        again = service.reembed_all()
        assert again["reembedded"] == 0 and again.get("reason") == "already current"
    finally:
        store.close()


def test_embed_persist_guard_skips_pseudo_vectors_over_real(monkeypatch):
    monkeypatch.setenv("EMBEDDING_FORCE_FALLBACK", "1")
    service, store = _service()
    try:
        store.upsert_paper(_paper("p1"))
        store.save_embedding("p1", np.ones(8, dtype=np.float32), "BAAI/bge-m3:8")  # 已有真实向量
        # 降级模式下 _embed 不应覆盖/新增伪向量
        service._embed([_paper("p2")])
        counts = store.count_embeddings_by_model()
        assert "hash:8" not in counts  # 伪向量未落库
        assert counts == {"BAAI/bge-m3:8": 1}
    finally:
        store.close()
