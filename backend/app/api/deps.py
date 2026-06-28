"""API 依赖：单例服务容器（在 lifespan 构建，存于 app.state）。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from fastapi import Request

from app.analysis.llm.client import LLMClient
from app.embeddings.embedding_service import EmbeddingService
from app.persistence.store import Store
from app.rag.chat import ChatService
from app.services.pipeline_service import PipelineService
from app.utils.config import Config


@dataclass
class Services:
    config: Config
    store: Store
    embedder: EmbeddingService
    llm: LLMClient
    chat: ChatService
    pipeline: PipelineService


def build_services(config: Optional[Config] = None) -> Services:
    config = config or Config.load()
    store = Store(config.get("DB_URL", "sqlite:///data/runtime/paper_station.db"))
    embedder = EmbeddingService(config)
    llm = LLMClient(config)
    return Services(
        config=config,
        store=store,
        embedder=embedder,
        llm=llm,
        chat=ChatService(store, embedder, llm),
        # 复用同一 embedder/llm，供画像重建等用，避免二次加载模型
        pipeline=PipelineService(config, store, embedder=embedder, llm=llm),
    )


def get_services(request: Request) -> Services:
    return request.app.state.services
