"""Phase 2：反馈持久化 + 行为感知画像质心。"""
from datetime import timedelta

import pytest

from app.embeddings.embedding_service import EmbeddingService, cosine
from app.models.paper import Paper, utcnow
from app.profile.builder import ProfileBuilder
from app.utils.config import Config

pytestmark = pytest.mark.unit


def _paper(pid: str) -> Paper:
    return Paper(
        id=pid, source="arxiv", url=f"https://x/{pid}", title=pid,
        abstract="abstract", published_at=utcnow(), collected_at=utcnow(),
    )


def test_feedback_aggregate_sign_and_decay(store):
    store.upsert_paper(_paper("p1"))
    store.upsert_paper(_paper("p2"))
    store.save_feedback_event("p1", "like", 3.0)
    store.save_feedback_event("p2", "dismiss", -3.0)
    now = utcnow()
    agg = store.get_feedback_aggregate(half_life_days=30.0, now=now)
    assert agg["p1"] > 0 and agg["p2"] < 0
    # 半衰期后衰减到一半
    agg_later = store.get_feedback_aggregate(30.0, now=now + timedelta(days=30))
    assert agg_later["p1"] == pytest.approx(agg["p1"] * 0.5, rel=1e-3)
    assert len(store.recent_feedback_events()) == 2


def test_behavior_centroid_pulls_toward_liked(tmp_path, store):
    interests = tmp_path / "interests.md"
    interests.write_text("通用 机器学习 与 数据 科学 研究", encoding="utf-8")
    cfg = Config(config_dict={
        "EMBEDDING_DIM": 256, "INTERESTS_FILE": str(interests),
        "PROFILE_NOTES_DIR": "/nonexistent", "PROFILE_BEHAVIOR_WEIGHT": 0.5,
    })
    emb = EmbeddingService(cfg)

    store.upsert_paper(_paper("A"))
    store.upsert_paper(_paper("B"))
    ea = emb.encode_one("意图分类 与 导购 agent 评测 体系")
    eb = emb.encode_one("蛋白质 结构 预测 天文 观测")
    store.save_embedding("A", ea, "hash:256")
    store.save_embedding("B", eb, "hash:256")

    c0 = ProfileBuilder(cfg, emb).build().centroid  # 无行为
    store.save_feedback_event("A", "like", 3.0)
    store.save_feedback_event("B", "dismiss", -3.0)
    c1 = ProfileBuilder(cfg, emb, store).build().centroid  # 含行为

    assert cosine(c1, ea) > cosine(c0, ea)  # 拉近被喜欢的
    assert cosine(c1, eb) < cosine(c0, eb)  # 推远被忽略的


def test_behavior_disabled_when_alpha_zero(tmp_path, store):
    interests = tmp_path / "interests.md"
    interests.write_text("意图分类 agent 评测", encoding="utf-8")
    cfg = Config(config_dict={
        "EMBEDDING_DIM": 128, "INTERESTS_FILE": str(interests),
        "PROFILE_NOTES_DIR": "/nonexistent", "PROFILE_BEHAVIOR_WEIGHT": 0.0,
    })
    emb = EmbeddingService(cfg)
    store.upsert_paper(_paper("A"))
    store.save_embedding("A", emb.encode_one("完全 无关 主题"), "hash:128")
    store.save_feedback_event("A", "like", 5.0)
    c_none = ProfileBuilder(cfg, emb).build().centroid
    c_store = ProfileBuilder(cfg, emb, store).build().centroid  # α=0 -> 不变
    assert cosine(c_none, c_store) == pytest.approx(1.0, abs=1e-5)
