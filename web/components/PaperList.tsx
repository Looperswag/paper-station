"use client";

import type { PaperCard } from "@/lib/types";
import { sourceLabel } from "@/lib/format";

export function PaperList({
  papers,
  selectedId,
  onSelect,
}: {
  papers: PaperCard[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  return (
    <aside className="binding-gutter h-full overflow-y-auto pl-9 pr-3 py-4">
      <div className="text-[10px] tracking-[0.25em] text-sepia/80 uppercase mb-3">
        今日榜单 · The Wire
      </div>
      <ol className="space-y-1.5">
        {papers.map((p) => {
          const active = selectedId === p.id;
          return (
            <li key={p.id}>
              <button
                onClick={() => onSelect(p.id)}
                className={`w-full text-left p-2.5 border transition-colors ${
                  active
                    ? "bg-kraft-200 border-sepia/50 shadow-sheet"
                    : "border-transparent hover:bg-kraft-100/70"
                }`}
              >
                <div className="flex gap-2.5">
                  <span className="font-stamp text-stamp text-xl leading-none w-5 text-right shrink-0">
                    {p.rank}
                  </span>
                  <div className="min-w-0">
                    <div className="text-[13px] leading-snug text-ink line-clamp-2">
                      {p.title}
                    </div>
                    <div className="mt-1 flex items-center gap-1.5 text-[10px] text-sepia/80">
                      <span className="px-1 py-px border border-sepia/40 uppercase tracking-wide">
                        {sourceLabel(p.source)}
                      </span>
                      <span>综合 {p.composite.toFixed(3)}</span>
                    </div>
                    {p.tldr && (
                      <div className="mt-1 text-[11px] leading-snug text-sepia line-clamp-2">
                        {p.tldr}
                      </div>
                    )}
                  </div>
                </div>
              </button>
            </li>
          );
        })}
        {papers.length === 0 && (
          <li className="text-[12px] text-sepia/70 px-2 py-6">
            暂无数据。请先在 backend 跑 <code>scripts/run_once.py</code> 生成日报。
          </li>
        )}
      </ol>
    </aside>
  );
}
