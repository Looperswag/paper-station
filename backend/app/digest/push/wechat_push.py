"""微信推送：Server酱 和/或 企业微信群机器人。两者皆未配置时自动跳过。"""
from __future__ import annotations

import logging
from typing import List

from app.digest.builder import render_wechat
from app.digest.push.base import PushResult
from app.models.paper import Digest
from app.utils.api_client import HttpClient
from app.utils.config import Config

logger = logging.getLogger(__name__)


class WeChatPusher:
    name = "wechat"

    def __init__(self, config: Config) -> None:
        self.config = config
        self.serverchan_key = config.get("SERVERCHAN_KEY", "")
        self.wecom_webhook = config.get("WECOM_WEBHOOK", "")
        self.http = HttpClient(timeout=15, max_retries=2)

    @property
    def enabled(self) -> bool:
        return bool(self.serverchan_key or self.wecom_webhook)

    def push(self, digest: Digest) -> PushResult:
        title = f"📰 前沿论文 Top{len(digest.entries)} · {digest.date}"
        body = render_wechat(digest)
        sent: List[str] = []
        errors: List[str] = []

        if self.serverchan_key:
            try:
                self._push_serverchan(title, body)
                sent.append("serverchan")
            except Exception as exc:
                errors.append(f"serverchan:{exc}")
        if self.wecom_webhook:
            try:
                self._push_wecom(body)
                sent.append("wecom")
            except Exception as exc:
                errors.append(f"wecom:{exc}")

        ok = bool(sent)
        return PushResult(channel=self.name, ok=ok, detail=", ".join(sent + errors))

    def _push_serverchan(self, title: str, body: str) -> None:
        url = f"https://sctapi.ftqq.com/{self.serverchan_key}.send"
        self.http.request("POST", url, data={"title": title, "desp": body})

    def _push_wecom(self, body: str) -> None:
        payload = {"msgtype": "markdown", "markdown": {"content": body}}
        self.http.request("POST", self.wecom_webhook, json=payload)
