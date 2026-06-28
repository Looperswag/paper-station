"""反馈埋点：把用户行为（打开/批注/问答/喜欢/忽略）记入 feedback_events。

设计原则：永不影响主请求——任何异常都吞掉并记日志。事件权重（含符号）取自配置
FEEDBACK_WEIGHTS，由画像构建时按近期衰减聚合成行为质心。
"""
from __future__ import annotations

import logging

from app.persistence.store import Store
from app.utils.config import Config

logger = logging.getLogger(__name__)


def feedback_weight(config: Config, event: str) -> float:
    """从配置解析事件权重（含符号）；未知事件记 0。"""
    weights = config.get("FEEDBACK_WEIGHTS", {})
    if isinstance(weights, dict):
        try:
            return float(weights.get(event, 0.0))
        except (TypeError, ValueError):
            return 0.0
    return 0.0


def record_feedback(store: Store, config: Config, paper_id: str, event: str) -> None:
    """记录一次反馈事件，失败仅记日志、绝不抛出。"""
    try:
        store.save_feedback_event(paper_id, event, feedback_weight(config, event))
    except Exception as exc:  # noqa: BLE001 - 埋点不得影响主流程
        logger.warning("反馈记录失败（忽略）：%s", exc)
