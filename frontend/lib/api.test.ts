import { describe, expect, it, vi } from "vitest";
import { streamChat } from "./api";

function sseResponse(frames: string): Response {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      // split into arbitrary chunks to exercise the buffer across reads
      const bytes = new TextEncoder().encode(frames);
      const mid = Math.floor(bytes.length / 2);
      controller.enqueue(bytes.slice(0, mid));
      controller.enqueue(bytes.slice(mid));
      controller.close();
    },
  });
  return new Response(body, { status: 200 });
}

describe("streamChat SSE parsing", () => {
  it("dispatches status → tokens → done in order", async () => {
    const frames =
      "event: status\ndata: {\"stage\":\"start\",\"status\":\"Thinking…\"}\n\n" +
      "event: token\ndata: {\"text\":\"Under \"}\n\n" +
      "event: token\ndata: {\"text\":\"APS 110\"}\n\n" +
      'event: done\ndata: {"path":"answered","answer":"Under APS 110","citations":[],"correlation_id":"c1","quota_remaining":49}\n\n';

    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(sseResponse(frames)));

    const statuses: string[] = [];
    const tokens: string[] = [];
    let donePath = "";
    let quota = -1;

    await streamChat("q", {
      threadId: "t",
      token: "jwt",
      sessionId: "s",
      onStatus: (l) => statuses.push(l),
      onToken: (t) => tokens.push(t),
      onDone: (d) => {
        donePath = d.path ?? "";
        quota = d.quota_remaining ?? -1;
      },
    });

    expect(statuses).toEqual(["Thinking…"]);
    expect(tokens.join("")).toBe("Under APS 110");
    expect(donePath).toBe("answered");
    expect(quota).toBe(49);
  });

  it("surfaces an API error instead of streaming", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ error: "quota_exhausted", message: "used up" }), { status: 429 }),
      ),
    );
    let err = "";
    await streamChat("q", {
      threadId: "t",
      token: "",
      sessionId: "s",
      onError: (e) => (err = e.message),
    });
    expect(err).toBe("used up");
  });
});
