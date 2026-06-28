"""采集器基类、协议与统一运行入口。"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import List, Optional, Protocol, Sequence, runtime_checkable

from app.models.paper import RawItem
from app.utils.api_client import HttpClient
from app.utils.config import Config

logger = logging.getLogger(__name__)


@runtime_checkable
class Collector(Protocol):
    """采集器协议：给定时间下界，返回该源的原始条目。"""

    name: str

    def collect(self, since: datetime) -> List[RawItem]: ...


class BaseCollector:
    """采集器基类，提供共享 HTTP 客户端与启用开关。"""

    name: str = "base"

    def __init__(self, config: Config, http: Optional[HttpClient] = None) -> None:
        self.config = config
        self.http = http or HttpClient(
            timeout=config.get_int("HTTP_TIMEOUT", 30),
            max_retries=config.get_int("HTTP_MAX_RETRIES", 3),
        )

    @property
    def enabled(self) -> bool:
        return True

    def collect(self, since: datetime) -> List[RawItem]:  # pragma: no cover - 抽象
        raise NotImplementedError


def parse_struct_time(struct_time: Optional[time.struct_time]) -> Optional[datetime]:
    """feedparser 的 *_parsed（UTC struct_time）-> timezone-aware datetime。"""
    if not struct_time:
        return None
    try:
        return datetime(*struct_time[:6], tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def parse_iso(value: Optional[str]) -> Optional[datetime]:
    """解析 ISO8601 字符串（含 'Z'）为 timezone-aware datetime；无时区则按 UTC。"""
    if not value:
        return None
    try:
        from dateutil import parser as _dateparser  # 容错最强

        dt = _dateparser.parse(value)
    except Exception:
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def run_collectors(collectors: Sequence[Collector], since: datetime) -> List[RawItem]:
    """逐个运行采集器，捕获异常实现降级，汇总所有 RawItem。"""
    items: List[RawItem] = []
    for collector in collectors:
        if not getattr(collector, "enabled", True):
            logger.info("跳过未启用的采集器：%s", collector.name)
            continue
        try:
            got = collector.collect(since)
            logger.info("采集器 %-14s 收到 %d 条", collector.name, len(got))
            items.extend(got)
        except Exception as exc:
            logger.warning("采集器 %s 失败（已降级跳过）：%s", collector.name, exc)
    return items
