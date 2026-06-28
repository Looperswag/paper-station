"""SQLite 表结构 DDL。

表名与字段刻意与未来的 Postgres+pgvector 后端对齐（向量在 SQLite 用 BLOB 存
float32，迁移到 pgvector 时改为 VECTOR 列即可）。所有表 IF NOT EXISTS，幂等。
"""

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

-- 规范化论文
CREATE TABLE IF NOT EXISTS papers (
    id           TEXT PRIMARY KEY,
    source       TEXT NOT NULL,
    url          TEXT NOT NULL,
    title        TEXT NOT NULL,
    abstract     TEXT DEFAULT '',
    authors      TEXT DEFAULT '[]',        -- JSON array
    affiliations TEXT DEFAULT '[]',        -- JSON array
    published_at TEXT,                      -- ISO8601 UTC
    pdf_url      TEXT,
    full_text    TEXT,
    full_text_zh TEXT,
    categories   TEXT DEFAULT '[]',        -- JSON array
    sources      TEXT DEFAULT '[]',        -- JSON array
    metrics      TEXT DEFAULT '{}',        -- JSON object
    extra        TEXT DEFAULT '{}',        -- JSON object
    collected_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_papers_published ON papers(published_at);
CREATE INDEX IF NOT EXISTS idx_papers_collected ON papers(collected_at);

-- 结构化总结（1:1）
CREATE TABLE IF NOT EXISTS summaries (
    paper_id      TEXT PRIMARY KEY REFERENCES papers(id) ON DELETE CASCADE,
    tldr          TEXT DEFAULT '',
    summary       TEXT DEFAULT '',
    contributions TEXT DEFAULT '[]',
    method        TEXT DEFAULT '',
    results       TEXT DEFAULT '',
    limitations   TEXT DEFAULT '',
    tags          TEXT DEFAULT '[]',
    model         TEXT DEFAULT '',
    created_at    TEXT NOT NULL
);

-- 个性化影响（1:1）
CREATE TABLE IF NOT EXISTS impacts (
    paper_id         TEXT PRIMARY KEY REFERENCES papers(id) ON DELETE CASCADE,
    relevance_reason TEXT DEFAULT '',
    takeaways        TEXT DEFAULT '[]',
    action           TEXT DEFAULT '',
    relevance_score  REAL DEFAULT 0,
    model            TEXT DEFAULT '',
    created_at       TEXT NOT NULL
);

-- 向量（1:1，BLOB=float32 bytes）
CREATE TABLE IF NOT EXISTS embeddings (
    paper_id   TEXT PRIMARY KEY REFERENCES papers(id) ON DELETE CASCADE,
    dim        INTEGER NOT NULL,
    vector     BLOB NOT NULL,
    model      TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

-- 正文分块（供 RAG / 全文向量化，P2+）
CREATE TABLE IF NOT EXISTS paper_chunks (
    id         TEXT PRIMARY KEY,
    paper_id   TEXT NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    seq        INTEGER NOT NULL,
    text       TEXT NOT NULL,
    dim        INTEGER,
    vector     BLOB
);
CREATE INDEX IF NOT EXISTS idx_chunks_paper ON paper_chunks(paper_id);

-- 每日评分（按 paper+date）
CREATE TABLE IF NOT EXISTS scores (
    paper_id   TEXT NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    date       TEXT NOT NULL,
    relevance  REAL DEFAULT 0,
    engagement REAL DEFAULT 0,
    authority  REAL DEFAULT 0,
    recency    REAL DEFAULT 0,
    novelty    REAL DEFAULT 0,
    composite  REAL DEFAULT 0,
    rank       INTEGER DEFAULT 0,
    created_at TEXT NOT NULL,
    PRIMARY KEY (paper_id, date)
);
CREATE INDEX IF NOT EXISTS idx_scores_date ON scores(date, composite DESC);

-- 每日日报
CREATE TABLE IF NOT EXISTS digests (
    date            TEXT PRIMARY KEY,
    paper_ids       TEXT DEFAULT '[]',   -- JSON array，按名次排序
    generated_at    TEXT NOT NULL,
    channels_pushed TEXT DEFAULT '[]'
);

-- 批注（P3；anchor/geometry 为 JSON）
CREATE TABLE IF NOT EXISTS annotations (
    id         TEXT PRIMARY KEY,
    paper_id   TEXT NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    type       TEXT NOT NULL,            -- highlight / note / pen / box
    anchor     TEXT DEFAULT '{}',
    geometry   TEXT DEFAULT '{}',
    color      TEXT DEFAULT '',
    comment    TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_annotations_paper ON annotations(paper_id);

-- 对话（P2）
CREATE TABLE IF NOT EXISTS chat_sessions (
    id         TEXT PRIMARY KEY,
    paper_id   TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_messages (
    id         TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
    role       TEXT NOT NULL,
    content    TEXT NOT NULL,
    citations  TEXT DEFAULT '[]',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON chat_messages(session_id);

-- 用户画像（单例 id='default'）
CREATE TABLE IF NOT EXISTS user_profile (
    id         TEXT PRIMARY KEY,
    keywords   TEXT DEFAULT '[]',
    dim        INTEGER,
    centroid   BLOB,
    config     TEXT DEFAULT '{}',
    updated_at TEXT NOT NULL
);

-- 反馈事件（喂排名学习，P5）
CREATE TABLE IF NOT EXISTS feedback_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    paper_id   TEXT REFERENCES papers(id) ON DELETE CASCADE,
    event      TEXT NOT NULL,            -- open / annotate / ask / like / dismiss
    weight     REAL DEFAULT 1.0,         -- 已含符号（dismiss 为负）
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_feedback_paper ON feedback_events(paper_id);

-- 采集器增量状态
CREATE TABLE IF NOT EXISTS collector_state (
    source      TEXT PRIMARY KEY,
    last_run_at TEXT,
    note        TEXT DEFAULT ''
);
"""
