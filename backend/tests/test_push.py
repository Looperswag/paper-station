import pytest

from app.digest.push.base import build_pushers, push_all
from app.digest.push.email_push import EmailPusher
from app.digest.push.wechat_push import WeChatPusher
from app.models.paper import Digest
from app.utils.config import Config

pytestmark = pytest.mark.unit


def test_email_disabled_when_unconfigured():
    assert EmailPusher(Config(config_dict={"SMTP_HOST": "", "EMAIL_TO": ""})).enabled is False


def test_email_enabled_and_recipients_parsed():
    pusher = EmailPusher(
        Config(config_dict={"SMTP_HOST": "smtp.x.com", "EMAIL_TO": "a@b.com, c@d.com"})
    )
    assert pusher.enabled is True
    assert pusher.recipients == ["a@b.com", "c@d.com"]


def test_wechat_enabled_flags():
    assert WeChatPusher(Config(config_dict={})).enabled is False
    assert WeChatPusher(Config(config_dict={"SERVERCHAN_KEY": "k"})).enabled is True
    assert WeChatPusher(Config(config_dict={"WECOM_WEBHOOK": "http://x"})).enabled is True


def test_build_pushers_and_skip_disabled():
    pushers = build_pushers(Config(config_dict={}))
    assert len(pushers) == 2
    # 全部未配置 -> push_all 跳过所有渠道，返回空
    assert push_all(pushers, Digest(date="2026-06-27")) == []
