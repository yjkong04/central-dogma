import { describe, it, expect, vi, afterEach } from "vitest";
import { checkFile, createUpload, fetchUploadLimits, isSettled } from "./uploads";
import type { BatchStatus } from "./types";

const limits = { max_pdf_mb: 1, max_zip_mb: 2, max_pdfs_per_zip: 20 };
const file = (name: string, body: BlobPart = "%PDF-1.7") => new File([body], name);
const respond = (body: unknown, status = 200) =>
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(body), { status })));

afterEach(() => vi.unstubAllGlobals());

describe("checkFile", () => {
  it("accepts a PDF and a ZIP", async () => {
    expect(await checkFile(file("Paper.PDF"), limits)).toBeNull();
    expect(await checkFile(file("papers.zip", "PK"), limits)).toBeNull();
  });
  it("explains each problem", async () => {
    expect(await checkFile(file("notes.docx"), limits)).toMatch(/only PDF and ZIP/i);
    expect(await checkFile(file("a.pdf", ""), limits)).toMatch(/empty/i);
    expect(await checkFile(file("a.pdf", new Uint8Array(1024 * 1024 + 1)), limits)).toMatch(/1 MB limit/);
    expect(await checkFile(file("a.pdf", "hello"), limits)).toMatch(/isn't a valid PDF/);
  });
});

describe("fetchUploadLimits", () => {
  it("is null for a server without uploads, an older server, or no server", async () => {
    respond({ status: "ok", uploads: null });
    expect(await fetchUploadLimits()).toBeNull();
    respond({ status: "ok" });
    expect(await fetchUploadLimits()).toBeNull();
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("x"); }));
    expect(await fetchUploadLimits()).toBeNull();
  });
  it("returns the server's limits", async () => {
    respond({ status: "ok", uploads: limits });
    expect(await fetchUploadLimits()).toEqual(limits);
  });
});

describe("createUpload", () => {
  it("explains the daily limit", async () => {
    respond({ detail: "cap" }, 429);
    await expect(createUpload(file("a.pdf"))).rejects.toThrow(/daily upload limit/i);
  });
});

describe("isSettled", () => {
  const b = (o: Partial<BatchStatus>): BatchStatus => ({
    batch_id: "b", state: "running", total: 0, done: 0, failed: 0, error: null, papers: [], ...o,
  });
  it("waits for the total, then for every paper", () => {
    expect(isSettled(b({ state: "pending" }))).toBe(false);
    expect(isSettled(b({ total: 2, done: 1 }))).toBe(false);
    expect(isSettled(b({ total: 2, done: 1, failed: 1 }))).toBe(true);
    expect(isSettled(b({ state: "failed" }))).toBe(true);
  });
});
