import pytest

from app.analysis.llm.client import LLMClient, _extract_json
from app.utils.config import Config

pytestmark = pytest.mark.unit


def test_extract_json_plain():
    assert _extract_json('{"a": 1}') == {"a": 1}


def test_extract_json_fenced():
    text = "好的：\n```json\n{\"a\": 1, \"b\": [2,3]}\n```\n以上。"
    assert _extract_json(text) == {"a": 1, "b": [2, 3]}


def test_extract_json_embedded_prose():
    text = "结果是 {\"x\": \"y\"} 这样的。"
    assert _extract_json(text) == {"x": "y"}


def test_extract_json_invalid():
    assert _extract_json("not json at all") is None
    assert _extract_json("") is None


def test_unavailable_client_degrades():
    client = LLMClient(Config(config_dict={"LLM_API_KEY": ""}))
    assert client.available is False
    assert client.complete([{"role": "user", "content": "hi"}]).ok is False
    assert client.complete_json("sys", "user") is None
    assert list(client.stream([{"role": "user", "content": "hi"}])) == []
