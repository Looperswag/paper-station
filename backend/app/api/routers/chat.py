"""RAG 问答路由：SSE 流式（sources -> delta* -> done）。"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api.deps import Services, get_services
from app.api.schemas import ChatRequest
from app.feedback.recorder import record_feedback

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat")
def chat(req: ChatRequest, svc: Services = Depends(get_services)) -> StreamingResponse:
    history = [turn.model_dump() for turn in req.history]
    record_feedback(svc.store, svc.config, req.paper_id, "ask")  # 就某文提问 = 正向信号

    def event_stream():
        for event in svc.chat.answer(req.paper_id, req.query, history):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
