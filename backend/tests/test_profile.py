import os
import time

import pytest

from app.embeddings.embedding_service import EmbeddingService, cosine
from app.profile.builder import ProfileBuilder
from app.utils.config import Config

pytestmark = pytest.mark.unit

# 默认兴趣文件指向真实 backend/profile/interests.md；单测一律用不存在路径隔离。
_NO_INTERESTS = "/nonexistent-interests.md"


def _builder(
    notes_dir: str, dim: int = 128, interests_file: str = _NO_INTERESTS, **extra
) -> ProfileBuilder:
    cfg = Config(config_dict={
        "PROFILE_NOTES_DIR": notes_dir, "INTERESTS_FILE": interests_file,
        "EMBEDDING_DIM": dim, **extra,
    })
    return ProfileBuilder(cfg, EmbeddingService(cfg))


def test_profile_from_notes(tmp_path):
    (tmp_path / "a.md").write_text(
        "我们研究 agent 记忆 与 检索增强 RAG。Reinforcement learning for agents.",
        encoding="utf-8",
    )
    (tmp_path / "b.md").write_text(
        "DeepSeek 模型 与 prompt 工程 token 缓存 embedding。", encoding="utf-8"
    )
    profile = _builder(str(tmp_path)).build()
    assert profile.keywords  # 抽到关键词
    assert profile.centroid is not None
    assert profile.centroid.shape == (128,)
    assert "主题" in profile.text


def test_profile_empty_dir_is_generic(tmp_path):
    profile = _builder(str(tmp_path / "missing"), dim=64).build()
    assert profile.centroid is None
    assert "通用" in profile.text


def test_keywords_skip_stopwords(tmp_path):
    (tmp_path / "n.md").write_text("the the the agent agent retrieval", encoding="utf-8")
    profile = _builder(str(tmp_path)).build()
    assert "the" not in profile.keywords
    assert "agent" in profile.keywords


def test_default_notes_dir_not_repo_root():
    """回归守卫：默认笔记目录是 backend/profile/notes，绝不再是仓库根。"""
    b = ProfileBuilder(Config(config_dict={"EMBEDDING_DIM": 64}), EmbeddingService(Config()))
    d = b._notes_dir()
    assert d.name == "notes" and d.parent.name == "profile"


def test_interest_segment_outweighs_notes(tmp_path):
    """显式兴趣权重更高：质心应更贴近兴趣文本而非无关笔记。"""
    interests = tmp_path / "interests.md"
    interests.write_text("意图分类 与 导购 Agent 评测 体系 召回 忠实度", encoding="utf-8")
    notes_dir = tmp_path / "notes"
    notes_dir.mkdir()
    (notes_dir / "n.md").write_text("蛋白质 结构 预测 网络 完全 无关 主题", encoding="utf-8")

    emb = EmbeddingService(Config(config_dict={"EMBEDDING_DIM": 256}))
    builder = _builder(
        str(notes_dir), dim=256, interests_file=str(interests), PROFILE_INTEREST_WEIGHT=5.0
    )
    centroid = builder.build().centroid
    iv = emb.encode_one("意图分类 与 导购 Agent 评测 体系 召回 忠实度")
    nv = emb.encode_one("蛋白质 结构 预测 网络 完全 无关 主题")
    assert cosine(centroid, iv) > cosine(centroid, nv)


def test_recency_decay_favors_new_notes(tmp_path):
    """近期衰减：新笔记权重远高于很旧的笔记。"""
    notes_dir = tmp_path / "notes"
    notes_dir.mkdir()
    old = notes_dir / "old.md"
    new = notes_dir / "new.md"
    old.write_text("旧 主题 已经 过时 的 内容", encoding="utf-8")
    new.write_text("新 主题 当前 关注 的 内容", encoding="utf-8")
    now = time.time()
    os.utime(old, (now - 400 * 86400, now - 400 * 86400))  # 400 天前
    os.utime(new, (now, now))

    emb = EmbeddingService(Config(config_dict={"EMBEDDING_DIM": 256}))
    builder = _builder(str(notes_dir), dim=256, PROFILE_NOTE_HALFLIFE_DAYS=60.0)
    centroid = builder.build().centroid
    ov = emb.encode_one("旧 主题 已经 过时 的 内容")
    nv = emb.encode_one("新 主题 当前 关注 的 内容")
    assert cosine(centroid, nv) > cosine(centroid, ov)
