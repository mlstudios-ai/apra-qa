import type { Citation } from "@/lib/types";

// The "Sources" row under an answer — monospace chips that open the source document.
export function Sources({ citations, onOpen }: { citations: Citation[]; onOpen: (c: Citation) => void }) {
  if (citations.length === 0) return null;
  return (
    <div className="mt-[1.2rem]">
      <div className="mb-[0.55rem] text-[0.66rem] font-semibold uppercase tracking-[0.13em] text-ink-faint">
        Sources
      </div>
      <div className="flex flex-wrap gap-2">
        {citations.map((c, i) => (
          <button
            key={i}
            onClick={() => onOpen(c)}
            className="inline-flex items-baseline gap-2 rounded-lg border border-accent-line bg-accent-tint px-[0.7rem] py-[0.4rem] transition-transform hover:-translate-y-px hover:border-accent hover:shadow-sm2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          >
            <span className="whitespace-nowrap font-mono text-[0.78rem] font-semibold tracking-[-0.01em] text-accent-ink">
              {c.standard_id ?? c.label}
            </span>
            {c.title && <span className="hidden whitespace-nowrap text-[0.78rem] text-ink-soft sm:inline">{c.title}</span>}
          </button>
        ))}
      </div>
    </div>
  );
}
