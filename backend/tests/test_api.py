import pytest
from fastapi.testclient import TestClient

from app.analysis.llm.client import LLMClient
from app.api.deps import Services, get_services
from app.embeddings.embedding_service import EmbeddingService
from app.models.paper import Impact, Paper, ScoreBreakdown, ScoredPaper, Summary, utcnow
from app.persistence.store import Store
from app.rag.chat import ChatService
from app.services.pipeline_service import PipelineService
from app.utils.config import Config

pytestmark = pytest.mark.unit

_DATE = "2026-06-27"
_PID = "arxiv:2401.00001"


@pytest.fixture
def services(tmp_path) -> Services:
    cfg = Config(config_dict={
        "EMBEDDING_DIM": 128, "LLM_API_KEY": "",
        # 隔离画像文件到 tmp（可写、不碰真实 interests.md）
        "INTERESTS_FILE": str(tmp_path / "interests.md"),
        "PROFILE_NOTES_DIR": str(tmp_path / "notes"),
    })
    store = Store("sqlite:///:memory:")
    paper = Paper(
        id=_PID,
        source="arxiv",
        url="https://arxiv.org/abs/2401.00001",
        title="A Test RAG Paper",
        abstract="We propose retrieval augmented generation.",
        full_text="Method. We retrieve chunks and generate answers. Results: 90% accuracy.",
        published_at=utcnow(),
    )
    store.upsert_paper(paper)
    store.save_summary(_PID, Summary(tldr="一种RAG方法", contributions=("贡献A",), tags=("RAG",)))
    store.save_impact(_PID, Impact(relevance_reason="与你的RAG兴趣相关"))
    store.save_scores(_DATE, [ScoredPaper(paper=paper, score=ScoreBreakdown(composite=0.9), rank=1)])
    store.save_digest(_DATE, [_PID], ["email"])
    embedder = EmbeddingService(cfg)
    llm = LLMClient(cfg)
    svc = Services(
        cfg, store, embedder, llm, ChatService(store, embedder, llm),
        PipelineService(cfg, store, embedder=embedder, llm=llm),
    )
    yield svc
    store.close()


@pytest.fixture
def client(services):
    # 不用 `with`：跳过 lifespan（手动注入 services），避免 anyio/3.14 生命周期边角问题
    from app.api.server import app

    app.dependency_overrides[get_services] = lambda: services
    app.state.services = services
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_digest_latest(client):
    resp = client.get("/api/digests/latest")
    assert resp.status_code == 200
    body = resp.json()
    assert body["date"] == _DATE
    assert body["entries"][0]["title"] == "A Test RAG Paper"
    assert body["entries"][0]["tldr"] == "一种RAG方法"


def test_digest_dates(client):
    assert _DATE in client.get("/api/digests/dates").json()["dates"]


def test_papers_list(client):
    items = client.get("/api/papers", params={"date": _DATE}).json()
    assert any(i["id"] == _PID for i in items)


def test_paper_detail(client):
    body = client.get(f"/api/papers/{_PID}").json()
    assert body["title"] == "A Test RAG Paper"
    assert body["has_full_text"] is True
    assert body["summary"]["tldr"] == "一种RAG方法"
    assert body["impact"]["relevance_reason"] == "与你的RAG兴趣相关"


def test_paper_content(client):
    body = client.get(f"/api/papers/{_PID}/content").json()
    assert body["is_full_text"] is True
    assert "accuracy" in body["content"].lower()


def test_chat_sse_stream(client):
    resp = client.post("/api/chat", json={"paper_id": _PID, "query": "用了什么方法？"})
    assert resp.status_code == 200
    text = resp.text
    assert '"type": "sources"' in text
    assert '"type": "done"' in text


def test_chat_unknown_paper(client):
    resp = client.post("/api/chat", json={"paper_id": "nope", "query": "x"})
    assert '"type": "error"' in resp.text


# --------------------------------------------------------------- 反馈
def test_feedback_record_and_recent(client):
    assert client.post("/api/feedback", json={"paper_id": _PID, "event": "like"}).json()["ok"]
    # open 由 content 端点自动埋点
    client.get(f"/api/papers/{_PID}/content")
    events = client.get("/api/feedback/recent").json()
    kinds = {e["event"] for e in events}
    assert "like" in kinds and "open" in kinds


def test_feedback_rejects_unknown_event(client):
    assert client.post("/api/feedback", json={"paper_id": _PID, "event": "spam"}).status_code == 400


def test_feedback_unknown_paper(client):
    assert client.post("/api/feedback", json={"paper_id": "nope", "event": "like"}).status_code == 404


# --------------------------------------------------------------- 画像
def test_profile_get(client):
    body = client.get("/api/profile").json()
    assert "keywords" in body and "interests" in body and "feedback_counts" in body


def test_profile_update_interests_rebuilds(client):
    resp = client.put("/api/profile/interests", json={"text": "意图分类 与 导购 agent 评测体系"})
    assert resp.status_code == 200
    assert "意图分类" in resp.json()["interests"]
    # 重建端点可用
    assert client.post("/api/profile/rebuild").status_code == 200
