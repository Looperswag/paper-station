"""采集器解析逻辑测试：注入假 HTTP，覆盖各源字段映射（无网络）。"""
from datetime import datetime, timezone

import pytest

from app.collectors.arxiv_collector import ArxivCollector
from app.collectors.blog_collector import BlogCollector
from app.collectors.github_collector import GithubCollector
from app.collectors.huggingface_collector import HuggingFaceCollector
from app.utils.config import Config

pytestmark = pytest.mark.unit

_SINCE = datetime(2000, 1, 1, tzinfo=timezone.utc)

_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2606.12345v1</id>
    <title>Test Paper Title</title>
    <summary>This is the abstract text.</summary>
    <published>2026-06-25T00:00:00Z</published>
    <author><name>Jane Doe</name></author>
    <link href="http://arxiv.org/abs/2606.12345v1" rel="alternate" type="text/html"/>
    <link href="http://arxiv.org/pdf/2606.12345v1" rel="related" type="application/pdf"/>
    <category term="cs.AI" scheme="http://arxiv.org/schemas/atom"/>
    <arxiv:primary_category term="cs.AI"/>
  </entry>
</feed>"""

_RSS = """<?xml version="1.0"?>
<rss version="2.0"><channel>
  <item>
    <title>A Blog Post</title>
    <link>https://openai.com/blog/x</link>
    <description>&lt;p&gt;Some HTML content here&lt;/p&gt;</description>
    <pubDate>Thu, 25 Jun 2026 00:00:00 GMT</pubDate>
    <author>OpenAI</author>
  </item>
</channel></rss>"""


class _FakeHttp:
    def __init__(self, text="", json_data=None):
        self._text = text
        self._json = json_data

    def get_text(self, url, params=None, **kwargs):
        return self._text

    def get_json(self, url, params=None, **kwargs):
        return self._json


def test_arxiv_parse():
    collector = ArxivCollector(Config(config_dict={}), http=_FakeHttp(text=_ATOM))
    items = collector.collect(_SINCE)
    assert len(items) == 1
    item = items[0]
    assert item.source == "arxiv"
    assert item.source_id == "2606.12345v1"
    assert item.canonical_id == "arxiv:2606.12345"
    assert item.title == "Test Paper Title"
    assert item.authors == ("Jane Doe",)
    assert item.pdf_url.endswith(".pdf") or "pdf" in item.pdf_url
    assert "cs.AI" in item.categories


def test_huggingface_parse():
    data = [
        {
            "publishedAt": "2026-06-26T20:00:00Z",
            "numComments": 3,
            "paper": {
                "id": "2606.99999",
                "title": "HF Featured Paper",
                "summary": "abstract",
                "upvotes": 42,
                "publishedAt": "2026-06-20T00:00:00Z",
                "authors": [{"name": "Alice"}],
            },
        }
    ]
    collector = HuggingFaceCollector(Config(config_dict={}), http=_FakeHttp(json_data=data))
    items = collector.collect(_SINCE)
    assert len(items) == 1
    assert items[0].canonical_id == "arxiv:2606.99999"
    assert items[0].metrics["hf_upvotes"] == 42.0
    assert items[0].metrics["hf_comments"] == 3.0


def test_blog_parse():
    cfg = Config(config_dict={"BLOG_FEEDS": {"openai": "http://feed"}})
    collector = BlogCollector(cfg, http=_FakeHttp(text=_RSS))
    items = collector.collect(_SINCE)
    assert len(items) == 1
    assert items[0].source == "blog:openai"
    assert items[0].title == "A Blog Post"
    assert "Some HTML content" in items[0].summary_text
    assert "<p>" not in items[0].summary_text  # HTML 已剥离


def test_github_parse():
    data = {
        "items": [
            {
                "full_name": "acme/cool-llm",
                "html_url": "https://github.com/acme/cool-llm",
                "description": "A cool LLM repo",
                "owner": {"login": "acme"},
                "created_at": "2026-06-25T00:00:00Z",
                "stargazers_count": 1200,
                "forks_count": 80,
                "topics": ["llm", "agents"],
                "language": "Python",
            }
        ]
    }
    collector = GithubCollector(Config(config_dict={}), http=_FakeHttp(json_data=data))
    items = collector.collect(_SINCE)
    assert len(items) == 1  # 多 topic 查询同仓库去重为一条
    assert items[0].source == "github"
    assert items[0].metrics["stars"] == 1200.0
    assert items[0].title == "acme/cool-llm"
