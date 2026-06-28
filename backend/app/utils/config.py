"""不可变配置管理：默认值 -> .env 文件 -> 环境变量（优先级递增）。

沿用 AI导购KO 项目的 frozen dataclass + 环境变量覆盖范式，并补充本项目所需键。
所有键都有默认值，缺省时对应能力走降级，保证最小安装可跑通。
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

# 默认配置。环境变量同名键会覆盖（布尔/数值/JSON 自动解析）。
_DEFAULTS: Dict[str, Any] = {
    # ---- LLM（DeepSeek V4 Pro，OpenAI 兼容；v4 系列为推理模型，需较大 max_tokens） ----
    "LLM_PROVIDER": "deepseek",
    "LLM_BASE_URL": "https://api.deepseek.com",
    "LLM_API_KEY": "",
    "LLM_MODEL": "deepseek-v4-pro",
    "LLM_TIMEOUT": 120,
    "LLM_MAX_TOKENS": 4096,
    "LLM_TEMPERATURE": 0.3,
    # 翻译用更快/更省的 flash 模型；超长正文按此上限截断
    "LLM_TRANSLATE_MODEL": "deepseek-v4-flash",
    "LLM_TRANSLATE_MAX_CHARS": 16000,
    # ---- Embedding（BGE-M3 本地，缺失则降级 hashing 伪向量） ----
    "EMBEDDING_MODEL": "BAAI/bge-m3",
    "EMBEDDING_DIM": 1024,
    "EMBEDDING_FORCE_FALLBACK": False,  # 强制走 hashing 兜底（测试/低资源；不加载 2GB 模型）
    # ---- 存储 ----
    "DB_URL": "sqlite:///data/runtime/paper_station.db",
    # ---- 采集 ----
    "ARXIV_CATEGORIES": "cs.AI,cs.CL,cs.LG,cs.CV,cs.RO,stat.ML",
    "COLLECT_LOOKBACK_HOURS": 48,
    "COLLECT_MAX_PER_SOURCE": 80,
    "GITHUB_TOKEN": "",
    "ENABLE_X": False,
    "ENABLE_FACEBOOK": False,
    "HTTP_TIMEOUT": 30,
    "HTTP_MAX_RETRIES": 3,
    # ---- 排名权重 ----
    "RANK_W_RELEVANCE": 0.35,
    "RANK_W_ENGAGEMENT": 0.20,
    "RANK_W_AUTHORITY": 0.15,
    "RANK_W_RECENCY": 0.15,
    "RANK_W_NOVELTY": 0.15,
    "DIGEST_TOP_N": 5,
    "RANK_RECENCY_HALFLIFE_HOURS": 36.0,
    "RANK_LLM_RELEVANCE_BLEND": 0.6,  # 相关性 = (1-β)*余弦 + β*LLM自评；0 则关闭两段式重排
    # ---- 分析 ----
    "ANALYZE_SHORTLIST_SIZE": 12,  # 仅对前 N 篇候选跑 LLM 总结/影响，控成本（给两段式重排留提拔空间）
    # ---- 推送：邮件 ----
    "SMTP_HOST": "",
    "SMTP_PORT": 465,
    "SMTP_USE_SSL": True,
    "SMTP_USER": "",
    "SMTP_PASSWORD": "",
    "EMAIL_FROM": "",
    "EMAIL_TO": "",
    # ---- 推送：微信 ----
    "SERVERCHAN_KEY": "",
    "WECOM_WEBHOOK": "",
    # ---- 本地归档：每日 digest 另存一份 Markdown（含链接）到此文件夹；空则用 <repo>/digests ----
    "DIGEST_OUTPUT_DIR": "",
    # ---- 调度 ----
    "SCHEDULE_TIMEZONE": "Asia/Shanghai",
    "DIGEST_PUSH_HOUR": 22,
    "DIGEST_PUSH_MINUTE": 0,
    "COLLECT_HOURS": "9,15,21",
    "PROFILE_REBUILD_HOUR": 21,  # 每日画像重建（在 22:00 出报前，吸收当日反馈）
    "PROFILE_REBUILD_MINUTE": 30,
    "PROFILE_AUTO_REBUILD": True,  # run() 开头自动重建画像（让日报反映最新反馈）
    # ---- 画像 ----
    "PROFILE_NOTES_DIR": "",  # 留空则用 backend/profile/notes（手挑笔记，不再吞仓库根 *.md）
    "INTERESTS_FILE": "",  # 留空则用 backend/profile/interests.md（显式兴趣）
    "PROFILE_INTEREST_WEIGHT": 3.0,  # 显式兴趣相对笔记的权重（兴趣更能代表画像）
    "PROFILE_NOTE_HALFLIFE_DAYS": 120.0,  # 笔记近期衰减半衰期（天）
    "PROFILE_BEHAVIOR_WEIGHT": 0.3,  # 行为反馈质心在画像中的占比 α（0 则关闭反馈闭环）
    "PROFILE_FEEDBACK_HALFLIFE_DAYS": 30.0,  # 反馈事件近期衰减半衰期（天）
    # 反馈事件权重（已含符号；dismiss 为负，推开画像）
    "FEEDBACK_WEIGHTS": {"open": 0.5, "ask": 1.0, "annotate": 2.0, "like": 3.0, "dismiss": -3.0},
    # ---- 杂项 ----
    "LOG_LEVEL": "INFO",
    "DEBUG": False,
}


@dataclass(frozen=True)
class Config:
    """不可变配置容器。

    加载优先级（低 -> 高）：内置默认值 -> 传入字典 -> .env 文件 -> 环境变量。
    """

    _config: Dict[str, Any]

    def __init__(
        self,
        config_dict: Optional[Dict[str, Any]] = None,
        env_file: Optional[str] = None,
    ) -> None:
        config = dict(_DEFAULTS)
        if config_dict:
            config.update(config_dict)
        if env_file:
            config.update(_read_env_file(env_file))

        # 环境变量覆盖（最高优先级），按默认值类型做转换。
        for key in list(config.keys()):
            env_value = os.environ.get(key)
            if env_value is None:
                continue
            config[key] = _coerce(key, env_value)

        object.__setattr__(self, "_config", config)

    # -- 访问器 --
    def get(self, key: str, default: Any = None) -> Any:
        return self._config.get(key, default)

    def __getitem__(self, key: str) -> Any:
        return self._config[key]

    def to_dict(self) -> Dict[str, Any]:
        return dict(self._config)

    # -- 类型化便捷读取 --
    def get_int(self, key: str, default: int = 0) -> int:
        try:
            return int(self._config.get(key, default))
        except (TypeError, ValueError):
            return default

    def get_float(self, key: str, default: float = 0.0) -> float:
        try:
            return float(self._config.get(key, default))
        except (TypeError, ValueError):
            return default

    def get_bool(self, key: str, default: bool = False) -> bool:
        value = self._config.get(key, default)
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in ("true", "1", "yes", "on")

    def get_list(self, key: str, default: Optional[List[str]] = None) -> List[str]:
        """读取逗号分隔字符串或已是 list 的值，返回去空白后的列表。"""
        value = self._config.get(key)
        if value is None:
            return list(default or [])
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        return [part.strip() for part in str(value).split(",") if part.strip()]

    @classmethod
    def load(cls, env_file: Optional[str] = None) -> "Config":
        """便捷构造：自动尝试加载 backend/.env（若存在）。"""
        if env_file is None:
            candidate = os.path.join(os.getcwd(), ".env")
            env_file = candidate if os.path.exists(candidate) else None
        return cls(env_file=env_file)

    def __repr__(self) -> str:
        return f"Config(keys={len(self._config)})"


def _coerce(key: str, raw: str) -> Any:
    """按默认值类型把环境变量字符串转成合适类型；支持 JSON。"""
    default = _DEFAULTS.get(key)
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        pass
    if isinstance(default, bool):
        return raw.strip().lower() in ("true", "1", "yes", "on")
    if isinstance(default, int):
        try:
            return int(raw)
        except ValueError:
            return default
    if isinstance(default, float):
        try:
            return float(raw)
        except ValueError:
            return default
    return raw


def _read_env_file(filepath: str) -> Dict[str, str]:
    """极简 .env 解析：忽略注释与空行，去除引号。"""
    result: Dict[str, str] = {}
    try:
        with open(filepath, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                result[key.strip()] = value.strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    return result
