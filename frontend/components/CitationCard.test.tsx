import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { CitationCard } from "./CitationCard";
import type { Citation } from "@/lib/types";

const figure = (uri: string | null): Citation => ({
  modality: "figure", paper_id: "P", source_id: "P:fig3", section: "Results",
  figure_label: "Figure 3", image_uri: uri, snippet: "Dose-response curve.", score: 0.79,
});

describe("CitationCard", () => {
  it("renders an <img> for an http image_uri", () => {
    render(<CitationCard citation={figure("https://cdn.example.org/f.jpg")} number={1} active={false} />);
    expect(screen.getByRole("img")).toBeInTheDocument();
  });
  it("renders caption-only for a demo:// uri (no img)", () => {
    render(<CitationCard citation={figure("demo://x")} number={1} active={false} />);
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.getByText("Dose-response curve.")).toBeInTheDocument();
  });
  it("falls back to caption-only when the image errors", () => {
    render(<CitationCard citation={figure("https://cdn.example.org/f.jpg")} number={1} active={false} />);
    fireEvent.error(screen.getByRole("img"));
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });
  it("offers to show the source in the answer when it is cited there", () => {
    const onShow = vi.fn();
    render(<CitationCard citation={figure(null)} number={1} active={false} onShowInAnswer={onShow} />);
    fireEvent.click(screen.getByRole("button", { name: "Show in answer" }));
    expect(onShow).toHaveBeenCalledWith("P:fig3");
  });
  it("names the paper and links PMC papers to the original", () => {
    render(<CitationCard citation={{ ...figure(null), paper_id: "PMC123", paper_title: "A real paper" }} number={1} active={false} />);
    expect(screen.getByRole("link", { name: "A real paper" })).toHaveAttribute(
      "href", "https://pmc.ncbi.nlm.nih.gov/articles/PMC123/"
    );
  });
  it("falls back to the paper id, unlinked, when there is no title or public page", () => {
    render(<CitationCard citation={figure(null)} number={1} active={false} />);
    expect(screen.getByRole("heading", { name: "P" })).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
  it("falls back to the paper id when the title is empty", () => {
    render(<CitationCard citation={{ ...figure(null), paper_title: "" }} number={1} active={false} />);
    expect(screen.getByRole("heading", { name: "P" })).toBeInTheDocument();
  });
  it("does not show the raw retrieval score", () => {
    render(<CitationCard citation={figure(null)} number={1} active={false} />);
    expect(screen.queryByText(/0\.79/)).not.toBeInTheDocument();
  });
  it("collapses a long passage until asked", () => {
    render(<CitationCard citation={{ ...figure(null), snippet: "word ".repeat(100) }} number={1} active={false} />);
    fireEvent.click(screen.getByRole("button", { name: "Show full passage" }));
    expect(screen.getByRole("button", { name: "Show less" })).toHaveAttribute("aria-expanded", "true");
  });
});
