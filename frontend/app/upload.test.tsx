import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import Page from "./page";
import * as api from "@/lib/api";
import * as up from "@/lib/uploads";
import answered from "@/fixtures/answered_markers.json";
import refused from "@/fixtures/refused.json";
import type { AskResponse, BatchStatus } from "@/lib/types";

const limits = { max_pdf_mb: 20, max_zip_mb: 25, max_pdfs_per_zip: 20 };
const batch = (o: Partial<BatchStatus> = {}): BatchStatus => ({
  batch_id: "b1", state: "running", total: 1, done: 1, failed: 0, error: null,
  papers: [{ paper_id: "batch-b1-0", filename: "mine.pdf", state: "done", error: null }], ...o,
});

beforeEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
  vi.spyOn(up, "fetchUploadLimits").mockResolvedValue(limits);
  vi.spyOn(up, "createUpload").mockResolvedValue({ batchId: "b1", post: { url: "https://s3", fields: {} } });
  vi.spyOn(up, "sendFile").mockResolvedValue();
});

async function upload(name = "mine.pdf", body = "%PDF-1.7") {
  render(<Page />);
  fireEvent.click(await screen.findByRole("button", { name: "Upload papers" }));
  fireEvent.change(screen.getByLabelText("Choose papers to upload"), {
    target: { files: [new File([body], name)] },
  });
}

describe("Uploading a paper", () => {
  it("isn't offered where the server doesn't take uploads", async () => {
    vi.spyOn(up, "fetchUploadLimits").mockResolvedValue(null);
    render(<Page />);
    await waitFor(() => expect(up.fetchUploadLimits).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: /upload papers/i })).not.toBeInTheDocument();
  });
  it("limits questions to the uploaded paper until told otherwise", async () => {
    vi.spyOn(up, "fetchBatch").mockResolvedValue(batch());
    const ask = vi.spyOn(api, "ask").mockResolvedValue(answered as AskResponse);
    await upload();
    fireEvent.click(await screen.findByRole("button", { name: "Ask about this paper" }));
    fireEvent.change(screen.getByLabelText("Your question"), { target: { value: "what was measured" } });
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(ask).toHaveBeenLastCalledWith({ question: "what was measured", paper_id: "batch-b1-0" });
    await screen.findByRole("complementary", { name: "Sources" });
    fireEvent.click(screen.getByRole("button", { name: "Ask the whole collection instead" }));
    fireEvent.change(screen.getByLabelText("Your question"), { target: { value: "and elsewhere" } });
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(ask).toHaveBeenLastCalledWith({ question: "and elsewhere" });
  });
  it("words a refusal for the one paper", async () => {
    vi.spyOn(up, "fetchBatch").mockResolvedValue(batch());
    vi.spyOn(api, "ask").mockResolvedValue(refused as AskResponse);
    await upload();
    fireEvent.click(await screen.findByRole("button", { name: "Ask about this paper" }));
    fireEvent.change(screen.getByLabelText("Your question"), { target: { value: "what was measured" } });
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText("This paper doesn't support an answer")).toBeInTheDocument();
  });
  it("rejects a bad file without sending it", async () => {
    await upload("notes.docx");
    expect(await screen.findByRole("alert")).toHaveTextContent(/only PDF and ZIP/i);
    expect(up.createUpload).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Remove" }));
    expect(screen.queryByText("notes.docx")).not.toBeInTheDocument();
  });
  it("shows why the server rejected an archive", async () => {
    vi.spyOn(up, "fetchBatch").mockResolvedValue(
      batch({ state: "failed", error: "no PDF found in archive", total: 0, done: 0, papers: [] })
    );
    await upload("papers.zip", "PK");
    expect(await screen.findByRole("alert")).toHaveTextContent("no PDF found in archive");
  });
  it("reports each paper of a ZIP on its own", async () => {
    vi.spyOn(up, "fetchBatch").mockResolvedValue(
      batch({
        total: 2, done: 1, failed: 1,
        papers: [
          { paper_id: "batch-b1-0", filename: "good.pdf", state: "done", error: null },
          { paper_id: "batch-b1-1", filename: "bad.pdf", state: "failed", error: "OCR failed" },
        ],
      })
    );
    await upload("papers.zip", "PK");
    expect(await screen.findByText("1 of 2 papers ready")).toBeInTheDocument();
    expect(screen.getByText(/couldn't be read/i)).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Ask about this paper" })).toHaveLength(1);
  });
  it("finds the paper again after a reload", async () => {
    vi.spyOn(up, "fetchBatch").mockResolvedValue(batch());
    sessionStorage.setItem("central-dogma.uploads", JSON.stringify([{ batchId: "b1", filename: "mine.pdf" }]));
    render(<Page />);
    expect(await screen.findByRole("button", { name: "mine.pdf" })).toBeInTheDocument();
  });
});
