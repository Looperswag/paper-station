"""反馈路由：显式记录 like/dismiss（open/ask/annotate 由各自端点自动埋点）。"""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import Services, get_services
from app.api.schemas import FeedbackCreate, FeedbackEventDTO
from app.feedback.recorder import record_feedback

router = APIRouter(prefix="/api", tags=["feedback"])

_VALID_EVENTS = {"like", "dismiss", "open", "ask", "annotate"}


@router.post("/feedback")
def create_feedback(body: FeedbackCreate, svc: Services = Depends(get_services)):
    if body.event not in _VALID_EVENTS:
        raise HTTPException(status_code=400, detail=f"未知反馈类型：{body.event}")
    if not svc.store.get_paper(body.paper_id):
        raise HTTPException(status_code=404, detail="未找到该论文")
    record_feedback(svc.store, svc.config, body.paper_id, body.event)
    return {"ok": True}


@router.get("/feedback/recent", response_model=List[FeedbackEventDTO])
def recent_feedback(limit: int = 50, svc: Services = Depends(get_services)):
    return svc.store.recent_feedback_events(limit)
