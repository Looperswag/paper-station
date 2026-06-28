"use client";

import { useEffect, useState } from "react";
import { getProfile, rebuildProfile, updateInterests } from "@/lib/api";
import type { Profile } from "@/lib/types";

export function ProfilePanel({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [interests, setInterests] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");

  useEffect(() => {
    if (!open) return;
    setStatus("");
    getProfile()
      .then((p) => {
        setProfile(p);
        setInterests(p.interests);
      })
      .catch((e) => setStatus("加载失败：" + String(e)));
  }, [open]);

  if (!open) return null;

  async function save(rebuildOnly: boolean) {
    setBusy(true);
    setStatus(rebuildOnly ? "重建中…" : "保存并重建中…");
    try {
      const p = rebuildOnly ? await rebuildProfile() : await updateInterests(interests);
      setProfile(p);
      setInterests(p.interests);
      setStatus("已更新画像 ✓");
    } catch (e) {
      setStatus("操作失败：" + String(e));
    } finally {
      setBusy(false);
    }
  }

  const counts = profile?.feedback_counts ?? {};

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-ink/40"
      onClick={onClose}
    >
      <div
        className="sheet shadow-frame w-full max-w-2xl max-h-[88vh] flex flex-col overflow-hidden rounded-[2px]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-6 pt-4 pb-2 shrink-0">
          <div className="flex items-center justify-between">
            <div className="font-stamp text-xl text-ink tracking-[0.1em]">研究画像 · Profile</div>
            <button onClick={onClose} className="text-[12px] text-sepia hover:text-ink">
              ✕ 关闭
            </button>
          </div>
          <div className="double-rule mt-1.5" />
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-2 space-y-4 min-h-0">
          {profile && profile.keywords.length > 0 && (
            <div>
              <div className="text-[10px] tracking-[0.25em] uppercase text-sepia/80 mb-1.5">
                画像关键词
              </div>
              <div className="flex flex-wrap gap-1">
                {profile.keywords.slice(0, 18).map((k) => (
                  <span key={k} className="text-[10px] px-1.5 py-px border border-sepia/40 text-sepia">
                    {k}
                  </span>
                ))}
              </div>
            </div>
          )}

          {profile && (
            <div className="text-[11px] text-sepia">
              反馈累计：
              {Object.keys(counts).length === 0
                ? " 暂无"
                : Object.entries(counts)
                    .map(([k, v]) => ` ${k}×${v}`)
                    .join("　")}
              <span className="text-sepia/50">　·　向量 {profile.signature || "—"}</span>
            </div>
          )}

          <div>
            <div className="text-[10px] tracking-[0.25em] uppercase text-sepia/80 mb-1.5">
              显式兴趣（按空行分段，权重高于笔记）
            </div>
            <textarea
              value={interests}
              onChange={(e) => setInterests(e.target.value)}
              rows={12}
              placeholder="描述你的研究兴趣…保存后会立即重建画像。"
              className="w-full resize-y bg-kraft-50 border border-sepia/40 px-3 py-2 text-[12.5px] leading-relaxed text-ink placeholder:text-sepia/50 focus:outline-none focus:border-sepia font-zh"
            />
          </div>
        </div>

        <div className="shrink-0 px-6 py-3 border-t border-sepia/30 bg-kraft-100/60 flex items-center gap-2">
          <button
            onClick={() => save(false)}
            disabled={busy}
            className="px-3 py-1.5 text-[12px] bg-ink text-kraft-50 hover:bg-sepia transition-colors disabled:opacity-40"
          >
            保存并重建
          </button>
          <button
            onClick={() => save(true)}
            disabled={busy}
            className="px-3 py-1.5 text-[12px] border border-sepia/50 text-sepia hover:bg-kraft-200/60 disabled:opacity-40"
          >
            仅重建画像
          </button>
          <span className="text-[11px] text-sepia/70">{status}</span>
        </div>
      </div>
    </div>
  );
}
