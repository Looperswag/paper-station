"use client";

import { useCallback, useEffect, useState } from "react";
import { DigestHeader } from "@/components/DigestHeader";
import { PaperList } from "@/components/PaperList";
import { Reader } from "@/components/Reader";
import { ChatPanel } from "@/components/ChatPanel";
import { ProfilePanel } from "@/components/ProfilePanel";
import { getLatestDigest, getPaperContent, getPaperDetail } from "@/lib/api";
import type { Digest, PaperContent, PaperDetail, PaperCard } from "@/lib/types";

export default function Home() {
  const [digest, setDigest] = useState<Digest | null>(null);
  const [papers, setPapers] = useState<PaperCard[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<PaperDetail | null>(null);
  const [content, setContent] = useState<PaperContent | null>(null);
  const [loadingReader, setLoadingReader] = useState(false);
  const [contentLoading, setContentLoading] = useState(false);
  const [lang, setLang] = useState<"zh" | "en">("zh");
  const [error, setError] = useState<string | null>(null);
  const [seedQuery, setSeedQuery] = useState("");
  const [seedNonce, setSeedNonce] = useState(0);
  const [profileOpen, setProfileOpen] = useState(false);

  // 初次加载：日报 + 榜单，并自动选中第一篇
  useEffect(() => {
    (async () => {
      try {
        const d = await getLatestDigest();
        setDigest(d);
        setPapers(d.entries); // 每日只取 Top5（与推送一致）
        setSelectedId(d.entries[0]?.id ?? null);
      } catch (e) {
        setError(String(e));
      }
    })();
  }, []);

  // 选中变化：拉详情
  useEffect(() => {
    if (!selectedId) return;
    let alive = true;
    setLoadingReader(true);
    setDetail(null);
    getPaperDetail(selectedId)
      .then((d) => alive && setDetail(d))
      .catch((e) => alive && setError(String(e)))
      .finally(() => alive && setLoadingReader(false));
    return () => {
      alive = false;
    };
  }, [selectedId]);

  // 选中或语种变化：拉正文（zh 时后端懒翻译，可能较慢）
  useEffect(() => {
    if (!selectedId) {
      setContent(null);
      return;
    }
    let alive = true;
    setContentLoading(true);
    setContent(null);
    getPaperContent(selectedId, lang)
      .then((c) => alive && setContent(c))
      .catch((e) => alive && setError(String(e)))
      .finally(() => alive && setContentLoading(false));
    return () => {
      alive = false;
    };
  }, [selectedId, lang]);

  const onAskSelection = useCallback((text: string) => {
    setSeedQuery(text.slice(0, 200));
    setSeedNonce((n) => n + 1);
  }, []);

  const paperTitle = detail?.title ?? papers.find((p) => p.id === selectedId)?.title ?? "";

  return (
    <main className="h-screen p-2.5 md:p-4">
      <div className="sheet shadow-frame h-full flex flex-col overflow-hidden rounded-[2px]">
        <DigestHeader
          date={digest?.date ?? ""}
          count={digest?.entries.length ?? 0}
          onOpenProfile={() => setProfileOpen(true)}
        />

        {error && (
          <div className="px-8 py-2 text-[12px] text-stamp bg-stamp/10 border-y border-stamp/30">
            后端连接失败：{error}　请确认 FastAPI 已启动（backend: <code>uvicorn app.api.server:app --port 8077</code>），且已运行过 <code>run_once.py</code>。
          </div>
        )}

        <div className="flex-1 grid grid-cols-[24%_43%_33%] min-h-0 divide-x divide-sepia/25">
          <PaperList papers={papers} selectedId={selectedId} onSelect={setSelectedId} />
          <Reader
            detail={detail}
            content={content}
            loading={loadingReader}
            contentLoading={contentLoading}
            lang={lang}
            onLangChange={setLang}
            onAskSelection={onAskSelection}
          />
          <ChatPanel
            paperId={selectedId}
            paperTitle={paperTitle}
            seedQuery={seedQuery}
            seedNonce={seedNonce}
          />
        </div>
      </div>

      <ProfilePanel open={profileOpen} onClose={() => setProfileOpen(false)} />
    </main>
  );
}
