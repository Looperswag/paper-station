"""存储层：默认 SQLite，schema 预留 pgvector 升级所需的全部表。"""

from app.persistence.store import Store

__all__ = ["Store"]
