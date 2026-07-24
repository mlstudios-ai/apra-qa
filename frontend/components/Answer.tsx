import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

// Renders the assistant's markdown answer. Styling lives in globals.css (.md …).
// A blinking caret shows while streaming.
export function Answer({ text, streaming }: { text: string; streaming?: boolean }) {
  return (
    <div className="md max-w-[65ch] text-[1rem] leading-[1.68] text-ink">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown>
      {streaming && (
        <span className="ml-px inline-block h-[1.05em] w-[0.5ch] animate-blink rounded-[1px] align-[-0.16em] bg-accent" />
      )}
    </div>
  );
}
