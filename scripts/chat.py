#!/usr/bin/env python3
"""Minimal terminal chat client for the APRA-QA API (SSE streaming). Stdlib only.

Usage:
  scripts/chat.py                              # local uvicorn (scripts/serve.sh)
  scripts/chat.py https://apra.example.com     # deployed endpoint through CloudFront

One conversation per run — a fresh thread_id is minted at startup, so follow-up
questions ("do those include the buffer?") resolve against earlier turns.
Ctrl-C or an empty line to exit.
"""

import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
import uuid

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080"
THREAD = f"cli-{uuid.uuid4().hex[:8]}"

DIM = "\033[2m"
BOLD = "\033[1m"
RESET = "\033[0m"


def open_session() -> tuple[str, str, int]:
    """POST /api/session — auto-login (§12). Returns (token, session_id, remaining)."""
    body = b"{}"
    req = urllib.request.Request(
        f"{BASE}/api/session",
        data=body,
        headers={
            "content-type": "application/json",
            "x-amz-content-sha256": hashlib.sha256(body).hexdigest(),
        },
        method="POST",
    )
    with urllib.request.urlopen(req) as resp:
        data = json.load(resp)
    return data["token"], data["session_id"], data["quota_remaining"]


def turn(message: str, token: str, session_id: str) -> None:
    body = json.dumps({"message": message, "thread_id": THREAD}).encode()
    headers = {
        "content-type": "application/json",
        # Required through CloudFront OAC: Lambda rejects unsigned POST payloads,
        # so the client sends the body hash for CloudFront's SigV4. Harmless locally.
        "x-amz-content-sha256": hashlib.sha256(body).hexdigest(),
        "x-session-id": session_id,
    }
    if token:
        # X-Auth-Token, not Authorization: CloudFront OAC replaces Authorization with
        # its own SigV4 signature on the way to the Function URL.
        headers["x-auth-token"] = token
    req = urllib.request.Request(
        f"{BASE}/api/chat",
        data=body,
        headers=headers,
        method="POST",
    )
    t0 = time.time()
    printed_tokens = False
    event = None
    status_shown = ""
    with urllib.request.urlopen(req) as resp:
        for raw in resp:
            line = raw.decode().rstrip("\n")
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])
                if event == "status":
                    # transient progress line, overwritten in place
                    status_shown = data["status"]
                    print(f"\r{DIM}{status_shown}{RESET}", end="", flush=True)
                elif event == "token":
                    if not printed_tokens and status_shown:
                        print("\r" + " " * len(status_shown) + "\r", end="")
                    printed_tokens = True
                    print(data["text"], end="", flush=True)
                elif event == "done":
                    if status_shown and not printed_tokens:
                        print("\r" + " " * len(status_shown) + "\r", end="")
                    if not printed_tokens:
                        print(data["answer"], end="")
                    elif data["path"] in ("refused", "guardrail_blocked"):
                        # streamed draft was overruled — show the authoritative answer
                        print(f"\n{BOLD}[{data['path']}]{RESET} {data['answer']}", end="")
                    print()
                    cites = ", ".join(c["label"] for c in data["citations"])
                    meta = f"path={data['path']}  {time.time() - t0:.1f}s"
                    if data.get("quota_remaining") is not None:
                        meta += f"  quota={data['quota_remaining']}"
                    if cites:
                        meta += f"\ncited: {cites}"
                    print(f"{DIM}{meta}{RESET}")


def main() -> None:
    try:
        token, session_id, remaining = open_session()
    except urllib.error.HTTPError as e:
        print(f"session unavailable: HTTP {e.code} — {e.read().decode()[:200]}")
        sys.exit(1)
    print(
        f"APRA-QA chat — {BASE}  (thread {THREAD}, {remaining} questions available)\n"
        "Empty line or Ctrl-C to quit.\n"
    )
    while True:
        try:
            q = input(f"{BOLD}you>{RESET} ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not q:
            break
        try:
            turn(q, token, session_id)
        except urllib.error.HTTPError as e:
            detail = e.read().decode()[:300]
            try:
                detail = json.loads(detail).get("message", detail)
            except ValueError:
                pass
            print(f"\n[{e.code}] {detail}")
        except Exception as e:  # noqa: BLE001 - CLI convenience
            print(f"\n[error] {e}")
        print()


if __name__ == "__main__":
    main()
