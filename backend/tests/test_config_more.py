import pytest

from app.utils.config import Config

pytestmark = pytest.mark.unit


def test_from_env_file(tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        'DIGEST_TOP_N=7\n# a comment\nLLM_MODEL="deepseek-x"\n\nEMAIL_TO=\'a@b.com\'\n',
        encoding="utf-8",
    )
    cfg = Config.load(str(env))
    assert cfg.get_int("DIGEST_TOP_N") == 7
    assert cfg.get("LLM_MODEL") == "deepseek-x"
    assert cfg.get("EMAIL_TO") == "a@b.com"


def test_to_dict_and_getitem():
    cfg = Config(config_dict={"DIGEST_TOP_N": 4})
    assert cfg["DIGEST_TOP_N"] == 4
    assert cfg.to_dict()["DIGEST_TOP_N"] == 4


def test_get_list_from_list_value():
    cfg = Config(config_dict={"ARXIV_CATEGORIES": ["cs.AI", "cs.LG"]})
    assert cfg.get_list("ARXIV_CATEGORIES") == ["cs.AI", "cs.LG"]


def test_load_without_file(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert Config.load().get_int("DIGEST_TOP_N") == 5


def test_env_overrides_file(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text("DIGEST_TOP_N=7\n", encoding="utf-8")
    monkeypatch.setenv("DIGEST_TOP_N", "9")
    assert Config(env_file=str(env)).get_int("DIGEST_TOP_N") == 9
