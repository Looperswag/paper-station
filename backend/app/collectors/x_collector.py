"""X.com 采集器（尽力 + 自动降级）。

X 官方 API 受限/付费，社区抓取脆弱。按已确认策略：默认关闭（ENABLE_X=false）；
开启后尝试可用后端，失败则返回空，不阻塞主流程。这里预留接入点——可对接
agent-reach 的 Twitter/X 工具，或填入 X API Bearer Token 后实现 `_fetch_via_api`。

Facebook/Meta 的研究内容通过 blog:metaai（RSS）覆盖，无需独立社交抓取。
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import List

from app.collectors.base import BaseCollector
from app.models.paper import RawItem

logger = logging.getLogger(__name__)

# 精选关注账号（开启后由具体后端消费）。
_DEFAULT_ACCOUNTS = [
    "OpenAI",
    "AnthropicAI",
    "GoogleDeepMind",
    "AIatMeta",
    "_akhaliq",  # 常发 arXiv 速递
]


class XCollector(BaseCollector):
    name = "x"

    @property
    def enabled(self) -> bool:
        return self.config.get_bool("ENABLE_X", False)

    def collect(self, since: datetime) -> List[RawItem]:
        accounts = self.config.get_list("X_ACCOUNTS", _DEFAULT_ACCOUNTS)
        items = self._fetch(accounts, since)
        if not items:
            logger.info("X 采集未配置可用后端或无结果，已降级（返回空）。")
        return items

    def _fetch(self, accounts: List[str], since: datetime) -> List[RawItem]:
        """接入点：在此实现 agent-reach / X API 抓取并映射为 RawItem。

        当前为降级实现，恒返回空。实现后从精选账号抓取近 since 的推文，
        提取其中的论文/项目链接，metrics 用点赞/转发数作为 engagement 信号。
        """
        return []
