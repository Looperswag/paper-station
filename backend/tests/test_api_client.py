import pytest
import requests

from app.utils.api_client import CircuitBreaker, CircuitOpenError, HttpClient

pytestmark = pytest.mark.unit


def test_circuit_opens_after_threshold():
    cb = CircuitBreaker(failure_threshold=2, reset_timeout=60)
    assert cb.is_open() is False
    cb.record_failure()
    assert cb.is_open() is False
    cb.record_failure()
    assert cb.is_open() is True
    cb.record_success()
    assert cb.is_open() is False


def test_circuit_half_open_after_timeout():
    cb = CircuitBreaker(failure_threshold=1, reset_timeout=0)
    cb.record_failure()
    # reset_timeout=0 -> 立即转半开 -> 放行
    assert cb.is_open() is False


def test_httpclient_blocks_when_open():
    client = HttpClient()
    client.circuit_breaker.failure_threshold = 1
    client.circuit_breaker.record_failure()
    with pytest.raises(CircuitOpenError):
        client.request("GET", "http://example.com")


def test_httpclient_retries_then_succeeds(monkeypatch):
    calls = {"n": 0}

    class _Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"ok": 1}

    def fake_request(method, url, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise requests.exceptions.ConnectionError("boom")
        return _Resp()

    client = HttpClient(max_retries=2, retry_delay=0)
    monkeypatch.setattr(client.session, "request", fake_request)
    assert client.get_json("http://example.com") == {"ok": 1}
    assert calls["n"] == 2  # 第一次失败，第二次成功
