import pytest

from app.models.paper import Paper
from app.pipeline.enrich import enrich_paper
from app.utils.config import Config

pytestmark = pytest.mark.unit


class _FakeHttp:
    def __init__(self, text):
        self._text = text

    def get_text(self, url, params=None, **kwargs):
        return self._text


def test_enrich_blog_extracts_text():
    paper = Paper(id="blog:x", source="blog:openai", url="http://x", title="t", abstract="a")
    http = _FakeHttp("<html><body><p>Hello world content here</p></body></html>")
    out = enrich_paper(paper, http, Config(config_dict={}))
    assert out.full_text and "Hello world content here" in out.full_text


def test_enrich_keeps_existing_fulltext():
    paper = Paper(id="x", source="arxiv", url="u", title="t", full_text="already-have-it")
    out = enrich_paper(paper, None, Config(config_dict={}))  # 已有全文则直接返回，不触网
    assert out.full_text == "already-have-it"


def test_enrich_failure_returns_original():
    class _Boom:
        def get_text(self, *a, **k):
            raise RuntimeError("network down")

    paper = Paper(id="blog:y", source="blog:openai", url="http://y", title="t", abstract="a")
    out = enrich_paper(paper, _Boom(), Config(config_dict={}))
    assert out.full_text is None  # 失败降级，保留原对象
