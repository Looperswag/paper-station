import numpy as np
import pytest

from app.embeddings.embedding_service import EmbeddingService, cosine
from app.utils.config import Config

pytestmark = pytest.mark.unit


@pytest.fixture
def embedder() -> EmbeddingService:
    # 强制走降级 hashing 向量，避免测试依赖 BGE-M3 下载
    return EmbeddingService(Config(config_dict={"EMBEDDING_DIM": 256}))


def test_shape_and_norm(embedder):
    vec = embedder.encode_one("agent memory and retrieval augmented generation")
    assert vec.shape == (embedder.dim,)
    assert abs(float(np.linalg.norm(vec)) - 1.0) < 1e-5


def test_identical_text_cosine_one(embedder):
    a = embedder.encode_one("大模型 智能体 记忆")
    b = embedder.encode_one("大模型 智能体 记忆")
    assert cosine(a, b) > 0.999


def test_related_more_similar_than_unrelated(embedder):
    base = embedder.encode_one("reinforcement learning for language model agents")
    related = embedder.encode_one("language model agents trained with reinforcement learning")
    unrelated = embedder.encode_one("convolutional networks for medical image segmentation")
    assert cosine(base, related) > cosine(base, unrelated)


def test_cosine_zero_safe():
    assert cosine(np.zeros(4, dtype=np.float32), np.ones(4, dtype=np.float32)) == 0.0
