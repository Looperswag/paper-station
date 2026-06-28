"""推送渠道协议与工厂。"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List, Protocol, runtime_checkable

from app.models.paper import Digest
from app.utils.config import Config

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PushResult:
    channel: str
    ok: bool
    detail: str = ""


@runtime_checkable
class Pusher(Protocol):
    name: str

    @property
    def enabled(self) -> bool: ...

    def push(self, digest: Digest) -> PushResult: ...


def build_pushers(config: Config) -> List[Pusher]:
    """构造全部已启用的推送器（未配置的渠道 enabled=False，会被跳过）。"""
    from app.digest.push.email_push import EmailPusher
    from app.digest.push.wechat_push import WeChatPusher

    return [EmailPusher(config), WeChatPusher(config)]


def push_all(pushers: List[Pusher], digest: Digest) -> List[PushResult]:
    """逐渠道推送，单渠道失败不影响其它。返回各渠道结果。"""
    results: List[PushResult] = []
    for pusher in pushers:
        if not pusher.enabled:
            continue
        try:
            result = pusher.push(digest)
        except Exception as exc:
            logger.warning("渠道 %s 推送异常：%s", pusher.name, exc)
            result = PushResult(channel=pusher.name, ok=False, detail=str(exc))
        level = logging.INFO if result.ok else logging.WARNING
        logger.log(level, "推送 %s：%s %s", pusher.name, "成功" if result.ok else "失败", result.detail)
        results.append(result)
    return results
