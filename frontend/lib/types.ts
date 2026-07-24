// API contract with the backend (mirrors app/models/api.py).

export interface Session {
  token: string; // Cognito access token ("" when auth disabled, e.g. local dev)
  session_id: string;
  quota_remaining: number;
  expires_in: number;
}

export interface Citation {
  label: string; // e.g. "APS 110 (#3, #7)"
  standard_id: string | null;
  title: string | null;
  doc_id?: string | null;
  chunk_indexes?: number[]; // which chunks were cited (highlighted in the source panel)
}

export type Path = "answered" | "refused" | "guardrail_blocked" | "general" | string;

export interface ChatDone {
  path: Path | null;
  answer: string;
  citations: Citation[];
  correlation_id: string;
  quota_remaining: number | null;
}

// A source document, fetched on demand when a citation is opened.
export interface Passage {
  clause: string | null; // e.g. "paragraph 18", when available
  text: string;
  cited: boolean;
}
export interface SourceDoc {
  standard_id: string;
  title: string | null;
  doc_id: string;
  register_url: string | null; // Federal Register of Legislation link
  passages: Passage[];
}

export interface ApiError {
  error: string;
  message: string;
  status: number;
}
