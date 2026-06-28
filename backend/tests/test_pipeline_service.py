"""离线集成测试：用假采集器驱动完整编排（无网络、无 LLM）。"""
from datetime import timedelta

import pytest

from app.models.paper import RawItem, utcnow
from app.persistence.store import Store
from app.services.pipeline_service import PipelineService
from app.utils.config import Config

pytestmark = pytest.mark.unit


class _FakeCollector:
    name = "fake"
    enabled = True

    def __init__(self, items):
        self._items = items

    def collect(self, since):
        return self._items


def test_pipeline_run_offline(monkeypatch):
    now = utcnow()
    titles = [
        "Memory mechanisms for language agents",
        "Diffusion transformers for video generation",
        "Compiler autotuning with reinforcement learning",
        "Protein structure prediction networks",
        "Streaming speech recognition at scale",
    ]
    items = [
        RawItem(
            source="arxiv",
            source_id=f"2606.1000{i}",
            url=f"https://arxiv.org/abs/2606.1000{i}",
            title=titles[i],
            summary_text="An abstract about the method and results.",
            published_at=now - timedelta(hours=i),
            metrics={"hf_upvotes": float(10 - i)},
        )
        for i in range(5)
    ]
    monkeypatch.setattr(
        "app.services.pipeline_service.build_collectors", lambda config: [_FakeCollector(items)]
    )

    cfg = Config(
        config_dict={
            "DB_URL": "sqlite:///:memory:",
            "LLM_API_KEY": "",
            "EMBEDDING_DIM": 128,
            "DIGEST_TOP_N": 3,
            "PROFILE_NOTES_DIR": "/nonexistent-profile-dir",
            "INTERESTS_FILE": "/nonexistent-interests.md",
        }
    )
    store = Store("sqlite:///:memory:")
    try:
        digest = PipelineService(cfg, store).run(enrich=False, push=False, now=now)
        assert len(digest.entries) == 3
        composites = [e.score.composite for e in digest.entries]
        assert composites == sorted(composites, reverse=True)  # 按综合分排序
        assert store.latest_digest_date() == digest.date
        assert len(store.get_digest_scored(digest.date)) == 3
        assert digest.entries[0].summary is not None  # 抽取式总结已附加
        assert digest.entries[0].impact is not None
    finally:
        store.close()


def test_pipeline_empty_when_no_items(monkeypatch):
    monkeypatch.setattr(
        "app.services.pipeline_service.build_collectors", lambda config: [_FakeCollector([])]
    )
    cfg = Config(config_dict={
        "DB_URL": "sqlite:///:memory:", "LLM_API_KEY": "", "EMBEDDING_DIM": 64,
        "INTERESTS_FILE": "/nonexistent-interests.md", "PROFILE_NOTES_DIR": "/nonexistent",
    })
    store = Store("sqlite:///:memory:")
    try:
        digest = PipelineService(cfg, store).run(enrich=False, push=False)
        assert digest.entries == ()
    finally:
        store.close()
