"""组装 Top-N 日报并渲染为 Markdown / HTML（牛皮纸风邮件）/ 微信短文。"""
from __future__ import annotations

import html
from datetime import datetime
from typing import List, Optional, Sequence

from app.models.paper import Digest, ScoredPaper, utcnow


def _fmt_date(dt: Optional[datetime]) -> str:
    return dt.strftime("%Y-%m-%d") if dt else ""


def _brief(sp: ScoredPaper) -> str:
    """优先 3~4 句概要，回退一句话 TL;DR。"""
    if not sp.summary:
        return ""
    return sp.summary.summary or sp.summary.tldr


class DigestBuilder:
    def build(self, scored: Sequence[ScoredPaper], date: str, top_n: int = 5) -> Digest:
        entries = tuple(scored[:top_n])
        return Digest(date=date, entries=entries, generated_at=utcnow())


# ----------------------------------------------------------------- Markdown
def render_markdown(digest: Digest) -> str:
    lines = [f"# 📰 前沿论文情报 · {digest.date}", "", f"> 每日 Top {len(digest.entries)} · 综合排名", ""]
    for sp in digest.entries:
        lines.extend(_entry_markdown(sp))
    return "\n".join(lines).strip() + "\n"


def _entry_markdown(sp: ScoredPaper) -> List[str]:
    p, s = sp.paper, sp.summary
    lines = [f"## {sp.rank}. {p.title}", ""]
    lines.append(f"- 🔗 {p.url}")
    meta = f"- 来源：{'、'.join(p.sources or (p.source,))} ｜ 综合分：{sp.score.composite:.3f}"
    if s and s.tags:
        meta += f" ｜ 标签：{'、'.join(s.tags)}"
    lines.append(meta)
    if p.published_at:
        lines.append(f"- 发表时间：{_fmt_date(p.published_at)}")
    brief = _brief(sp)
    if brief:
        lines.append(f"- **概要**：{brief}")
    if sp.impact:
        imp = sp.impact
        if imp.relevance_reason:
            lines.append(f"- **对我的影响**：{imp.relevance_reason}")
        if imp.takeaways:
            lines.append(f"  - 可借鉴：{'；'.join(imp.takeaways)}")
        if imp.action:
            lines.append(f"  - 建议：{imp.action}")
    lines.append("")
    return lines


# ----------------------------------------------------------------- 微信短文
def render_wechat(digest: Digest) -> str:
    """Server酱/企业微信 markdown：精简，每条标题+链接+一句影响。"""
    lines = [f"### 📰 前沿论文 Top{len(digest.entries)} · {digest.date}", ""]
    for sp in digest.entries:
        p = sp.paper
        impact = sp.impact.relevance_reason if sp.impact else ""
        lines.append(f"**{sp.rank}. [{p.title}]({p.url})**")
        if p.published_at:
            lines.append(f"🗓 {_fmt_date(p.published_at)}")
        brief = _brief(sp)
        if brief:
            lines.append(f"> {brief}")
        if impact:
            lines.append(f"💡 {impact}")
        lines.append("")
    return "\n".join(lines).strip()


# ----------------------------------------------------------------- HTML 邮件
def render_html(digest: Digest) -> str:
    """牛皮纸 / 电报纸风格的 HTML 邮件（内联 CSS，兼容邮件客户端）。"""
    entries_html = "\n".join(_entry_html(sp) for sp in digest.entries)
    return f"""\
<div style="background:#cbb994;padding:24px 0;font-family:Georgia,'Songti SC',serif;">
  <div style="max-width:680px;margin:0 auto;background:#f1e7cf;
       border:2px double #6b5a3e;border-radius:2px;padding:28px 34px;
       box-shadow:0 2px 8px rgba(60,45,20,.35);color:#3a2f1b;">
    <div style="text-align:center;border-bottom:2px double #6b5a3e;padding-bottom:14px;margin-bottom:18px;">
      <div style="font-size:13px;letter-spacing:3px;color:#7a6a48;">PAPER STATION · 前沿论文情报</div>
      <h1 style="font-size:26px;margin:8px 0 4px;letter-spacing:1px;">每日 Top {len(digest.entries)}</h1>
      <div style="font-size:13px;color:#7a6a48;">{digest.date}</div>
    </div>
    {entries_html}
    <div style="text-align:center;border-top:2px double #6b5a3e;padding-top:12px;margin-top:18px;
         font-size:12px;color:#7a6a48;">— 综合相关性 / 热度 / 权威 / 时效 / 新颖 排名 —</div>
  </div>
</div>"""


def _entry_html(sp: ScoredPaper) -> str:
    p, s = sp.paper, sp.summary
    esc = html.escape
    tags = "、".join(s.tags) if s and s.tags else ""
    brief = esc(_brief(sp))
    pub = _fmt_date(p.published_at)
    impact_block = ""
    if sp.impact and sp.impact.relevance_reason:
        imp = sp.impact
        takeaways = (
            f"<div style='margin-top:4px;'>可借鉴：{esc('；'.join(imp.takeaways))}</div>"
            if imp.takeaways
            else ""
        )
        action = (
            f"<div style='margin-top:2px;'>建议：{esc(imp.action)}</div>" if imp.action else ""
        )
        impact_block = f"""
      <div style="margin-top:8px;padding:8px 12px;background:#e7dabd;border-left:3px solid #8a7a52;
           font-size:14px;color:#4a3d22;">
        <strong>对我的影响：</strong>{esc(imp.relevance_reason)}{takeaways}{action}
      </div>"""
    return f"""
    <div style="margin-bottom:20px;padding-bottom:16px;border-bottom:1px dashed #9c8a63;">
      <div style="font-size:18px;font-weight:bold;line-height:1.4;">
        <span style="color:#8a3a2a;">{sp.rank}.</span>
        <a href="{esc(p.url)}" style="color:#3a2f1b;text-decoration:none;">{esc(p.title)}</a>
      </div>
      <div style="font-size:12px;color:#7a6a48;margin:4px 0;">
        来源：{esc('、'.join(p.sources or (p.source,)))} ｜ 综合分：{sp.score.composite:.3f}
        {('｜ 发表：' + pub) if pub else ''}
        {('｜ 标签：' + esc(tags)) if tags else ''}
      </div>
      {f'<div style="font-size:14px;margin-top:6px;line-height:1.7;">{brief}</div>' if brief else ''}
      {impact_block}
    </div>"""
