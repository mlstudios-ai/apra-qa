// Client for the same-origin /api/* backend (CloudFront routes it to the Lambda).
//
// Two edge realities baked in (both found live at Steps 10–11):
//  - POST bodies through CloudFront OAC must send x-amz-content-sha256 (Lambda rejects
//    unsigned payloads on an OAC origin).
//  - The JWT rides X-Auth-Token, not Authorization — OAC overwrites Authorization with
//    its own SigV4 signature toward the Function URL.

import type { ApiError, ChatDone, Session, SourceDoc } from "./types";

async function sha256Hex(body: string): Promise<string> {
  const bytes = new TextEncoder().encode(body);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

async function apiError(res: Response): Promise<ApiError> {
  let body: Partial<ApiError> = {};
  try {
    body = await res.json();
  } catch {
    /* non-JSON error */
  }
  return {
    status: res.status,
    error: body.error ?? "error",
    message: body.message ?? `Request failed (${res.status}).`,
  };
}

/** POST /api/session — auto-login. Returns the token, session id, and remaining quota. */
export async function openSession(): Promise<Session> {
  const body = "{}";
  const res = await fetch("/api/session", {
    method: "POST",
    headers: { "content-type": "application/json", "x-amz-content-sha256": await sha256Hex(body) },
    body,
  });
  if (!res.ok) throw await apiError(res);
  return res.json();
}

export interface ChatHandlers {
  onStatus?: (label: string) => void;
  onToken?: (text: string) => void;
  onDone?: (done: ChatDone) => void;
  onError?: (err: ApiError) => void;
  signal?: AbortSignal;
}

/** POST /api/chat — streams SSE. Drives the answer as tokens arrive, then a terminal done. */
export async function streamChat(
  message: string,
  opts: { threadId: string; token: string; sessionId: string } & ChatHandlers,
): Promise<void> {
  const body = JSON.stringify({ message, thread_id: opts.threadId });
  const headers: Record<string, string> = {
    "content-type": "application/json",
    "x-amz-content-sha256": await sha256Hex(body),
    "x-session-id": opts.sessionId,
  };
  if (opts.token) headers["x-auth-token"] = opts.token;

  const res = await fetch("/api/chat", { method: "POST", headers, body, signal: opts.signal });
  if (!res.ok || !res.body) {
    opts.onError?.(await apiError(res));
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let event = "message";

  const dispatch = (evt: string, data: string) => {
    if (!data) return;
    let parsed: unknown;
    try {
      parsed = JSON.parse(data);
    } catch {
      return;
    }
    if (evt === "status") opts.onStatus?.((parsed as { status: string }).status);
    else if (evt === "token") opts.onToken?.((parsed as { text: string }).text);
    else if (evt === "done") opts.onDone?.(parsed as ChatDone);
  };

  // SSE frame parser: blank line terminates an event; "event:"/"data:" lines.
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let idx: number;
    while ((idx = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, idx).replace(/\r$/, "");
      buffer = buffer.slice(idx + 1);
      if (line === "") {
        event = "message";
      } else if (line.startsWith("event:")) {
        event = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dispatch(event, line.slice(5).trim());
      }
    }
  }
}

/** GET /api/document/{docId} — the full source standard, with cited chunks marked. */
export async function getDocument(
  docId: string,
  citedIndexes: number[],
  token: string,
  sessionId: string,
): Promise<SourceDoc> {
  const headers: Record<string, string> = { "x-session-id": sessionId };
  if (token) headers["x-auth-token"] = token;
  const q = citedIndexes.length ? `?cited=${citedIndexes.join(",")}` : "";
  const res = await fetch(`/api/document/${encodeURIComponent(docId)}${q}`, { headers });
  if (!res.ok) throw await apiError(res);
  return res.json();
}
