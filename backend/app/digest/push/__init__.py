"""推送渠道：邮件 + 微信。站内日报由 Store 持久化，始终保留。"""

from app.digest.push.base import PushResult, Pusher, build_pushers
from app.digest.push.email_push import EmailPusher
from app.digest.push.wechat_push import WeChatPusher

__all__ = ["PushResult", "Pusher", "EmailPusher", "WeChatPusher", "build_pushers"]
