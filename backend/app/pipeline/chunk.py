"""正文分块（供 RAG / 全文向量化）。按段落聚合到目标长度，带重叠。"""
from __future__ import annotations

import re
from typing import List

_PARA_RE = re.compile(r"\n\s*\n")


def chunk_text(text: str, size: int = 1200, overlap: int = 150) -> List[str]:
    """把长文切成约 `size` 字符的块，块间重叠 `overlap` 字符。

    优先按段落边界聚合；超长段落按字符硬切。空文本返回空列表。
    """
    text = (text or "").strip()
    if not text:
        return []

    paragraphs = [p.strip() for p in _PARA_RE.split(text) if p.strip()]
    chunks: List[str] = []
    buffer = ""
    for para in paragraphs:
        if len(para) > size:
            if buffer:
                chunks.append(buffer)
                buffer = ""
            chunks.extend(_hard_split(para, size, overlap))
            continue
        if len(buffer) + len(para) + 1 <= size:
            buffer = f"{buffer}\n{para}" if buffer else para
        else:
            chunks.append(buffer)
            tail = buffer[-overlap:] if overlap and len(buffer) > overlap else ""
            buffer = f"{tail}\n{para}" if tail else para
    if buffer:
        chunks.append(buffer)
    return chunks


def _hard_split(text: str, size: int, overlap: int) -> List[str]:
    step = max(1, size - overlap)
    return [text[i : i + size] for i in range(0, len(text), step)]
