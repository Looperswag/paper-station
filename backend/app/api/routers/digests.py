"""日报路由：最新 / 按日期 / 可用日期列表。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import Services, get_services
from app.api.schemas import DigestDTO, PaperCardDTO

router = APIRouter(prefix="/api/digests", tags=["digests"])


@router.get("/dates")
def list_dates(svc: Services = Depends(get_services)):
    return {"dates": svc.store.available_digest_dates()}


@router.get("/latest", response_model=DigestDTO)
def latest(svc: Services = Depends(get_services)) -> DigestDTO:
    date = svc.store.latest_digest_date()
    if not date:
        raise HTTPException(status_code=404, detail="暂无日报，请先运行流水线 scripts/run_once.py")
    return _build(svc, date)


@router.get("/{date}", response_model=DigestDTO)
def by_date(date: str, svc: Services = Depends(get_services)) -> DigestDTO:
    entries = svc.store.get_digest_scored(date)
    if not entries:
        raise HTTPException(status_code=404, detail="该日期暂无日报")
    return DigestDTO(date=date, entries=[PaperCardDTO.from_scored(sp) for sp in entries])


def _build(svc: Services, date: str) -> DigestDTO:
    entries = svc.store.get_digest_scored(date)
    return DigestDTO(date=date, entries=[PaperCardDTO.from_scored(sp) for sp in entries])
