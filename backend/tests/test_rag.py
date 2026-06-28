import pytest

from app.analysis.llm.client import LLMClient
from app.embeddings.embedding_service import EmbeddingService
from app.models.paper import Paper
from app.persistence.store import Store
from app.rag.chat import ChatService
from app.rag.retriever import Retriever
from app.utils.config import Config

pytestmark = pytest.mark.unit


def _paper_with_text() -> Paper:
    body = (
        "Section 1 Introduction. We propose a retrieval augmented generation method. " * 20
        + "\n\n"
        + "Section 3 Results. Experiments show ninety percent accuracy on the benchmark. " * 20
    )
    return Paper(
        id="arxiv:2401.00001",
        source="arxiv",
        url="https://arxiv.org/abs/2401.00001",
        title="A RAG paper",
        abstract="abstract about retrieval augmented generation",
        full_text=body,
    )


@pytest.fixture
def cfg() -> Config:
    return Config(config_dict={"EMBEDDING_DIM": 128, "LLM_API_KEY": ""})


def test_retriever_chunks_and_ranks(cfg):
    store = Store("sqlite:///:memory:")
    try:
        paper = _paper_with_text()
        store.upsert_paper(paper)
        retriever = Retriever(store, EmbeddingService(cfg))
        chunks = retriever.retrieve(paper, "what accuracy did the experiments achieve?", k=3)
        assert chunks and len(chunks) <= 3
        assert store.count_chunks(paper.id) > 0  # 已落库，可复用
        # 命中应包含谈 accuracy 的片段
        assert any("accuracy" in c.text.lower() for c in chunks)
    finally:
        store.close()


def test_retriever_reuses_chunks(cfg):
    store = Store("sqlite:///:memory:")
    try:
        paper = _paper_with_text()
        store.upsert_paper(paper)
        retriever = Retriever(store, EmbeddingService(cfg))
        retriever.retrieve(paper, "q1", k=2)
        n1 = store.count_chunks(paper.id)
        retriever.retrieve(paper, "q2", k=2)
        assert store.count_chunks(paper.id) == n1  # 第二次不重复分块
    finally:
        store.close()


def test_chat_extractive_without_llm(cfg):
    store = Store("sqlite:///:memory:")
    try:
        paper = _paper_with_text()
        store.upsert_paper(paper)
        chat = ChatService(store, EmbeddingService(cfg), LLMClient(cfg))
        events = list(chat.answer(paper.id, "method?"))
        types = [e["type"] for e in events]
        assert types[0] == "sources"
        assert types[-1] == "done"
        assert any(e["type"] == "delta" and e["text"] for e in events)
    finally:
        store.close()


def test_chat_missing_paper(cfg):
    store = Store("sqlite:///:memory:")
    try:
        chat = ChatService(store, EmbeddingService(cfg), LLMClient(cfg))
        events = list(chat.answer("does-not-exist", "q"))
        assert events[0]["type"] == "error"
    finally:
        store.close()
