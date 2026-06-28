"""画像路由：查看 / 编辑显式兴趣 / 手动重建。"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import Services, get_services
from app.api.schemas import InterestsUpdate, ProfileDTO
from app.profile.builder import ProfileBuilder

router = APIRouter(prefix="/api/profile", tags=["profile"])


def _profile_dto(svc: Services) -> ProfileDTO:
    saved = svc.store.get_profile() or {}
    cfg = saved.get("config") or {}
    centroid = saved.get("centroid")
    path = ProfileBuilder(svc.config, svc.embedder).interests_path()
    interests = path.read_text(encoding="utf-8", errors="ignore") if path.exists() else ""

    counts: dict = {}
    for ev in svc.store.recent_feedback_events(1000):
        counts[ev["event"]] = counts.get(ev["event"], 0) + 1

    return ProfileDTO(
        keywords=list(saved.get("keywords", [])),
        interests=interests,
        dim=None if centroid is None else int(centroid.shape[0]),
        signature=str(cfg.get("signature", "")),
        feedback_counts=counts,
    )


@router.get("", response_model=ProfileDTO)
def get_profile(svc: Services = Depends(get_services)):
    return _profile_dto(svc)


@router.put("/interests", response_model=ProfileDTO)
def update_interests(body: InterestsUpdate, svc: Services = Depends(get_services)):
    path = ProfileBuilder(svc.config, svc.embedder).interests_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body.text, encoding="utf-8")
    svc.pipeline.rebuild_profile()  # 立即用新兴趣重建画像
    return _profile_dto(svc)


@router.post("/rebuild", response_model=ProfileDTO)
def rebuild_profile(svc: Services = Depends(get_services)):
    svc.pipeline.rebuild_profile()
    return _profile_dto(svc)
