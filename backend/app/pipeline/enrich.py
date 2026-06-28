"""正文增强：为论文抓取全文，供 LLM 总结与 RAG 使用。

策略按主源分流：
- arXiv：优先 ar5iv 的 HTML5 渲染（便于后续文本批注），抽正文；
- 博客：抓原文 URL，readability 抽正文；
- GitHub：抓 README。
全程降级：缺依赖或抓取失败时，返回原 Paper（full_text 留空，总结回退摘要）。
"""
from __future__ import annotations

import logging
import re
from dataclasses import replace
from typing import Optional

from app.models.paper import Paper
from app.utils.api_client import HttpClient
from app.utils.config import Config

logger = logging.getLogger(__name__)

_MAX_FULLTEXT = 50000  # 全文存储上限（字符）
_ARXIV_NUM = re.compile(r"(\d{4}\.\d{4,5})")
_TAG_RE = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def enrich_paper(paper: Paper, http: HttpClient, config: Config) -> Paper:
    """返回带 full_text 的新 Paper；失败则原样返回。"""
    if paper.full_text:
        return paper
    try:
        text = _fetch_fulltext(paper, http)
    except Exception as exc:
        logger.info("正文增强失败（保留摘要）：%s | %s", paper.id, exc)
        return paper
    if not text:
        return paper
    return replace(paper, full_text=text[:_MAX_FULLTEXT])


def _fetch_fulltext(paper: Paper, http: HttpClient) -> Optional[str]:
    source = paper.source.split(":")[0]
    if source == "github":
        return _fetch_github_readme(paper, http)
    if source == "blog":
        return _extract_main(http.get_text(paper.url), paper.url)
    # arxiv / huggingface -> ar5iv
    match = _ARXIV_NUM.search(paper.id) or _ARXIV_NUM.search(paper.url)
    if match:
        url = f"https://ar5iv.org/abs/{match.group(1)}"
        return _extract_main(http.get_text(url), url)
    return None


def _fetch_github_readme(paper: Paper, http: HttpClient) -> Optional[str]:
    full_name = paper.title.strip()  # github 源的 title 即 owner/repo
    if "/" not in full_name:
        return None
    api = f"https://api.github.com/repos/{full_name}/readme"
    text = http.get_text(api, headers={"Accept": "application/vnd.github.raw"})
    return text.strip() or None


def _extract_main(raw_html: str, url: str) -> Optional[str]:
    """从 HTML 抽主正文：优先 trafilatura，其次 BeautifulSoup，最后正则兜底。"""
    if not raw_html:
        return None
    try:
        import trafilatura

        extracted = trafilatura.extract(raw_html, url=url, favor_recall=True)
        if extracted and extracted.strip():
            return extracted.strip()
    except ImportError:
        pass
    except Exception as exc:  # pragma: no cover
        logger.debug("trafilatura 抽取异常：%s", exc)

    try:
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(raw_html, "html.parser")
        for tag in soup(["script", "style", "nav", "header", "footer"]):
            tag.decompose()
        text = soup.get_text(separator="\n")
        return _WS.sub(" ", text).strip() or None
    except ImportError:
        return _WS.sub(" ", _TAG_RE.sub(" ", raw_html)).strip() or None
