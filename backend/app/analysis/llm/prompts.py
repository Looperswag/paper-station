"""中文提示词与消息构造。总结/影响均要求模型返回严格 JSON。"""
from __future__ import annotations

from typing import Optional

from app.models.paper import Paper, Summary

# 单篇喂给 LLM 的正文上限（控 token；超出截断）。
_MAX_BODY_CHARS = 6000


def _truncate(text: str, limit: int = _MAX_BODY_CHARS) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit] + "\n…(正文截断)"


# ----------------------------------------------------------------------- 总结
SUMMARY_SYSTEM = (
    "你是一位资深 AI 研究员，擅长把前沿论文与技术博客提炼为可快速消化的结构化要点。"
    "请基于给定材料输出客观、准确、无夸大的总结，不要编造材料中没有的信息。"
    "必须只返回一个 JSON 对象，字段如下：\n"
    '  "tldr": 一句话核心结论（中文，≤40字）,\n'
    '  "summary": 用 3~4 句话完整概括这篇工作的「研究问题·核心做法·关键结果/结论」'
    "（中文，100~200字，自然成段，便于不读原文也能把握全貌）,\n"
    '  "contributions": 核心贡献要点数组（中文，2~5条，每条≤40字）,\n'
    '  "method": 方法/做法简述（中文，≤120字）,\n'
    '  "results": 关键结果/数据（中文，≤120字；无则空字符串）,\n'
    '  "limitations": 局限或风险（中文，≤80字；无则空字符串）,\n'
    '  "tags": 主题标签数组（中文或英文术语，2~5个）\n'
    "不要输出 JSON 以外的任何文字。"
)


def build_summary_user(paper: Paper) -> str:
    body = paper.full_text or paper.abstract
    parts = [
        f"标题：{paper.title}",
        f"来源：{paper.source}",
    ]
    if paper.authors:
        parts.append("作者：" + ", ".join(paper.authors[:8]))
    parts.append("正文/摘要：\n" + _truncate(body))
    return "\n".join(parts)


# ----------------------------------------------------------------------- 影响
IMPACT_SYSTEM = (
    "你是用户的私人科研情报助理。给定【用户研究画像】和【一篇论文的要点】，"
    "请分析这篇论文对该用户的具体影响——为什么相关、能借鉴什么、建议采取什么行动。"
    "语气务实、个性化，避免空泛套话。必须只返回一个 JSON 对象，字段如下：\n"
    '  "relevance_reason": 为什么与该用户相关（中文，≤100字）,\n'
    '  "takeaways": 对该用户的可借鉴点数组（中文，1~3条，每条≤40字）,\n'
    '  "action": 给该用户的一句话行动建议（中文，≤50字）,\n'
    '  "relevance_score": 0~1 的相关性自评（数字）\n'
    "不要输出 JSON 以外的任何文字。"
)


def build_impact_user(
    profile_text: str, paper: Paper, summary: Optional[Summary]
) -> str:
    parts = [f"【用户研究画像】\n{profile_text.strip() or '（暂无明确画像，按通用 AI 从业者考虑）'}"]
    paper_lines = [f"标题：{paper.title}"]
    if summary and summary.tldr:
        paper_lines.append(f"一句话结论：{summary.tldr}")
    if summary and summary.contributions:
        paper_lines.append("核心贡献：" + "；".join(summary.contributions))
    paper_lines.append("摘要：" + _truncate(paper.abstract, 1500))
    parts.append("【论文要点】\n" + "\n".join(paper_lines))
    return "\n\n".join(parts)
