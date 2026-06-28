"""共享 fixture。"""
from __future__ import annotations

from datetime import timedelta

import pytest

from app.models.paper import Paper, RawItem, utcnow
from app.persistence.store import Store
from app.utils.config import Config


@pytest.fixture(autouse=True)
def _force_embedding_fallback(monkeypatch):
    """单测一律走 hashing 兜底：快、确定、不加载 2GB BGE-M3。

    装了 sentence-transformers 后，EmbeddingService 默认会加载真实模型并把 dim
    覆盖为 1024，破坏依赖 EMBEDDING_DIM 的单测。需要真实模型的用例可自行
    monkeypatch.delenv 覆盖。
    """
    monkeypatch.setenv("EMBEDDING_FORCE_FALLBACK", "1")


@pytest.fixture
def config() -> Config:
    return Config(config_dict={"DB_URL": "sqlite:///:memory:", "LLM_API_KEY": ""})


@pytest.fixture
def store() -> Store:
    s = Store("sqlite:///:memory:")
    yield s
    s.close()


@pytest.fixture
def sample_paper() -> Paper:
    return Paper(
        id="arxiv:2401.00001",
        source="arxiv",
        url="https://arxiv.org/abs/2401.00001",
        title="A Study of Test Papers",
        abstract="We study how to test paper pipelines. The method is simple and effective.",
        authors=("Alice", "Bob"),
        published_at=utcnow() - timedelta(hours=5),
        pdf_url="https://arxiv.org/pdf/2401.00001",
        categories=("cs.AI",),
        sources=("arxiv", "huggingface"),
        metrics={"hf_upvotes": 10.0},
        collected_at=utcnow(),
    )


def make_raw(source: str, source_id: str, title: str, **kwargs) -> RawItem:
    return RawItem(
        source=source,
        source_id=source_id,
        url=kwargs.get("url", f"https://example.com/{source_id}"),
        title=title,
        summary_text=kwargs.get("summary_text", ""),
        authors=kwargs.get("authors", ()),
        published_at=kwargs.get("published_at", utcnow()),
        metrics=kwargs.get("metrics", {}),
    )
