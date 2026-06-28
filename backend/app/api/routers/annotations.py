"""批注路由：按论文列出 / 新建 / 改 / 删。"""
from __future__ import annotations

import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import Services, get_services
from app.api.schemas import AnnotationCreate, AnnotationDTO, AnnotationUpdate
from app.feedback.recorder import record_feedback

router = APIRouter(prefix="/api", tags=["annotations"])


@router.get("/papers/{paper_id}/annotations", response_model=List[AnnotationDTO])
def list_annotations(paper_id: str, svc: Services = Depends(get_services)):
    return svc.store.get_annotations(paper_id)


@router.post("/annotations", response_model=AnnotationDTO)
def create_annotation(body: AnnotationCreate, svc: Services = Depends(get_services)):
    if not svc.store.get_paper(body.paper_id):
        raise HTTPException(status_code=404, detail="未找到该论文")
    ann = body.model_dump()
    ann["id"] = uuid.uuid4().hex
    svc.store.save_annotation(ann)
    record_feedback(svc.store, svc.config, body.paper_id, "annotate")  # 批注 = 强正向信号
    return svc.store.get_annotation(ann["id"])


@router.patch("/annotations/{ann_id}", response_model=AnnotationDTO)
def update_annotation(
    ann_id: str, body: AnnotationUpdate, svc: Services = Depends(get_services)
):
    ann = svc.store.get_annotation(ann_id)
    if not ann:
        raise HTTPException(status_code=404, detail="未找到该批注")
    if body.color is not None:
        ann["color"] = body.color
    if body.comment is not None:
        ann["comment"] = body.comment
    svc.store.save_annotation(ann)
    return svc.store.get_annotation(ann_id)


@router.delete("/annotations/{ann_id}")
def delete_annotation(ann_id: str, svc: Services = Depends(get_services)):
    if not svc.store.delete_annotation(ann_id):
        raise HTTPException(status_code=404, detail="未找到该批注")
    return {"ok": True}
