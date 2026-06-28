"""带重试、超时与熔断的 HTTP 客户端。

沿用 AI导购KO 项目的 CircuitBreaker 范式，并适配「采集器需要抓取任意 URL、
返回 JSON 或纯文本」的场景。每个数据源持有独立 client，单源熔断不影响其它源。
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

import requests

logger = logging.getLogger(__name__)


class CircuitOpenError(RuntimeError):
    """熔断器打开、请求被阻断时抛出。"""


@dataclass
class CircuitBreaker:
    """熔断器：连续失败超过阈值后打开，阻断请求一段时间后转半开试探。"""

    failure_threshold: int = 5
    reset_timeout: int = 60

    _failure_count: int = field(default=0, init=False)
    _last_failure_time: Optional[float] = field(default=None, init=False)
    _state: str = field(default="closed", init=False)  # closed / open / half-open
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False)

    def record_failure(self) -> None:
        with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.time()
            if self._failure_count >= self.failure_threshold:
                self._state = "open"
                logger.warning("熔断器打开：连续失败 %d 次", self._failure_count)

    def record_success(self) -> None:
        with self._lock:
            self._failure_count = 0
            self._state = "closed"

    def is_open(self) -> bool:
        with self._lock:
            if self._state != "open":
                return False
            if (
                self._last_failure_time
                and time.time() - self._last_failure_time >= self.reset_timeout
            ):
                self._state = "half-open"
                logger.info("熔断器转为半开，放行一次试探请求")
                return False
            return True


# 礼貌的默认 UA，避免被部分站点直接拒绝。
_DEFAULT_UA = (
    "PaperStation/0.1 (+https://github.com/; research digest bot) "
    "python-requests"
)


class HttpClient:
    """通用 HTTP 客户端：指数退避重试 + 熔断 + 会话复用。"""

    def __init__(
        self,
        timeout: int = 30,
        max_retries: int = 3,
        retry_delay: float = 1.0,
        circuit_breaker_threshold: int = 5,
        circuit_breaker_reset_timeout: int = 60,
        headers: Optional[Dict[str, str]] = None,
    ) -> None:
        self.timeout = timeout
        self.max_retries = max(1, max_retries)
        self.retry_delay = retry_delay
        self.session = requests.Session()
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=circuit_breaker_threshold,
            reset_timeout=circuit_breaker_reset_timeout,
        )
        self.default_headers = {"User-Agent": _DEFAULT_UA}
        if headers:
            self.default_headers.update(headers)

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        """发起请求，返回 Response（已 raise_for_status）。失败重试后抛最后异常。"""
        if self.circuit_breaker.is_open():
            raise CircuitOpenError(f"熔断器打开，已阻断对 {url} 的请求")

        headers = {**self.default_headers, **kwargs.pop("headers", {})}
        kwargs.setdefault("timeout", self.timeout)
        last_exc: Optional[Exception] = None

        for attempt in range(self.max_retries):
            try:
                response = self.session.request(method, url, headers=headers, **kwargs)
                response.raise_for_status()
                self.circuit_breaker.record_success()
                return response
            except requests.exceptions.RequestException as exc:
                last_exc = exc
                self.circuit_breaker.record_failure()
                logger.warning(
                    "请求失败 (%d/%d) %s：%s", attempt + 1, self.max_retries, url, exc
                )
                if self.circuit_breaker.is_open():
                    break
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay * (2**attempt))

        raise last_exc or RuntimeError(f"请求在 {self.max_retries} 次尝试后仍失败：{url}")

    def get_json(
        self, url: str, params: Optional[Dict[str, Any]] = None, **kwargs: Any
    ) -> Any:
        return self.request("GET", url, params=params, **kwargs).json()

    def get_text(
        self, url: str, params: Optional[Dict[str, Any]] = None, **kwargs: Any
    ) -> str:
        return self.request("GET", url, params=params, **kwargs).text

    def post_json(self, url: str, **kwargs: Any) -> Any:
        return self.request("POST", url, **kwargs).json()

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> "HttpClient":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()
