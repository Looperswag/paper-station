"""领域数据模型（全部 frozen dataclass，遵循不可变约定）。"""

from app.models.paper import (
    Digest,
    Impact,
    Paper,
    RawItem,
    ScoreBreakdown,
    ScoredPaper,
    Summary,
    canonical_id,
    utcnow,
)

__all__ = [
    "RawItem",
    "Paper",
    "Summary",
    "Impact",
    "ScoreBreakdown",
    "ScoredPaper",
    "Digest",
    "canonical_id",
    "utcnow",
]
