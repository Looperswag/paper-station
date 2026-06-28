"""SQLite 存储层。

单用户规模下：单连接 + RLock 守护 + WAL 模式，简单且线程安全（APScheduler 线程
与 FastAPI 协程共用）。向量用 BLOB（float32）存储，候选集小，检索用暴力余弦即可。
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from app.models.paper import (
    Impact,
    Paper,
    ScoreBreakdown,
    ScoredPaper,
    Summary,
    utcnow,
)
from app.persistence.schema import SCHEMA_SQL

logger = logging.getLogger(__name__)


def _sqlite_path(db_url: str) -> str:
    """从 `sqlite:///relative/x.db` 或 `sqlite:////abs/x.db` 解析出文件路径。"""
    if db_url.startswith("sqlite:///"):
        return db_url[len("sqlite:///") :]
    if db_url.startswith("sqlite://"):
        return db_url[len("sqlite://") :]
    return db_url


def _dt_to_str(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def _str_to_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _loads(value: Optional[str], fallback: Any) -> Any:
    if not value:
        return fallback
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return fallback


class Store:
    """论文情报站的持久化门面。"""

    def __init__(self, db_url: str = "sqlite:///data/runtime/paper_station.db") -> None:
        self.path = _sqlite_path(db_url)
        if self.path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        # 宽容解码：个别采集源的全文可能含非法 UTF-8 字节，严格解码会整行读取失败。
        self._conn.text_factory = lambda b: b.decode("utf-8", "replace")
        # 多进程并发（API + 离线脚本）时让写者等待而非立即报 database is locked。
        if self.path != ":memory:":
            self._conn.execute("PRAGMA busy_timeout=5000")
        self._init_schema()
        logger.info("Store 已初始化：%s", self.path)

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(SCHEMA_SQL)
            self._conn.commit()
            self._migrate()

    def _migrate(self) -> None:
        """对老库做幂等列补全（SQLite 支持 ALTER TABLE ADD COLUMN）。"""
        additions = {
            "summaries": [("summary", "TEXT DEFAULT ''")],
            "papers": [("full_text_zh", "TEXT")],
        }
        for table, columns in additions.items():
            existing = {
                row["name"] for row in self._conn.execute(f"PRAGMA table_info({table})")
            }
            for name, decl in columns:
                if name not in existing:
                    self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------------ papers
    def upsert_paper(self, paper: Paper) -> None:
        row = (
            paper.id,
            paper.source,
            paper.url,
            paper.title,
            paper.abstract,
            _dumps(list(paper.authors)),
            _dumps(list(paper.affiliations)),
            _dt_to_str(paper.published_at),
            paper.pdf_url,
            paper.full_text,
            _dumps(list(paper.categories)),
            _dumps(list(paper.sources)),
            _dumps(paper.metrics),
            _dumps(paper.extra),
            _dt_to_str(paper.collected_at),
        )
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO papers (id, source, url, title, abstract, authors,
                    affiliations, published_at, pdf_url, full_text, categories,
                    sources, metrics, extra, collected_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                    source=excluded.source, url=excluded.url, title=excluded.title,
                    abstract=excluded.abstract, authors=excluded.authors,
                    affiliations=excluded.affiliations,
                    published_at=excluded.published_at, pdf_url=excluded.pdf_url,
                    full_text=COALESCE(excluded.full_text, papers.full_text),
                    categories=excluded.categories, sources=excluded.sources,
                    metrics=excluded.metrics, extra=excluded.extra
                """,
                row,
            )
            self._conn.commit()

    def get_paper(self, paper_id: str) -> Optional[Paper]:
        with self._lock:
            cur = self._conn.execute("SELECT * FROM papers WHERE id=?", (paper_id,))
            row = cur.fetchone()
        return _row_to_paper(row) if row else None

    def get_papers_by_ids(self, ids: Sequence[str]) -> List[Paper]:
        if not ids:
            return []
        placeholders = ",".join("?" * len(ids))
        with self._lock:
            cur = self._conn.execute(
                f"SELECT * FROM papers WHERE id IN ({placeholders})", tuple(ids)
            )
            rows = cur.fetchall()
        by_id = {r["id"]: _row_to_paper(r) for r in rows}
        return [by_id[i] for i in ids if i in by_id]

    def get_papers_collected_since(self, since: datetime) -> List[Paper]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM papers WHERE collected_at >= ? ORDER BY collected_at DESC",
                (_dt_to_str(since),),
            )
            rows = cur.fetchall()
        return [_row_to_paper(r) for r in rows]

    def paper_exists(self, paper_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("SELECT 1 FROM papers WHERE id=?", (paper_id,))
            return cur.fetchone() is not None

    def get_full_text_zh(self, paper_id: str) -> Optional[str]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT full_text_zh FROM papers WHERE id=?", (paper_id,)
            )
            row = cur.fetchone()
        return row["full_text_zh"] if row else None

    def save_full_text_zh(self, paper_id: str, text: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE papers SET full_text_zh=? WHERE id=?", (text, paper_id)
            )
            self._conn.commit()

    # --------------------------------------------------------------- summaries
    def save_summary(self, paper_id: str, summary: Summary) -> None:
        with self._lock:
            self._conn.execute(
                """INSERT INTO summaries (paper_id, tldr, summary, contributions, method,
                       results, limitations, tags, model, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(paper_id) DO UPDATE SET
                       tldr=excluded.tldr, summary=excluded.summary,
                       contributions=excluded.contributions,
                       method=excluded.method, results=excluded.results,
                       limitations=excluded.limitations, tags=excluded.tags,
                       model=excluded.model""",
                (
                    paper_id,
                    summary.tldr,
                    summary.summary,
                    _dumps(list(summary.contributions)),
                    summary.method,
                    summary.results,
                    summary.limitations,
                    _dumps(list(summary.tags)),
                    summary.model,
                    _dt_to_str(utcnow()),
                ),
            )
            self._conn.commit()

    def get_summary(self, paper_id: str) -> Optional[Summary]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM summaries WHERE paper_id=?", (paper_id,)
            )
            row = cur.fetchone()
        if not row:
            return None
        keys = row.keys()
        return Summary(
            tldr=row["tldr"],
            summary=row["summary"] if "summary" in keys else "",
            contributions=tuple(_loads(row["contributions"], [])),
            method=row["method"],
            results=row["results"],
            limitations=row["limitations"],
            tags=tuple(_loads(row["tags"], [])),
            model=row["model"],
        )

    # ----------------------------------------------------------------- impacts
    def save_impact(self, paper_id: str, impact: Impact) -> None:
        with self._lock:
            self._conn.execute(
                """INSERT INTO impacts (paper_id, relevance_reason, takeaways, action,
                       relevance_score, model, created_at)
                   VALUES (?,?,?,?,?,?,?)
                   ON CONFLICT(paper_id) DO UPDATE SET
                       relevance_reason=excluded.relevance_reason,
                       takeaways=excluded.takeaways, action=excluded.action,
                       relevance_score=excluded.relevance_score, model=excluded.model""",
                (
                    paper_id,
                    impact.relevance_reason,
                    _dumps(list(impact.takeaways)),
                    impact.action,
                    impact.relevance_score,
                    impact.model,
                    _dt_to_str(utcnow()),
                ),
            )
            self._conn.commit()

    def get_impact(self, paper_id: str) -> Optional[Impact]:
        with self._lock:
            cur = self._conn.execute("SELECT * FROM impacts WHERE paper_id=?", (paper_id,))
            row = cur.fetchone()
        if not row:
            return None
        return Impact(
            relevance_reason=row["relevance_reason"],
            takeaways=tuple(_loads(row["takeaways"], [])),
            action=row["action"],
            relevance_score=row["relevance_score"],
            model=row["model"],
        )

    # -------------------------------------------------------------- embeddings
    def save_embedding(
        self, paper_id: str, vector: np.ndarray, model: str = ""
    ) -> None:
        vec = np.asarray(vector, dtype=np.float32)
        with self._lock:
            self._conn.execute(
                """INSERT INTO embeddings (paper_id, dim, vector, model, created_at)
                   VALUES (?,?,?,?,?)
                   ON CONFLICT(paper_id) DO UPDATE SET
                       dim=excluded.dim, vector=excluded.vector, model=excluded.model""",
                (paper_id, vec.shape[0], vec.tobytes(), model, _dt_to_str(utcnow())),
            )
            self._conn.commit()

    def get_embedding(self, paper_id: str) -> Optional[np.ndarray]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT dim, vector FROM embeddings WHERE paper_id=?", (paper_id,)
            )
            row = cur.fetchone()
        if not row:
            return None
        return np.frombuffer(row["vector"], dtype=np.float32).reshape(row["dim"])

    def get_embeddings(self, ids: Sequence[str]) -> Dict[str, np.ndarray]:
        if not ids:
            return {}
        placeholders = ",".join("?" * len(ids))
        with self._lock:
            cur = self._conn.execute(
                f"SELECT paper_id, dim, vector FROM embeddings WHERE paper_id IN ({placeholders})",
                tuple(ids),
            )
            rows = cur.fetchall()
        return {
            r["paper_id"]: np.frombuffer(r["vector"], dtype=np.float32).reshape(r["dim"])
            for r in rows
        }

    def clear_embeddings(self) -> int:
        """清空所有论文向量（重嵌入前用）。返回删除行数。"""
        with self._lock:
            cur = self._conn.execute("DELETE FROM embeddings")
            self._conn.commit()
            return cur.rowcount

    def clear_chunks(self) -> int:
        """清空所有分块向量（重嵌入前用）。返回删除行数。"""
        with self._lock:
            cur = self._conn.execute("DELETE FROM paper_chunks")
            self._conn.commit()
            return cur.rowcount

    def count_embeddings_by_model(self) -> Dict[str, int]:
        """按 model 签名统计向量数量（检测混用/失配）。"""
        with self._lock:
            rows = self._conn.execute(
                "SELECT COALESCE(model,'') AS model, COUNT(*) AS n "
                "FROM embeddings GROUP BY COALESCE(model,'')"
            ).fetchall()
        return {r["model"]: r["n"] for r in rows}

    def all_paper_ids(self) -> List[str]:
        """全部论文 id（重嵌入时遍历用）。"""
        with self._lock:
            rows = self._conn.execute("SELECT id FROM papers").fetchall()
        return [r["id"] for r in rows]

    # ------------------------------------------------------------------ chunks
    def count_chunks(self, paper_id: str) -> int:
        with self._lock:
            cur = self._conn.execute(
                "SELECT COUNT(*) AS n FROM paper_chunks WHERE paper_id=?", (paper_id,)
            )
            return int(cur.fetchone()["n"])

    def save_chunks(
        self, paper_id: str, chunks: Sequence[Tuple[int, str, Optional[np.ndarray]]]
    ) -> None:
        """覆盖式写入某论文的分块（seq, text, vector）。"""
        with self._lock:
            self._conn.execute("DELETE FROM paper_chunks WHERE paper_id=?", (paper_id,))
            for seq, text, vector in chunks:
                dim = int(vector.shape[0]) if vector is not None else None
                blob = (
                    np.asarray(vector, dtype=np.float32).tobytes()
                    if vector is not None
                    else None
                )
                self._conn.execute(
                    """INSERT INTO paper_chunks (id, paper_id, seq, text, dim, vector)
                       VALUES (?,?,?,?,?,?)""",
                    (f"{paper_id}#{seq}", paper_id, seq, text, dim, blob),
                )
            self._conn.commit()

    def get_chunks(self, paper_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT seq, text, dim, vector FROM paper_chunks WHERE paper_id=? ORDER BY seq",
                (paper_id,),
            )
            rows = cur.fetchall()
        result: List[Dict[str, Any]] = []
        for r in rows:
            vector = (
                np.frombuffer(r["vector"], dtype=np.float32).reshape(r["dim"])
                if r["vector"] and r["dim"]
                else None
            )
            result.append({"seq": r["seq"], "text": r["text"], "vector": vector})
        return result

    # ------------------------------------------------------------------ scores
    def save_scores(self, date: str, scored: Sequence[ScoredPaper]) -> None:
        created = _dt_to_str(utcnow())
        with self._lock:
            for sp in scored:
                s = sp.score
                self._conn.execute(
                    """INSERT INTO scores (paper_id, date, relevance, engagement,
                           authority, recency, novelty, composite, rank, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(paper_id, date) DO UPDATE SET
                           relevance=excluded.relevance, engagement=excluded.engagement,
                           authority=excluded.authority, recency=excluded.recency,
                           novelty=excluded.novelty, composite=excluded.composite,
                           rank=excluded.rank""",
                    (
                        sp.paper.id,
                        date,
                        s.relevance,
                        s.engagement,
                        s.authority,
                        s.recency,
                        s.novelty,
                        s.composite,
                        sp.rank,
                        created,
                    ),
                )
            self._conn.commit()

    def get_score(self, paper_id: str, date: str) -> Optional[ScoreBreakdown]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM scores WHERE paper_id=? AND date=?", (paper_id, date)
            )
            row = cur.fetchone()
        if not row:
            return None
        return _row_to_score(row)

    # ------------------------------------------------------------------ digest
    def save_digest(
        self, date: str, paper_ids: Sequence[str], channels: Sequence[str] = ()
    ) -> None:
        with self._lock:
            self._conn.execute(
                """INSERT INTO digests (date, paper_ids, generated_at, channels_pushed)
                   VALUES (?,?,?,?)
                   ON CONFLICT(date) DO UPDATE SET
                       paper_ids=excluded.paper_ids,
                       generated_at=excluded.generated_at,
                       channels_pushed=excluded.channels_pushed""",
                (date, _dumps(list(paper_ids)), _dt_to_str(utcnow()), _dumps(list(channels))),
            )
            self._conn.commit()

    def get_digest_scored(self, date: str) -> List[ScoredPaper]:
        """读取某日 digest，组装成带总结/影响/评分的 ScoredPaper 列表（按名次）。"""
        with self._lock:
            cur = self._conn.execute("SELECT paper_ids FROM digests WHERE date=?", (date,))
            row = cur.fetchone()
        if not row:
            return []
        ids = _loads(row["paper_ids"], [])
        result: List[ScoredPaper] = []
        for idx, pid in enumerate(ids, start=1):
            paper = self.get_paper(pid)
            if not paper:
                continue
            score = self.get_score(pid, date) or ScoreBreakdown()
            result.append(
                ScoredPaper(
                    paper=paper,
                    score=score,
                    summary=self.get_summary(pid),
                    impact=self.get_impact(pid),
                    rank=idx,
                )
            )
        return result

    def latest_digest_date(self) -> Optional[str]:
        with self._lock:
            cur = self._conn.execute("SELECT date FROM digests ORDER BY date DESC LIMIT 1")
            row = cur.fetchone()
        return row["date"] if row else None

    def get_ranked_for_date(self, date: str, limit: int = 50) -> List[ScoredPaper]:
        """读取某日全部已评分论文（按综合分倒序），组装成 ScoredPaper 列表。"""
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM scores WHERE date=? ORDER BY composite DESC LIMIT ?",
                (date, limit),
            )
            rows = cur.fetchall()
        result: List[ScoredPaper] = []
        for idx, row in enumerate(rows, start=1):
            paper = self.get_paper(row["paper_id"])
            if not paper:
                continue
            result.append(
                ScoredPaper(
                    paper=paper,
                    score=_row_to_score(row),
                    summary=self.get_summary(row["paper_id"]),
                    impact=self.get_impact(row["paper_id"]),
                    rank=row["rank"] or idx,
                )
            )
        return result

    def available_digest_dates(self, limit: int = 30) -> List[str]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT date FROM digests ORDER BY date DESC LIMIT ?", (limit,)
            )
            return [r["date"] for r in cur.fetchall()]

    # ------------------------------------------------------------- annotations
    def get_annotations(self, paper_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM annotations WHERE paper_id=? ORDER BY created_at", (paper_id,)
            )
            rows = cur.fetchall()
        return [_row_to_annotation(r) for r in rows]

    def get_annotation(self, ann_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            cur = self._conn.execute("SELECT * FROM annotations WHERE id=?", (ann_id,))
            row = cur.fetchone()
        return _row_to_annotation(row) if row else None

    def save_annotation(self, ann: Dict[str, Any]) -> None:
        now = _dt_to_str(utcnow())
        with self._lock:
            self._conn.execute(
                """INSERT INTO annotations (id, paper_id, type, anchor, geometry,
                       color, comment, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET
                       type=excluded.type, anchor=excluded.anchor,
                       geometry=excluded.geometry, color=excluded.color,
                       comment=excluded.comment, updated_at=excluded.updated_at""",
                (
                    ann["id"],
                    ann["paper_id"],
                    ann["type"],
                    _dumps(ann.get("anchor", {})),
                    _dumps(ann.get("geometry", {})),
                    ann.get("color", ""),
                    ann.get("comment", ""),
                    ann.get("created_at") or now,
                    now,
                ),
            )
            self._conn.commit()

    def delete_annotation(self, ann_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM annotations WHERE id=?", (ann_id,))
            self._conn.commit()
            return cur.rowcount > 0

    # --------------------------------------------------------- profile / state
    def get_profile(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM user_profile WHERE id='default'"
            )
            row = cur.fetchone()
        if not row:
            return None
        centroid = None
        if row["centroid"] and row["dim"]:
            centroid = np.frombuffer(row["centroid"], dtype=np.float32).reshape(row["dim"])
        return {
            "keywords": _loads(row["keywords"], []),
            "centroid": centroid,
            "config": _loads(row["config"], {}),
        }

    def save_profile(
        self,
        keywords: Sequence[str],
        centroid: Optional[np.ndarray],
        config: Optional[Dict[str, Any]] = None,
    ) -> None:
        dim = int(centroid.shape[0]) if centroid is not None else None
        blob = np.asarray(centroid, dtype=np.float32).tobytes() if centroid is not None else None
        with self._lock:
            self._conn.execute(
                """INSERT INTO user_profile (id, keywords, dim, centroid, config, updated_at)
                   VALUES ('default',?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET
                       keywords=excluded.keywords, dim=excluded.dim,
                       centroid=excluded.centroid, config=excluded.config,
                       updated_at=excluded.updated_at""",
                (_dumps(list(keywords)), dim, blob, _dumps(config or {}), _dt_to_str(utcnow())),
            )
            self._conn.commit()

    # ------------------------------------------------------------- feedback
    def save_feedback_event(
        self, paper_id: str, event: str, weight: float = 1.0
    ) -> None:
        """记录一次反馈事件。weight 已含符号（dismiss 传负值）。"""
        with self._lock:
            self._conn.execute(
                "INSERT INTO feedback_events (paper_id, event, weight, created_at) "
                "VALUES (?,?,?,?)",
                (paper_id, event, float(weight), _dt_to_str(utcnow())),
            )
            self._conn.commit()

    def get_feedback_aggregate(
        self, half_life_days: float, now: Optional[datetime] = None
    ) -> Dict[str, float]:
        """按论文聚合「有符号 × 近期衰减」的反馈分（喂画像行为质心）。"""
        now = now or utcnow()
        hl = max(1e-6, half_life_days)
        with self._lock:
            rows = self._conn.execute(
                "SELECT paper_id, weight, created_at FROM feedback_events"
            ).fetchall()
        agg: Dict[str, float] = {}
        for r in rows:
            created = _str_to_dt(r["created_at"])
            age_days = max(0.0, (now - created).total_seconds() / 86400.0) if created else 0.0
            agg[r["paper_id"]] = agg.get(r["paper_id"], 0.0) + float(r["weight"]) * (
                0.5 ** (age_days / hl)
            )
        return agg

    def recent_feedback_events(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT paper_id, event, weight, created_at FROM feedback_events "
                "ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_collector_state(self, source: str) -> Optional[datetime]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT last_run_at FROM collector_state WHERE source=?", (source,)
            )
            row = cur.fetchone()
        return _str_to_dt(row["last_run_at"]) if row else None

    def set_collector_state(self, source: str, last_run_at: datetime) -> None:
        with self._lock:
            self._conn.execute(
                """INSERT INTO collector_state (source, last_run_at)
                   VALUES (?,?)
                   ON CONFLICT(source) DO UPDATE SET last_run_at=excluded.last_run_at""",
                (source, _dt_to_str(last_run_at)),
            )
            self._conn.commit()

    def recent_digest_paper_ids(self, limit_days: int = 14) -> List[str]:
        """近 N 天已进过 digest 的论文 id（供新颖度去重）。"""
        with self._lock:
            cur = self._conn.execute(
                "SELECT paper_ids FROM digests ORDER BY date DESC LIMIT ?", (limit_days,)
            )
            rows = cur.fetchall()
        ids: List[str] = []
        for r in rows:
            ids.extend(_loads(r["paper_ids"], []))
        return ids


def _row_to_paper(row: sqlite3.Row) -> Paper:
    return Paper(
        id=row["id"],
        source=row["source"],
        url=row["url"],
        title=row["title"],
        abstract=row["abstract"] or "",
        authors=tuple(_loads(row["authors"], [])),
        affiliations=tuple(_loads(row["affiliations"], [])),
        published_at=_str_to_dt(row["published_at"]),
        pdf_url=row["pdf_url"],
        full_text=row["full_text"],
        categories=tuple(_loads(row["categories"], [])),
        sources=tuple(_loads(row["sources"], [])),
        metrics=_loads(row["metrics"], {}),
        extra=_loads(row["extra"], {}),
        collected_at=_str_to_dt(row["collected_at"]) or utcnow(),
    )


def _row_to_score(row: sqlite3.Row) -> ScoreBreakdown:
    return ScoreBreakdown(
        relevance=row["relevance"],
        engagement=row["engagement"],
        authority=row["authority"],
        recency=row["recency"],
        novelty=row["novelty"],
        composite=row["composite"],
    )


def _row_to_annotation(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "paper_id": row["paper_id"],
        "type": row["type"],
        "anchor": _loads(row["anchor"], {}),
        "geometry": _loads(row["geometry"], {}),
        "color": row["color"],
        "comment": row["comment"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
