import pytest

from app.utils.config import Config

pytestmark = pytest.mark.unit


def test_defaults_present():
    cfg = Config()
    assert cfg.get("LLM_PROVIDER") == "deepseek"
    assert cfg.get_int("DIGEST_TOP_N") == 5


def test_dict_override():
    cfg = Config(config_dict={"DIGEST_TOP_N": 3})
    assert cfg.get_int("DIGEST_TOP_N") == 3


def test_env_override_typed(monkeypatch):
    monkeypatch.setenv("DIGEST_TOP_N", "8")
    monkeypatch.setenv("SMTP_USE_SSL", "false")
    monkeypatch.setenv("RANK_W_RELEVANCE", "0.5")
    cfg = Config()
    assert cfg.get_int("DIGEST_TOP_N") == 8
    assert cfg.get_bool("SMTP_USE_SSL") is False
    assert cfg.get_float("RANK_W_RELEVANCE") == 0.5


def test_get_list_parses_csv():
    cfg = Config(config_dict={"ARXIV_CATEGORIES": "cs.AI, cs.CL ,cs.LG"})
    assert cfg.get_list("ARXIV_CATEGORIES") == ["cs.AI", "cs.CL", "cs.LG"]


def test_immutable():
    cfg = Config()
    with pytest.raises(Exception):
        cfg._config = {}  # type: ignore[misc]
