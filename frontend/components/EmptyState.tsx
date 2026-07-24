const EXAMPLES = [
  "What are the minimum capital ratios under APS 110?",
  "What does APS 210 require for liquidity?",
  "What is the capital conservation buffer?",
];

// Shown before the first question — a brief welcome plus example prompts that fill the
// composer (in-corpus questions that show off citations).
export function EmptyState({ onPick }: { onPick: (q: string) => void }) {
  return (
    <div className="mx-auto max-w-[38rem] px-2 pt-[12vh] text-center">
      <h1 className="text-[1.5rem] font-[660] tracking-[-0.02em] text-ink text-balance">
        Ask about Australian prudential standards
      </h1>
      <p className="mx-auto mt-3 max-w-[34ch] text-[0.95rem] leading-[1.6] text-ink-soft">
        Answers come only from the APRA standards, cited to the source clause — or a plain
        &ldquo;I don&rsquo;t know&rdquo; when the corpus doesn&rsquo;t cover it.
      </p>
      <div className="mt-7 flex flex-wrap justify-center gap-[0.45rem]">
        {EXAMPLES.map((q) => (
          <button
            key={q}
            onClick={() => onPick(q)}
            className="rounded-full border border-line bg-surface px-[0.72rem] py-[0.34rem] text-[0.8rem] text-ink-soft transition-colors hover:border-accent-line hover:bg-accent-tint hover:text-accent-ink"
          >
            {q}
          </button>
        ))}
      </div>
    </div>
  );
}
