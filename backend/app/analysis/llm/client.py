"""Provider 无关的 LLM 客户端，默认 DeepSeek V4 Pro（OpenAI 兼容接口）。

设计要点：
- 通过 openai SDK 指向 `LLM_BASE_URL`，切 GLM/OpenAI/Claude(兼容网关) 只改 .env；
- `available` 反映「是否真的可调用」（装了 SDK 且配了 key）。不可用时上层走降级，
  整条流水线仍能跑通，绝不因缺 key 而崩；
- `complete_json` 内置鲁棒 JSON 抽取 + 一次重试。
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterator, List, Optional

from app.utils.config import Config

logger = logging.getLogger(__name__)

Message = Dict[str, str]


@dataclass(frozen=True)
class LLMResult:
    """一次补全的结果。"""

    text: str
    model: str
    ok: bool = True


class LLMClient:
    """对话/补全客户端。线程安全（openai client 自身线程安全）。"""

    def __init__(self, config: Optional[Config] = None) -> None:
        self.config = config or Config.load()
        self.model: str = self.config.get("LLM_MODEL", "deepseek-chat")
        self.base_url: str = self.config.get("LLM_BASE_URL", "https://api.deepseek.com")
        self.timeout: int = self.config.get_int("LLM_TIMEOUT", 60)
        self.max_tokens: int = self.config.get_int("LLM_MAX_TOKENS", 1024)
        self.temperature: float = self.config.get_float("LLM_TEMPERATURE", 0.3)
        self._client = self._build_client()

    def _build_client(self) -> Optional[Any]:
        api_key = self.config.get("LLM_API_KEY", "")
        if not api_key:
            logger.warning("未配置 LLM_API_KEY：总结/影响分析将走抽取式降级。")
            return None
        try:
            from openai import OpenAI  # 延迟导入，未安装时不影响其它功能
        except ImportError:
            logger.warning("未安装 openai SDK：LLM 能力降级。`pip install openai` 可启用。")
            return None
        try:
            return OpenAI(api_key=api_key, base_url=self.base_url, timeout=self.timeout)
        except Exception as exc:  # pragma: no cover - 构造异常极少见
            logger.warning("构造 LLM 客户端失败：%s", exc)
            return None

    @property
    def available(self) -> bool:
        return self._client is not None

    # --------------------------------------------------------------- 基础补全
    def complete(
        self,
        messages: List[Message],
        *,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        json_mode: bool = False,
        model: Optional[str] = None,
    ) -> LLMResult:
        """同步补全。失败/不可用时返回 ok=False，不抛异常。"""
        if not self._client:
            return LLMResult(text="", model="unavailable", ok=False)
        use_model = model or self.model
        kwargs: Dict[str, Any] = {
            "model": use_model,
            "messages": messages,
            "max_tokens": max_tokens or self.max_tokens,
            "temperature": self.temperature if temperature is None else temperature,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            resp = self._client.chat.completions.create(**kwargs)
            text = (resp.choices[0].message.content or "").strip()
            return LLMResult(text=text, model=use_model, ok=True)
        except Exception as exc:
            logger.warning("LLM 调用失败：%s", exc)
            return LLMResult(text="", model=use_model, ok=False)

    def complete_json(
        self,
        system: str,
        user: str,
        *,
        max_tokens: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        """要求模型返回 JSON 对象，鲁棒解析；失败重试一次后返回 None。"""
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        for attempt in range(2):
            result = self.complete(messages, max_tokens=max_tokens, json_mode=True)
            if not result.ok:
                return None
            parsed = _extract_json(result.text)
            if parsed is not None:
                return parsed
            logger.info("LLM 返回非合法 JSON，重试中（%d/2）", attempt + 1)
            messages.append({"role": "assistant", "content": result.text})
            messages.append(
                {"role": "user", "content": "你的上一条不是合法 JSON。请只返回一个合法 JSON 对象，不要任何额外文字。"}
            )
        return None

    # ----------------------------------------------------------------- 流式（P2 chat 用）
    def stream(
        self, messages: List[Message], *, max_tokens: Optional[int] = None
    ) -> Iterator[str]:
        """流式补全，逐块 yield 文本。不可用时直接结束（无 yield）。"""
        if not self._client:
            return
        try:
            stream = self._client.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=max_tokens or self.max_tokens,
                temperature=self.temperature,
                stream=True,
            )
            for chunk in stream:
                delta = chunk.choices[0].delta.content if chunk.choices else None
                if delta:
                    yield delta
        except Exception as exc:
            logger.warning("LLM 流式调用失败：%s", exc)
            return


_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)


def _extract_json(text: str) -> Optional[Dict[str, Any]]:
    """从模型输出中鲁棒抽取 JSON 对象：先整体解析，再剥代码围栏，最后截取首个 {...}。"""
    if not text:
        return None
    candidates: List[str] = [text]
    fence = _FENCE_RE.search(text)
    if fence:
        candidates.append(fence.group(1))
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start : end + 1])
    for candidate in candidates:
        try:
            value = json.loads(candidate)
            if isinstance(value, dict):
                return value
        except (json.JSONDecodeError, TypeError):
            continue
    return None
