"use client";

import { useEffect, useRef, useState } from "react";
import { streamChat, type ChatTurn } from "@/lib/api";
import type { ChatSource } from "@/lib/types";

interface Msg {
  role: "user" | "assistant";
  content: string;
  sources?: ChatSource[];
  streaming?: boolean;
}

export function ChatPanel({
  paperId,
  paperTitle,
  seedQuery,
  seedNonce,
}: {
  paperId: string | null;
  paperTitle: string;
  seedQuery: string;
  seedNonce: number;
}) {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // 切换论文：清空对话上下文
  useEffect(() => {
    setMessages([]);
  }, [paperId]);

  // 「选中追问」：把选区文本灌入输入框
  useEffect(() => {
    if (seedNonce > 0 && seedQuery) {
      setInput((prev) => (prev ? prev + "\n" : "") + `关于「${seedQuery}」，`);
      inputRef.current?.focus();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seedNonce]);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight });
  }, [messages]);

  async function send() {
    const q = input.trim();
    if (!q || busy || !paperId) return;
    setInput("");
    const history: ChatTurn[] = messages
      .filter((m) => m.content && !m.streaming)
      .map((m) => ({ role: m.role, content: m.content }));
    setMessages((m) => [
      ...m,
      { role: "user", content: q },
      { role: "assistant", content: "", sources: [], streaming: true },
    ]);
    setBusy(true);
    try {
      for await (const ev of streamChat(paperId, q, history)) {
        if (ev.type === "sources") {
          setMessages((m) => updateLast(m, (a) => ({ ...a, sources: ev.sources })));
        } else if (ev.type === "delta") {
          setMessages((m) => updateLast(m, (a) => ({ ...a, content: a.content + ev.text })));
        } else if (ev.type === "error") {
          setMessages((m) => updateLast(m, (a) => ({ ...a, content: `⚠ ${ev.message}` })));
        }
      }
    } catch (err) {
      setMessages((m) => updateLast(m, (a) => ({ ...a, content: a.content + `\n⚠ ${String(err)}` })));
    } finally {
      setMessages((m) => updateLast(m, (a) => ({ ...a, streaming: false })));
      setBusy(false);
    }
  }

  return (
    <div className="h-full min-h-0 overflow-hidden flex flex-col bg-kraft-100/40">
      <div className="px-4 pt-4 pb-2 shrink-0">
        <div className="text-[10px] tracking-[0.25em] uppercase text-sepia/80">
          随文问询 · The Desk
        </div>
        <div className="double-rule mt-1.5" />
        <div className="mt-2 text-[11px] text-sepia truncate">
          {paperId ? <>就《{paperTitle}》答疑</> : "选取一则电讯后即可问询"}
        </div>
      </div>

      <div ref={listRef} className="flex-1 overflow-y-auto px-4 py-2 space-y-3 min-h-0">
        {messages.length === 0 && (
          <div className="text-[12px] text-sepia/70 leading-relaxed mt-4">
            可基于本文原文与摘要发起追问，例如：
            <ul className="mt-2 space-y-1">
              <li>· 这篇的核心方法和创新点是什么？</li>
              <li>· 它的实验结论可信吗，有什么局限？</li>
              <li>· 对我的研究方向有什么启发？</li>
            </ul>
            <div className="mt-3 text-sepia/60">提示：在中间原文里划选文字，可「就此提问」。</div>
          </div>
        )}
        {messages.map((m, i) => (
          <Bubble key={i} msg={m} />
        ))}
      </div>

      <div className="shrink-0 p-3 border-t border-sepia/30 bg-kraft-100/60">
        <div className="flex items-end gap-2">
          <textarea
            ref={inputRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send();
              }
            }}
            placeholder={paperId ? "输入问题，Enter 发送…" : "请先选取一则电讯"}
            disabled={!paperId || busy}
            rows={2}
            className="flex-1 resize-none bg-kraft-50 border border-sepia/40 px-2.5 py-1.5 text-[12.5px] text-ink placeholder:text-sepia/50 focus:outline-none focus:border-sepia disabled:opacity-50"
          />
          <button
            onClick={send}
            disabled={!paperId || busy || !input.trim()}
            className="shrink-0 px-3 py-2 text-[12px] bg-ink text-kraft-50 disabled:opacity-40 hover:bg-sepia transition-colors"
          >
            {busy ? "…" : "发送"}
          </button>
        </div>
      </div>
    </div>
  );
}

function Bubble({ msg }: { msg: Msg }) {
  const isUser = msg.role === "user";
  return (
    <div className={isUser ? "text-right" : "text-left"}>
      <div
        className={`inline-block max-w-[92%] text-left px-3 py-2 text-[12.5px] leading-relaxed whitespace-pre-wrap border ${
          isUser
            ? "bg-kraft-200 border-sepia/40 text-ink"
            : "bg-kraft-50 border-sepia/30 text-ink/90"
        }`}
      >
        {msg.content || (msg.streaming ? <span className="caret" /> : "")}
        {msg.streaming && msg.content && <span className="caret" />}
        {!isUser && msg.sources && msg.sources.length > 0 && (
          <div className="mt-2 pt-1.5 border-t border-sepia/20 flex flex-wrap gap-1">
            {msg.sources.map((s) => (
              <span
                key={s.seq}
                title={s.snippet}
                className="text-[10px] px-1.5 py-px bg-kraft-200/70 border border-sepia/30 text-sepia cursor-help"
              >
                [{s.seq}]
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function updateLast(messages: Msg[], fn: (m: Msg) => Msg): Msg[] {
  if (messages.length === 0) return messages;
  const copy = [...messages];
  copy[copy.length - 1] = fn(copy[copy.length - 1]);
  return copy;
}
