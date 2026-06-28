"""邮件推送（SMTP）。未配置 SMTP_HOST/EMAIL_TO 时 enabled=False，自动跳过。"""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from typing import List

from app.digest.builder import render_html, render_markdown
from app.digest.push.base import PushResult
from app.models.paper import Digest
from app.utils.config import Config

logger = logging.getLogger(__name__)


class EmailPusher:
    name = "email"

    def __init__(self, config: Config) -> None:
        self.config = config
        self.host = config.get("SMTP_HOST", "")
        self.port = config.get_int("SMTP_PORT", 465)
        self.use_ssl = config.get_bool("SMTP_USE_SSL", True)
        self.user = config.get("SMTP_USER", "")
        self.password = config.get("SMTP_PASSWORD", "")
        self.sender = config.get("EMAIL_FROM", "") or self.user
        self.recipients = config.get_list("EMAIL_TO", [])

    @property
    def enabled(self) -> bool:
        return bool(self.host and self.recipients)

    def push(self, digest: Digest) -> PushResult:
        message = self._build_message(digest)
        if self.use_ssl:
            with smtplib.SMTP_SSL(self.host, self.port, timeout=30) as server:
                self._send(server, message)
        else:
            with smtplib.SMTP(self.host, self.port, timeout=30) as server:
                server.starttls()
                self._send(server, message)
        return PushResult(channel=self.name, ok=True, detail=f"已发往 {len(self.recipients)} 个收件人")

    def _send(self, server: smtplib.SMTP, message: EmailMessage) -> None:
        if self.user and self.password:
            server.login(self.user, self.password)
        server.send_message(message)

    def _build_message(self, digest: Digest) -> EmailMessage:
        message = EmailMessage()
        message["Subject"] = f"📰 前沿论文 Top{len(digest.entries)} · {digest.date}"
        message["From"] = self.sender
        message["To"] = ", ".join(self.recipients)
        message.set_content(render_markdown(digest))  # 纯文本兜底
        message.add_alternative(render_html(digest), subtype="html")
        return message
