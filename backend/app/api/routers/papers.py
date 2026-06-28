"""论文路由：列表 / 详情 / 阅读器正文（懒抓全文）。"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException

from app.analysis.translator import Translator
from app.api.deps import Services, get_services
from app.api.schemas import PaperCardDTO, PaperContentDTO, PaperDetailDTO
from app.feedback.recorder import record_feedback
from app.models.paper import ScoreBreakdown, ScoredPaper
from app.pipeline.enrich import enrich_paper
from app.utils.api_client import HttpClient

router = APIRouter(prefix="/api/papers", tags=["papers"])


@router.get("", response_model=List[PaperCardDTO])
def list_papers(
    date: Optional[str] = None,
    limit: int = 50,
    svc: Services = Depends(get_services),
) -> List[PaperCardDTO]:
    date = date or svc.store.latest_digest_date()
    if not date:
        return []
    return [PaperCardDTO.from_scored(sp) for sp in svc.store.get_ranked_for_date(date, limit)]


@router.get("/{paper_id}/content", response_model=PaperContentDTO)
def content(
    paper_id: str,
    lang: str = "zh",
    svc: Services = Depends(get_services),
) -> PaperContentDTO:
    paper = svc.store.get_paper(paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail="未找到该论文")
    record_feedback(svc.store, svc.config, paper_id, "open")  # 打开阅读器 = 正向信号
    # 懒抓全文：阅读器首次打开时若无全文则尝试增强一次
    if not paper.full_text:
        enriched = enrich_paper(paper, HttpClient(timeout=20, max_retries=1), svc.config)
        if enriched.full_text:
            svc.store.upsert_paper(enriched)
            paper = enriched

    original = paper.full_text or paper.abstract or ""
    is_full = bool(paper.full_text)

    if lang == "en":
        return PaperContentDTO(
            id=paper.id, title=paper.title, url=paper.url, pdf_url=paper.pdf_url,
            content=original, is_full_text=is_full, lang="en", translated=False,
        )

    # lang == zh：先用缓存译文，否则懒翻译并落库；翻译失败回退原文
    zh = svc.store.get_full_text_zh(paper_id)
    translated = bool(zh)
    if not zh and original:
        zh = Translator(svc.config, svc.llm).translate_to_chinese(original)
        if zh:
            svc.store.save_full_text_zh(paper_id, zh)
            translated = True
    return PaperContentDTO(
        id=paper.id, title=paper.title, url=paper.url, pdf_url=paper.pdf_url,
        content=zh or original, is_full_text=is_full, lang="zh", translated=translated,
    )


@router.get("/{paper_id}", response_model=PaperDetailDTO)
def detail(paper_id: str, svc: Services = Depends(get_services)) -> PaperDetailDTO:
    paper = svc.store.get_paper(paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail="未找到该论文")
    date = svc.store.latest_digest_date()
    score = svc.store.get_score(paper_id, date) if date else None
    sp = ScoredPaper(
        paper=paper,
        score=score or ScoreBreakdown(),
        summary=svc.store.get_summary(paper_id),
        impact=svc.store.get_impact(paper_id),
    )
    return PaperDetailDTO.from_scored(sp)
