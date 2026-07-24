"use client";

import { useEffect, useLayoutEffect, useRef } from "react";
import { SendIcon } from "./icons";

const MAX_H = 136; // px

export function Composer({
  value,
  onChange,
  onSend,
  ready,
  sending,
}: {
  value: string;
  onChange: (v: string) => void;
  onSend: () => void;
  ready: boolean; // session is up → the box is usable
  sending: boolean; // an answer is streaming → send is held, but typing stays allowed
}) {
  const ref = useRef<HTMLTextAreaElement>(null);

  // auto-grow with content; collapse when cleared (value === "").
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    const h = Math.min(el.scrollHeight, MAX_H);
    el.style.height = `${h}px`;
    el.style.overflowY = el.scrollHeight > MAX_H ? "auto" : "hidden";
  }, [value]);

  // Focus the box when it becomes usable and again each time an answer finishes,
  // so the cursor is ready for the next question without a click.
  useEffect(() => {
    if (ready && !sending) ref.current?.focus();
  }, [ready, sending]);

  function submit() {
    if (value.trim() && ready && !sending) {
      onSend();
      // keep focus in the box (esp. after a button click) so the user can type straight on
      requestAnimationFrame(() => ref.current?.focus());
    }
  }

  function keyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  }

  const canSend = ready && !sending && !!value.trim();

  return (
    <div className="flex items-end gap-2 rounded-[14px] border border-line bg-surface p-2 pl-[0.9rem] shadow-sm2 transition-[border-color,box-shadow] focus-within:border-accent focus-within:shadow-[0_0_0_3px_var(--accent-tint)]">
      <textarea
        ref={ref}
        rows={1}
        value={value}
        disabled={!ready}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={keyDown}
        placeholder={sending ? "Type your next question…" : "Ask about Australian APRA prudential standards…"}
        aria-label="Ask a question"
        className="h-[2.1rem] max-h-[8.5rem] flex-1 resize-none bg-transparent py-[0.35rem] text-[0.98rem] leading-[1.5] text-ink outline-none placeholder:text-ink-faint disabled:opacity-60"
      />
      <button
        onClick={submit}
        disabled={!canSend}
        aria-label="Send"
        className="grid h-[38px] w-[38px] flex-none place-items-center rounded-[10px] bg-accent text-white shadow-sm2 transition-[background,transform] hover:bg-accent-ink active:scale-95 disabled:opacity-40 disabled:hover:bg-accent dark:text-[#06201f] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
      >
        <SendIcon className="h-[17px] w-[17px]" />
      </button>
    </div>
  );
}
