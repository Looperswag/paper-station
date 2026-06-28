"""离线流水线：去重合并、正文增强、分块。"""

from app.pipeline.chunk import chunk_text
from app.pipeline.dedup import dedup
from app.pipeline.enrich import enrich_paper

__all__ = ["dedup", "enrich_paper", "chunk_text"]
