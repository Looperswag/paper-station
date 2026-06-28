"use client";

import { useEffect, useRef, useState } from "react";
import type { PaperContent, PaperDetail, Score } from "@/lib/types";
import { sendFeedback } from "@/lib/api";
import { formatDate, sourceLabel } from "@/lib/format";

export function Reader({
  detail,
  content,
  loading,
  contentLoading,
  lang,
  onLangChange,
  onAskSelection,
}: {
  detail: PaperDetail | null;
  content: PaperContent | null;
  loading: boolean;
  contentLoading: boolean;
  lang: "zh" | "en";
  onLangChange: (lang: "zh" | "en") => void;
  onAskSelection: (text: string) => void;
}) {
  const contentRef = useRef<HTMLDivElement>(null);
  const [sel, setSel] = useState<{ text: string; x: number; y: number } | null>(null);
  const [feedback, setFeedback] = useState<"like" | "dismiss" | null>(null);
  const [fbBusy, setFbBusy] = useState(false);

  // 切换论文：清空反馈态
  useEffect(() => {
    setFeedback(null);
  }, [detail?.id]);

  async function react(event: "like" | "dismiss") {
    if (!detail || fbBusy) return;
    setFbBusy(true);
    try {
      await sendFeedback(detail.id, event);
      setFeedback(event);
    } catch {
      // 反馈失败不打扰阅读
    } finally {
      setFbBusy(false);
    }
  }

  function handleMouseUp() {
    const s = window.getSelection();
    const text = s?.toString().trim() ?? "";
    if (text.length > 4 && s && s.rangeCount > 0 && contentRef.current?.contains(s.anchorNode)) {
      const rect = s.getRangeAt(0).getBoundingClientRect();
      setSel({ text, x: rect.left + rect.width / 2, y: rect.top - 6 });
    } else {
      setSel(null);
    }
  }

  if (loading) return <Centered>正在调取电讯……</Centered>;
  if (!detail) return <Centered>← 自左侧榜单选取一则电讯展开阅读</Centered>;

  const paras = (content?.content ?? "")
    .split(/\n+/)
    .map((p) => p.trim())
    .filter(Boolean);
  const textLabel = content?.is_full_text ? "原文" : "摘要";

  return (
    <section className="h-full overflow-y-auto px-7 py-5 relative" onMouseUp={handleMouseUp}>
      <div className="flex items-center gap-2 text-[10px] tracking-[0.2em] uppercase text-sepia/80">
        <span className="px-1.5 py-px border border-sepia/50">{sourceLabel(detail.source)}</span>
        {detail.published_at && <span>发表 {formatDate(detail.published_at)}</span>}
      </div>
      <h2 className="mt-2 font-stamp text-2xl leading-tight text-ink typed">{detail.title}</h2>
      {detail.authors.length > 0 && (
        <div className="mt-1.5 text-[12px] text-sepia">{detail.authors.slice(0, 10).join(" · ")}</div>
      )}
      <div className="mt-2 flex flex-wrap items-center gap-3 text-[11px]">
        <a href={detail.url} target="_blank" rel="noreferrer" className="underline decoration-dotted text-sepia hover:text-ink">
          原文链接 ↗
        </a>
        {detail.pdf_url && (
          <a href={detail.pdf_url} target="_blank" rel="noreferrer" className="underline decoration-dotted text-sepia hover:text-ink">
            PDF ↗
          </a>
        )}
      </div>

      <div className="mt-2.5 flex items-center gap-2">
        <button
          onClick={() => react("like")}
          disabled={fbBusy}
          className={
            "px-2.5 py-1 text-[11px] border transition-colors disabled:opacity-50 " +
            (feedback === "like"
              ? "bg-ink text-kraft-50 border-ink"
              : "border-sepia/50 text-sepia hover:bg-kraft-200/60")
          }
        >
          ♥ {feedback === "like" ? "已喜欢" : "喜欢"}
        </button>
        <button
          onClick={() => react("dismiss")}
          disabled={fbBusy}
          className={
            "px-2.5 py-1 text-[11px] border transition-colors disabled:opacity-50 " +
            (feedback === "dismiss"
              ? "bg-stamp text-kraft-50 border-stamp"
              : "border-sepia/50 text-sepia hover:bg-kraft-200/60")
          }
        >
          ✕ {feedback === "dismiss" ? "已忽略" : "不感兴趣"}
        </button>
        <span className="text-[10px] text-sepia/60">— 影响你的推荐画像</span>
      </div>

      {detail.score && <ScoreBars score={detail.score} />}

      {(detail.summary?.summary || detail.summary?.tldr) && (
        <Block title="电讯摘要 · Brief">
          <p className="text-[13.5px] leading-relaxed text-ink">
            {detail.summary.summary || detail.summary.tldr}
          </p>
          {detail.summary.contributions.length > 0 && (
            <ul className="mt-2 space-y-1 text-[12px] text-sepia">
              {detail.summary.contributions.map((c, i) => (
                <li key={i} className="pl-3.5 relative before:content-['▪'] before:absolute before:left-0 before:text-stamp">
                  {c}
                </li>
              ))}
            </ul>
          )}
          {(detail.summary.method || detail.summary.results || detail.summary.limitations) && (
            <dl className="mt-2.5 space-y-1 text-[12px]">
              {detail.summary.method && <Row k="方法" v={detail.summary.method} />}
              {detail.summary.results && <Row k="结果" v={detail.summary.results} />}
              {detail.summary.limitations && <Row k="局限" v={detail.summary.limitations} />}
            </dl>
          )}
          {detail.summary.tags.length > 0 && (
            <div className="mt-2.5 flex flex-wrap gap-1">
              {detail.summary.tags.map((t) => (
                <span key={t} className="text-[10px] px-1.5 py-px border border-sepia/40 text-sepia">
                  {t}
                </span>
              ))}
            </div>
          )}
        </Block>
      )}

      {detail.impact?.relevance_reason && (
        <Block title="对我的影响 · For You" stamped>
          <p className="text-[13px] leading-relaxed text-ink">{detail.impact.relevance_reason}</p>
          {detail.impact.takeaways.length > 0 && (
            <div className="mt-1.5 text-[12px] text-sepia">可借鉴：{detail.impact.takeaways.join("；")}</div>
          )}
          {detail.impact.action && (
            <div className="mt-1 text-[12px] text-sepia">建议：{detail.impact.action}</div>
          )}
        </Block>
      )}

      <Block
        title={`${textLabel}${lang === "zh" ? "（中译）" : ""} · Text`}
        action={
          <LangToggle lang={lang} onChange={onLangChange} translated={content?.translated} />
        }
      >
        {contentLoading ? (
          <div className="text-[12px] text-sepia/70 py-6">
            {lang === "zh" ? "正在翻译为中文……（首次较慢，之后会缓存）" : "正在调取原文……"}
            <span className="caret" />
          </div>
        ) : (
          <div ref={contentRef} className="text-[13.5px] leading-[1.9] text-ink/90 space-y-3 font-zh">
            {paras.length > 0 ? (
              paras.map((p, i) => <p key={i}>{p}</p>)
            ) : (
              <p className="text-sepia/70">暂无正文，可点上方「原文链接」查看。</p>
            )}
          </div>
        )}
      </Block>

      {sel && (
        <button
          onMouseDown={(e) => {
            e.preventDefault();
            onAskSelection(sel.text);
            setSel(null);
            window.getSelection()?.removeAllRanges();
          }}
          style={{ position: "fixed", left: sel.x, top: sel.y, transform: "translate(-50%, -100%)" }}
          className="z-50 px-2.5 py-1 text-[11px] bg-ink text-kraft-50 shadow-lg whitespace-nowrap"
        >
          ✎ 就此提问
        </button>
      )}
    </section>
  );
}

function Block({
  title,
  children,
  stamped,
  action,
}: {
  title: string;
  children: React.ReactNode;
  stamped?: boolean;
  action?: React.ReactNode;
}) {
  return (
    <div className="mt-5">
      <div className="flex items-center justify-between gap-2 mb-1.5">
        <div className="text-[10px] tracking-[0.25em] uppercase text-sepia/80">{title}</div>
        {action}
      </div>
      <div className="double-rule mb-2.5" />
      <div className={stamped ? "border-l-2 border-stamp/60 pl-3" : ""}>{children}</div>
    </div>
  );
}

function LangToggle({
  lang,
  onChange,
  translated,
}: {
  lang: "zh" | "en";
  onChange: (lang: "zh" | "en") => void;
  translated?: boolean;
}) {
  return (
    <div className="flex items-center gap-2 shrink-0">
      {lang === "zh" && translated === false && (
        <span className="text-[9px] text-sepia/60">未译·原文</span>
      )}
      <div className="flex text-[10px] border border-sepia/40">
        {(["zh", "en"] as const).map((l) => (
          <button
            key={l}
            onClick={() => onChange(l)}
            className={
              "px-2 py-0.5 transition-colors " +
              (lang === l ? "bg-ink text-kraft-50" : "text-sepia hover:bg-kraft-200/60")
            }
          >
            {l === "zh" ? "中文" : "原文"}
          </button>
        ))}
      </div>
    </div>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex gap-2">
      <dt className="shrink-0 text-stamp/90 w-8">{k}</dt>
      <dd className="text-ink/85">{v}</dd>
    </div>
  );
}

function ScoreBars({ score }: { score: Score }) {
  const dims: [string, number][] = [
    ["相关", score.relevance],
    ["热度", score.engagement],
    ["权威", score.authority],
    ["时效", score.recency],
    ["新颖", score.novelty],
  ];
  return (
    <div className="mt-3 flex items-center gap-3 flex-wrap">
      <span className="text-[10px] tracking-[0.2em] uppercase text-sepia/70">情报评级</span>
      {dims.map(([label, v]) => (
        <div key={label} className="flex items-center gap-1.5">
          <span className="text-[10px] text-sepia/80">{label}</span>
          <span className="inline-block w-14 h-1.5 bg-kraft-300/60 relative">
            <span
              className="absolute inset-y-0 left-0 bg-sepia"
              style={{ width: `${Math.round(Math.max(0, Math.min(1, v)) * 100)}%` }}
            />
          </span>
        </div>
      ))}
    </div>
  );
}

function Centered({ children }: { children: React.ReactNode }) {
  return (
    <div className="h-full flex items-center justify-center text-[13px] text-sepia/70 px-8 text-center">
      {children}
    </div>
  );
}
