import { ThemeToggle } from "./ThemeToggle";

export function Header({ quota }: { quota: number | null }) {
  const low = quota !== null && quota <= 5;
  return (
    <header className="sticky top-0 z-10 flex items-center justify-between gap-4 border-b border-line px-5 py-[0.85rem] backdrop-blur-md">
      <div className="flex min-w-0 items-baseline gap-[0.6rem]">
        <span className="text-[0.82rem] font-[640] uppercase tracking-[0.14em] text-ink">
          APRA<span className="text-accent">·</span>QA
        </span>
        <span className="hidden truncate text-[0.74rem] text-ink-faint sm:block">
          Grounded answers on Australian prudential standards
        </span>
      </div>
      <div className="flex items-center gap-[0.55rem]">
        {quota !== null && (
          <span
            title="Questions remaining in this session"
            className="inline-flex items-center gap-[0.45rem] rounded-full border border-line bg-surface py-[0.3rem] pl-[0.55rem] pr-[0.6rem] text-[0.74rem] text-ink-soft shadow-sm2"
          >
            <span
              className="h-[6px] w-[6px] rounded-full"
              style={{ background: low ? "var(--warn)" : "var(--accent)", boxShadow: `0 0 0 3px ${low ? "var(--warn-tint, transparent)" : "var(--accent-tint)"}` }}
            />
            <span className="font-mono text-[0.78rem] font-semibold tabular-nums" style={{ color: low ? "var(--warn)" : "var(--ink)" }}>
              {quota}
            </span>
            messages left
          </span>
        )}
        <ThemeToggle />
      </div>
    </header>
  );
}
