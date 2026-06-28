"""把论文正文翻译成简体中文（LLM）。分块 + 并发，超长截断；无 LLM 时返回空。"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional

from app.analysis.llm.client import LLMClient
from app.pipeline.chunk import chunk_text
from app.utils.config import Config

logger = logging.getLogger(__name__)

_SYSTEM = (
    "你是专业的学术翻译。把用户提供的论文/技术文本忠实、通顺地翻译成简体中文，"
    "保留专业术语、人名、数学记号与缩写（必要时中英并注），不增删、不解释，"
    "只输出译文本身。"
)
_CHUNK_CHARS = 2200
_MAX_WORKERS = 6
_CHUNK_MAX_TOKENS = 3000


class Translator:
    def __init__(self, config: Config, llm: Optional[LLMClient] = None) -> None:
        self.config = config
        self.llm = llm or LLMClient(config)
        self.model = config.get("LLM_TRANSLATE_MODEL", "deepseek-v4-flash")
        self.max_chars = config.get_int("LLM_TRANSLATE_MAX_CHARS", 16000)

    @property
    def available(self) -> bool:
        return self.llm.available

    def translate_to_chinese(self, text: str) -> str:
        """返回中文译文；不可用或失败时返回空串（由调用方决定回退）。"""
        text = (text or "").strip()
        if not text or not self.llm.available:
            return ""

        truncated = text[: self.max_chars]
        chunks = chunk_text(truncated, size=_CHUNK_CHARS, overlap=0) or [truncated]

        results: List[str] = [""] * len(chunks)

        def _worker(index: int, piece: str) -> None:
            result = self.llm.complete(
                [
                    {"role": "system", "content": _SYSTEM},
                    {"role": "user", "content": piece},
                ],
                model=self.model,
                max_tokens=_CHUNK_MAX_TOKENS,
            )
            results[index] = result.text if result.ok else ""

        with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as pool:
            for i, piece in enumerate(chunks):
                pool.submit(_worker, i, piece)

        translated = "\n\n".join(r for r in results if r).strip()
        if len(text) > self.max_chars and translated:
            translated += "\n\n（……正文较长，仅翻译前部；完整内容见「原文」或原始链接。）"
        return translated
