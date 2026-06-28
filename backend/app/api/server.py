"""FastAPI 应用入口。

启动：`uvicorn app.api.server:app --reload`（在 backend/ 下）。
默认不启动定时任务；置 ENABLE_SCHEDULER=true 才在进程内挂载采集/推送调度。
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.deps import build_services
from app.api.routers import annotations, chat, digests, feedback, papers, profile
from app.digest.scheduler import start_scheduler
from app.utils.config import Config
from app.utils.logging_setup import setup_logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = Config.load()
    setup_logging(config.get("LOG_LEVEL", "INFO"))
    services = build_services(config)
    app.state.services = services

    scheduler = None
    if config.get_bool("ENABLE_SCHEDULER", False):
        scheduler = start_scheduler(config, services.store)

    logger.info("Paper Station API 已就绪（LLM 可用=%s，Embedding 降级=%s）",
                services.llm.available, services.embedder.is_fallback)
    try:
        yield
    finally:
        if scheduler:
            scheduler.shutdown(wait=False)
        services.store.close()


app = FastAPI(title="Paper Station API", version="0.1.0", lifespan=lifespan)

# 单用户本地部署：允许本地前端跨域（dev 默认 3000）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(digests.router)
app.include_router(papers.router)
app.include_router(chat.router)
app.include_router(annotations.router)
app.include_router(feedback.router)
app.include_router(profile.router)


@app.get("/api/health")
def health():
    services = app.state.services
    return {
        "status": "ok",
        "llm_available": services.llm.available,
        "embedding_fallback": services.embedder.is_fallback,
        "embedding_signature": services.embedder.signature,
        "embeddings_by_model": services.store.count_embeddings_by_model(),
    }
