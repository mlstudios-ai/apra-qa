"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Header } from "@/components/Header";
import { Composer } from "@/components/Composer";
import { EmptyState } from "@/components/EmptyState";
import { Answer } from "@/components/Answer";
import { Sources } from "@/components/Sources";
import { SourcePanel } from "@/components/SourcePanel";
import { openSession, streamChat } from "@/lib/api";
import type { Citation, Session } from "@/lib/types";

interface UserTurn {
  role: "user";
  text: string;
}
interface BotTurn {
  role: "bot";
  status: string | null;
  answer: string;
  citations: Citation[];
  path: string | null;
  streaming: boolean;
  error: string | null;
}
type Turn = UserTurn | BotTurn;

const isRefusal = (t: BotTurn) => t.path === "refused" || t.path === "guardrail_blocked";

export default function Page() {
  const [session, setSession] = useState<Session | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [source, setSource] = useState<{ docId: string; cited: number[]; open: boolean }>({
    docId: "",
    cited: [],
    open: false,
  });

  const threadId = useRef<string>("");
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    threadId.current = crypto.randomUUID();
    openSession()
      .then(setSession)
      .catch((e) => setBootError(e?.message ?? "Couldn’t start a session."));
  }, []);

  // keep the conversation pinned to the newest content
  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  });

  const patchBot = useCallback((fn: (b: BotTurn) => BotTurn) => {
    setTurns((prev) => {
      const next = [...prev];
      for (let i = next.length - 1; i >= 0; i--) {
        if (next[i].role === "bot") {
          next[i] = fn(next[i] as BotTurn);
          break;
        }
      }
      return next;
    });
  }, []);

  const send = useCallback(
    async (raw: string) => {
      const message = raw.trim();
      if (!message || busy || !session) return;
      setInput("");
      setBusy(true);
      setTurns((prev) => [
        ...prev,
        { role: "user", text: message },
        { role: "bot", status: "Thinking…", answer: "", citations: [], path: null, streaming: true, error: null },
      ]);

      await streamChat(message, {
        threadId: threadId.current,
        token: session.token,
        sessionId: session.session_id,
        onStatus: (label) => patchBot((b) => ({ ...b, status: label })),
        onToken: (text) => patchBot((b) => ({ ...b, status: null, answer: b.answer + text })),
        onDone: (d) => {
          patchBot((b) => ({
            ...b,
            status: null,
            answer: d.answer,
            citations: d.citations,
            path: d.path,
            streaming: false,
          }));
          if (d.quota_remaining !== null && d.quota_remaining !== undefined) {
            setSession((s) => (s ? { ...s, quota_remaining: d.quota_remaining as number } : s));
          }
        },
        onError: (err) => patchBot((b) => ({ ...b, status: null, streaming: false, error: err.message })),
      });
      setBusy(false);
    },
    [busy, session, patchBot],
  );

  const openSource = useCallback((c: Citation) => {
    const id = c.doc_id ?? c.standard_id;
    if (id) setSource({ docId: id, cited: c.chunk_indexes ?? [], open: true });
  }, []);

  return (
    <div className="shell">
      <div className="appcol">
        <Header quota={session?.quota_remaining ?? null} />

        <main ref={scrollRef} className="flex-1 overflow-y-auto scroll-smooth">
          <div className="mx-auto max-w-thread px-7 pb-5 pt-8">
            {turns.length === 0 && !bootError && <EmptyState onPick={setInput} />}
            {bootError && (
              <div className="mx-auto max-w-[34rem] pt-[12vh] text-center text-ink-soft">
                <p className="text-[0.95rem]">{bootError}</p>
                <p className="mt-2 text-[0.82rem] text-ink-faint">Reload to try again.</p>
              </div>
            )}

            {turns.map((t, i) =>
              t.role === "user" ? (
                <section key={i} className="animate-rise [&+section]:mt-[1.7rem]">
                  <div className="mb-[0.55rem] flex items-center gap-2 text-[0.82rem] font-bold uppercase tracking-[0.06em] text-ink">
                    <span className="h-[6px] w-[6px] rounded-full bg-current opacity-70" />
                    You
                  </div>
                  <div className="inline-block max-w-[42ch] rounded-[12px] border border-line-soft bg-surface-2 px-[0.9rem] py-[0.65rem] text-[1rem] leading-[1.5] text-ink">
                    {t.text}
                  </div>
                </section>
              ) : (
                <section key={i} className="animate-rise [&+section]:mt-[1.7rem]">
                  <div className="mb-[0.55rem] flex items-center gap-2 text-[0.82rem] font-bold uppercase tracking-[0.06em] text-accent">
                    <span className="h-[6px] w-[6px] rounded-full bg-current opacity-70" />
                    APRA-QA
                  </div>
                  {t.error ? (
                    <div className="border-l-2 border-line pl-4 text-ink">
                      <div className="text-[1rem] leading-[1.6]">{t.error}</div>
                    </div>
                  ) : t.status && !t.answer ? (
                    <div className="flex min-h-[1.4rem] items-center gap-[0.6rem] text-[0.9rem] text-ink-soft">
                      <span className="h-[7px] w-[7px] flex-none animate-pulse2 rounded-full bg-accent" />
                      {t.status}
                    </div>
                  ) : isRefusal(t) ? (
                    <div className="border-l-2 border-line pl-4">
                      <div className="text-[1rem] leading-[1.6] text-ink">{t.answer}</div>
                      <div className="mt-[0.4rem] text-[0.82rem] text-ink-faint">
                        Outside the answerable corpus — this service answers only from Australian prudential standards, and declines rather than guessing.
                      </div>
                    </div>
                  ) : (
                    <>
                      <Answer text={t.answer} streaming={t.streaming} />
                      {!t.streaming && <Sources citations={t.citations} onOpen={openSource} />}
                    </>
                  )}
                </section>
              ),
            )}
          </div>
        </main>

        <div className="border-t border-line bg-paper px-5 pb-[1.05rem] pt-[0.9rem]">
          <div className="mx-auto max-w-thread">
            <Composer value={input} onChange={setInput} onSend={() => send(input)} ready={!!session} sending={busy} />
            <div className="mt-[0.6rem] text-center text-[0.72rem] text-ink-faint">
              <b className="font-semibold text-ink-soft">Explains what standards say — not legal or compliance advice.</b>{" "}
              One demo session · 50 questions / 24h.
            </div>
          </div>
        </div>
      </div>

      <SourcePanel
        docId={source.docId || null}
        citedIndexes={source.cited}
        open={source.open}
        token={session?.token ?? ""}
        sessionId={session?.session_id ?? ""}
        onClose={() => setSource((s) => ({ ...s, open: false }))}
      />
      <div className={`backdrop${source.open ? " open" : ""}`} onClick={() => setSource((s) => ({ ...s, open: false }))} />
    </div>
  );
}
