"""根据配置组装采集器列表。"""
from __future__ import annotations

from typing import List

from app.collectors.arxiv_collector import ArxivCollector
from app.collectors.base import Collector
from app.collectors.blog_collector import BlogCollector
from app.collectors.github_collector import GithubCollector
from app.collectors.huggingface_collector import HuggingFaceCollector
from app.collectors.x_collector import XCollector
from app.utils.config import Config


def build_collectors(config: Config) -> List[Collector]:
    """构造全部采集器。X 由其 enabled 决定是否真正运行（run_collectors 会跳过）。"""
    return [
        ArxivCollector(config),
        HuggingFaceCollector(config),
        BlogCollector(config),
        GithubCollector(config),
        XCollector(config),
    ]
