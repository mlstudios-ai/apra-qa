"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { getDocument } from "@/lib/api";
import type { SourceDoc } from "@/lib/types";
import { CloseIcon, ExternalIcon } from "./icons";

// Docked panel: reads the full source standard beside the chat, cited passages highlighted.
// Closing collapses the panel and the chat re-centers (handled by the flex layout).
export function SourcePanel({
  docId,
  citedIndexes,
  open,
  token,
  sessionId,
  onClose,
}: {
  docId: string | null;
  citedIndexes: number[];
  open: boolean;
  token: string;
  sessionId: string;
  onClose: () => void;
}) {
  const [doc, setDoc] = useState<SourceDoc | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bodyRef = useRef<HTMLDivElement>(null);
  const resizeRef = useRef<HTMLDivElement>(null);

  // fetch the document when a new one is opened
  useEffect(() => {
    if (!open || !docId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    setDoc(null);
    getDocument(docId, citedIndexes, token, sessionId)
      .then((d) => {
        if (cancelled) return;
        setDoc(d);
      })
      .catch(() => !cancelled && setError("Couldn’t load this source document."))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
    // citedIndexes identity changes per open; join to a stable dep
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, docId, citedIndexes.join(","), token, sessionId]);

  // after render, scroll to the first cited passage
  useEffect(() => {
    if (!doc || !bodyRef.current) return;
    const t = setTimeout(() => {
      const el = bodyRef.current?.querySelector<HTMLElement>(".docpassage.cited");
      if (el && bodyRef.current) {
        bodyRef.current.scrollTop = Math.max(0, el.offsetTop - bodyRef.current.clientHeight / 2 + el.offsetHeight / 2);
      }
    }, 360);
    return () => clearTimeout(t);
  }, [doc]);

  // Esc closes
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  // drag the left edge to resize
  const startResize = useCallback((e: React.PointerEvent) => {
    const handle = resizeRef.current;
    handle?.classList.add("drag");
    handle?.setPointerCapture(e.pointerId);
    const move = (ev: PointerEvent) => {
      const w = Math.min(760, Math.max(360, window.innerWidth - ev.clientX));
      document.documentElement.style.setProperty("--panelw", `${w}px`);
    };
    const up = () => {
      handle?.classList.remove("drag");
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  }, []);

  const citedCount = doc?.passages.filter((p) => p.cited).length ?? 0;

  return (
    <aside className={`drawer${open ? " open" : ""}`} aria-label="Source document">
      <div ref={resizeRef} className="resize" title="Drag to resize" onPointerDown={startResize} />
      <div className="drawer-inner">
        <div className="flex flex-none items-start gap-3 border-b border-line px-5 pb-[0.9rem] pt-[1.05rem]">
          <div className="min-w-0 flex-1">
            <div className="mb-[0.45rem] text-[0.63rem] font-bold uppercase tracking-[0.14em] text-ink-faint">
              Source · ingested corpus
            </div>
            <div className="flex flex-wrap items-baseline gap-[0.55rem]">
              <span className="font-mono text-[1rem] font-bold text-accent-ink">{doc?.standard_id ?? "…"}</span>
              {doc?.title && <span className="text-[1rem] font-[650] text-ink">{doc.title}</span>}
            </div>
          </div>
          <button
            onClick={onClose}
            aria-label="Close source"
            className="grid h-[33px] w-[33px] flex-none place-items-center rounded-[9px] border border-line bg-surface text-ink-soft shadow-sm2 transition-colors hover:border-ink-faint hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          >
            <CloseIcon className="h-4 w-4" />
          </button>
        </div>

        <div ref={bodyRef} className="relative overflow-y-auto px-[1.35rem] pb-10 pt-[1.05rem]">
          {loading && <div className="pt-6 text-[0.9rem] text-ink-faint">Loading source…</div>}
          {error && <div className="pt-6 text-[0.9rem] text-ink-soft">{error}</div>}
          {doc?.passages.map((p, i) => (
            <p key={i} className={`docpassage${p.cited ? " cited" : ""}`}>
              {p.text}
            </p>
          ))}
        </div>

        <div className="flex flex-none items-center justify-between gap-3 border-t border-line px-5 pb-4 pt-[0.8rem] text-[0.73rem] text-ink-faint">
          <span>{citedCount > 0 ? `${citedCount} cited passage${citedCount === 1 ? "" : "s"} highlighted` : "Full source document"}</span>
          {doc?.register_url && (
            <a href={doc.register_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 whitespace-nowrap font-semibold text-accent hover:underline">
              View on APRA <ExternalIcon className="h-[13px] w-[13px]" />
            </a>
          )}
        </div>
      </div>
    </aside>
  );
}
