export function DigestHeader({
  date,
  count,
  onOpenProfile,
}: {
  date: string;
  count: number;
  onOpenProfile?: () => void;
}) {
  return (
    <header className="relative px-8 pt-3 pb-2 shrink-0">
      <div className="flex items-center justify-between text-[10px] tracking-[0.25em] text-sepia/80 uppercase">
        <span className="flex items-center gap-2">
          第 {date || "----"} 期
          {onOpenProfile && (
            <button
              onClick={onOpenProfile}
              className="tracking-normal px-1.5 py-px border border-sepia/40 text-sepia hover:bg-kraft-200/60 hover:text-ink transition-colors"
            >
              ⚙ 画像
            </button>
          )}
        </span>
        <span>每日甄选 · Daily Dispatch</span>
        <span>仅供个人 · Confidential</span>
      </div>

      <div className="double-rule my-1.5" />

      <div className="text-center">
        <h1 className="font-stamp text-3xl md:text-[2.4rem] leading-none tracking-[0.16em] typed text-ink">
          前沿论文情报站
        </h1>
        <div className="mt-1.5 flex items-center justify-center gap-2 text-[11px] tracking-[0.2em] text-sepia uppercase">
          <span>Paper Station</span>
          <span className="text-sepia/50">◆</span>
          <span>{date}</span>
          <span className="text-sepia/50">◆</span>
          <span>本期甄选 {count} 则</span>
        </div>
      </div>

      <div className="absolute right-7 top-6 stamp stamp-red font-stamp text-[11px] px-2.5 py-1">
        TOP {count}
      </div>

      <div className="double-rule mt-2" />
    </header>
  );
}
