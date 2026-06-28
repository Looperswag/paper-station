"""信息源采集器。统一输出 RawItem；单源失败自动降级，不阻塞整体。"""

from app.collectors.base import BaseCollector, Collector, run_collectors
from app.collectors.factory import build_collectors

__all__ = ["Collector", "BaseCollector", "run_collectors", "build_collectors"]
