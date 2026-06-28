"""每日流水线编排：采集 -> 去重 -> 向量化 -> 排名 -> 分析 -> Digest -> 推送。

成本控制：对全部候选只做「向量相关性 + 启发式」排名（便宜）；只对排名靠前的
shortlist 跑 LLM 总结/影响（贵）。最终 Top-N 取自综合排名。
"""
from __future__ import annotations

import logging
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import numpy as np

from app.analysis.impact_analyzer import ImpactAnalyzer
from app.analysis.llm.client import LLMClient
from app.analysis.summarizer import Summarizer
from app.collectors import build_collectors, run_collectors
from app.digest.builder import DigestBuilder
from app.digest.file_output import save_markdown
from app.digest.push.base import build_pushers, push_all
from app.embeddings.embedding_service import EmbeddingService
from app.models.paper import Digest, Paper, ScoredPaper, utcnow
from app.pipeline.dedup import dedup
from app.pipeline.enrich import enrich_paper
from app.profile.builder import ProfileBuilder
from app.ranking.scorer import Scorer
from app.ranking.weights import Weights
from app.persistence.store import Store
from app.utils.api_client import HttpClient
from app.utils.config import Config

logger = logging.getLogger(__name__)


class PipelineService:
    def __init__(
        self,
        config: Config,
        store: Store,
        embedder: Optional[EmbeddingService] = None,
        llm: Optional[LLMClient] = None,
    ) -> None:
        self.config = config
        self.store = store
        # 允许复用 API 进程已加载的 embedder/llm，避免二次加载 BGE（~2GB）
        self.embedder = embedder or EmbeddingService(config)
        self.llm = llm or LLMClient(config)
        self.scorer = Scorer(Weights.from_config(config))
        self.digest_builder = DigestBuilder()
        self.http = HttpClient(
            timeout=config.get_int("HTTP_TIMEOUT", 30),
            max_retries=config.get_int("HTTP_MAX_RETRIES", 3),
        )

    # ------------------------------------------------------------------ public
    def run(
        self,
        *,
        analyze_n: Optional[int] = None,
        enrich: bool = True,
        rebuild_profile: bool = False,
        push: bool = False,
        now: Optional[datetime] = None,
    ) -> Digest:
        now = now or utcnow()
        top_n = self.config.get_int("DIGEST_TOP_N", 5)
        analyze_n = analyze_n if analyze_n is not None else self.config.get_int(
            "ANALYZE_SHORTLIST_SIZE", 30
        )

        papers = self._collect(now)
        if not papers:
            logger.warning("本轮无新论文，生成空 digest。")
            return self.digest_builder.build([], self._date(now), top_n)

        embeddings = self._embed(papers)
        # 自动重建：让每日 digest 反映最新行为反馈（可由 PROFILE_AUTO_REBUILD 关闭）
        auto_rebuild = self.config.get_bool("PROFILE_AUTO_REBUILD", True)
        centroid, profile_text = self._load_profile(rebuild_profile or auto_rebuild)
        recent_ids = self.store.recent_digest_paper_ids()
        ranked = self.scorer.score_papers(papers, embeddings, centroid, recent_ids, now)

        ranked = self._analyze_shortlist(ranked, analyze_n, enrich, profile_text)
        # 两段式：用 LLM 画像感知相关性对 shortlist 精排（余弦召回 + LLM 精排）
        ranked = self.scorer.rescore_with_llm(ranked)

        date = self._date(now)
        self.store.save_scores(date, ranked)
        digest = self.digest_builder.build(ranked, date, top_n)

        # 本地归档：另存一份 Markdown（含链接）
        try:
            save_markdown(digest, self.config.get("DIGEST_OUTPUT_DIR", ""))
        except Exception as exc:
            logger.warning("本地归档 Markdown 失败：%s", exc)

        channels: List[str] = []
        if push:
            channels = [r.channel for r in push_all(build_pushers(self.config), digest) if r.ok]
        self.store.save_digest(date, [sp.paper.id for sp in digest.entries], channels)
        logger.info("Digest 完成 %s：候选 %d，Top%d，渠道 %s", date, len(papers), len(digest.entries), channels or "无")
        return replace(digest, channels_pushed=tuple(channels))

    def collect_only(self, now: Optional[datetime] = None) -> int:
        """仅采集 + 去重 + 入库 + 向量化（供白天多次增量抓取的轻量 job）。"""
        now = now or utcnow()
        papers = self._collect(now)
        if papers:
            self._embed(papers)
        return len(papers)

    # ----------------------------------------------------------------- steps
    def _collect(self, now: datetime) -> List[Paper]:
        lookback = self.config.get_int("COLLECT_LOOKBACK_HOURS", 48)
        since = now - timedelta(hours=lookback)
        raw = run_collectors(build_collectors(self.config), since)
        papers = dedup(raw)
        for paper in papers:
            self.store.upsert_paper(paper)
        for collector in build_collectors(self.config):
            self.store.set_collector_state(collector.name, now)
        logger.info("采集 %d 条 -> 去重 %d 篇", len(raw), len(papers))
        return papers

    def _embed(self, papers: List[Paper]) -> Dict[str, np.ndarray]:
        vectors = self.embedder.encode([p.text_for_embedding for p in papers])
        embeddings: Dict[str, np.ndarray] = {}
        signature = self.embedder.signature
        persist = self._embed_persist_ok(signature)
        for paper, vec in zip(papers, vectors):
            embeddings[paper.id] = vec
            if persist:
                self.store.save_embedding(paper.id, vec, signature)
        return embeddings

    def _embed_persist_ok(self, signature: str) -> bool:
        """降级模式下若库内已有真实模型向量，则拒绝持久化伪向量（避免再次污染）。

        本轮仍返回内存向量供当次排名使用，只是不落库。
        """
        if not self.embedder.is_fallback:
            return True
        real = [
            m for m in self.store.count_embeddings_by_model()
            if m and not m.startswith("hash:")
        ]
        if real:
            logger.warning(
                "处于 hashing 降级且库内已有真实向量 %s；本轮不持久化伪向量。"
                "请安装 sentence-transformers 后运行 scripts/reembed.py。",
                real,
            )
            return False
        return True

    def reembed_all(self, *, force: bool = False) -> Dict[str, object]:
        """用当前向量模型全量重嵌入，清除旧/混合向量缓存。

        幂等：签名一致且非 force 时直接返回；降级模式拒绝运行（不再污染）。
        """
        signature = self.embedder.signature
        by_model = self.store.count_embeddings_by_model()
        ids = self.store.all_paper_ids()
        # 陈旧的判定：存在异签名向量，或覆盖不全（含全空——清空后重跑场景）
        stale = any(m != signature for m in by_model) or sum(by_model.values()) < len(ids)
        if not (force or stale):
            return {"reembedded": 0, "reason": "already current", "signature": signature}
        if self.embedder.is_fallback:
            raise RuntimeError(
                "拒绝用 hashing 降级向量重嵌入；请先安装 sentence-transformers 再运行。"
            )
        cleared = self.store.clear_embeddings()
        self.store.clear_chunks()
        papers = self.store.get_papers_by_ids(ids)
        self._embed(papers)
        self.rebuild_profile()
        logger.info("重嵌入完成：清 %d 条旧向量 -> %d 篇按签名 %s 重嵌", cleared, len(papers), signature)
        return {"reembedded": len(papers), "cleared": cleared, "signature": signature}

    def rebuild_profile(self) -> Tuple[Optional[np.ndarray], str]:
        """用当前模型与配置重建画像并持久化（Phase 0/1/2 共用入口）。

        传入 store 以便叠加行为反馈质心（反馈闭环）。
        """
        profile = ProfileBuilder(self.config, self.embedder, self.store).build()
        self.store.save_profile(
            profile.keywords,
            profile.centroid,
            {"text": profile.text, "signature": self.embedder.signature},
        )
        return profile.centroid, profile.text

    def _load_profile(self, rebuild: bool) -> Tuple[Optional[np.ndarray], str]:
        if not rebuild:
            saved = self.store.get_profile()
            if saved and saved.get("centroid") is not None:
                centroid = saved["centroid"]
                cfg = saved.get("config", {})
                sig_ok = cfg.get("signature") == self.embedder.signature
                if centroid.shape[0] == self.embedder.dim and sig_ok:
                    return centroid, str(cfg.get("text", ""))
        return self.rebuild_profile()

    def _analyze_shortlist(
        self,
        ranked: List[ScoredPaper],
        analyze_n: int,
        enrich: bool,
        profile_text: str,
    ) -> List[ScoredPaper]:
        summarizer = Summarizer(self.llm)
        impact_analyzer = ImpactAnalyzer(self.llm, profile_text)
        analyzed: List[ScoredPaper] = []
        for sp in ranked[:analyze_n]:
            paper = sp.paper
            if enrich:
                paper = enrich_paper(paper, self.http, self.config)
                if paper.full_text and paper.full_text != sp.paper.full_text:
                    self.store.upsert_paper(paper)
            summary = summarizer.summarize(paper)
            impact = impact_analyzer.analyze(paper, summary)
            self.store.save_summary(paper.id, summary)
            self.store.save_impact(paper.id, impact)
            analyzed.append(replace(sp, paper=paper, summary=summary, impact=impact))
        return analyzed + list(ranked[analyze_n:])

    def _date(self, now: datetime) -> str:
        tz_name = self.config.get("SCHEDULE_TIMEZONE", "Asia/Shanghai")
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz = ZoneInfo("UTC")
        return now.astimezone(tz).strftime("%Y-%m-%d")
