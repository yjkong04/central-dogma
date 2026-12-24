import { describe, it, expect, vi, afterEach } from "vitest";
import { ask } from "./api";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllEnvs();
});

function mockFetch(body: unknown, ok = true, status = 200) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(body), { status: ok ? status : status }))
  );
}

describe("ask", () => {
  it("returns the parsed AskResponse on success", async () => {
    mockFetch({ answer: "hi", citations: [], status: "answered", backend: "demo", confidence: 0.5, sections_covered: 0 });
    const res = await ask({ question: "what is up" });
    expect(res.answer).toBe("hi");
    expect(res.status).toBe("answered");
  });
  it("throws the server error message on non-ok", async () => {
    mockFetch({ error: "couldn't reach the API" }, false, 502);
    await expect(ask({ question: "what is up" })).rejects.toThrow("couldn't reach the API");
  });
  it("shows the API's {detail} message", async () => {
    mockFetch({ detail: "question not allowed" }, false, 400);
    await expect(ask({ question: "what is up" })).rejects.toThrow("question not allowed");
  });
  it("asks the reader to retry while the service is starting", async () => {
    mockFetch({ detail: "vector store is warming up; please retry shortly" }, false, 503);
    await expect(ask({ question: "what is up" })).rejects.toThrow("isn't ready yet");
  });
  it("gives a readable message for a non-JSON error page", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("<html>", { status: 404 })));
    await expect(ask({ question: "what is up" })).rejects.toThrow("returned an error (404)");
  });
  it("gives a readable message when the service can't be reached", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    await expect(ask({ question: "what is up" })).rejects.toThrow("couldn't be reached");
  });
  it("posts to NEXT_PUBLIC_API_URL when set", async () => {
    const seen: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      seen.push(url);
      return new Response(JSON.stringify({ answer: "hi", citations: [], status: "answered", backend: "file", confidence: 0.5, sections_covered: 0 }), { status: 200 });
    }));
    vi.stubEnv("NEXT_PUBLIC_API_URL", "https://api.example.aws");
    await ask({ question: "hello there" });
    expect(seen[0]).toBe("https://api.example.aws/ask");
  });
});
