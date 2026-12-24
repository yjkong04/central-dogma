import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { SourceReader } from "./SourceReader";
import type { Citation } from "@/lib/types";

const passage: Citation = {
  modality: "text", paper_id: "PMC123", paper_title: "A real paper", source_id: "c1", section: "Results",
  figure_label: null, image_uri: null, snippet: "alpha", score: 0.913,
};
const figure = (uri: string | null): Citation => ({
  modality: "figure", paper_id: "P", source_id: "fig3", section: "Results", figure_label: "Figure 3",
  image_uri: uri, snippet: "Dose-response curve.", score: 0.79,
});

function show(citations: Citation[], activeSourceId: string | null, onOpen = () => {}) {
  return render(
    <SourceReader citations={citations} activeSourceId={activeSourceId} onOpenSource={onOpen} onBackToAnswer={() => {}} />
  );
}

describe("SourceReader", () => {
  it("shows only the open source, with its place in the list", () => {
    show([passage, figure(null)], "fig3");
    expect(screen.getByText("Dose-response curve.")).toBeInTheDocument();
    expect(screen.queryByText("alpha")).not.toBeInTheDocument();
    expect(screen.getByText("Source 2 of 2")).toBeInTheDocument();
  });
  it("switches source by number", () => {
    const onOpen = vi.fn();
    show([passage, figure(null)], "c1", onOpen);
    fireEvent.click(screen.getByRole("button", { name: "Source 2, Figure 3" }));
    expect(onOpen).toHaveBeenCalledWith("fig3");
  });
  it("names the paper and links PMC papers to the original", () => {
    show([passage], "c1");
    expect(screen.getByRole("heading", { name: "A real paper" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open the original paper" })).toHaveAttribute(
      "href", "https://pmc.ncbi.nlm.nih.gov/articles/PMC123/"
    );
  });
  it("falls back to the paper id, unlinked, without a title or public page", () => {
    show([{ ...figure(null), paper_title: "" }], "fig3");
    expect(screen.getByRole("heading", { name: "P" })).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
  it("shows an http figure image, and drops it if it fails to load", () => {
    show([figure("https://cdn.example.org/f.jpg")], "fig3");
    fireEvent.error(screen.getByRole("img"));
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.getByText("Dose-response curve.")).toBeInTheDocument();
  });
  it("shows no image for a demo:// uri", () => {
    show([figure("demo://x")], "fig3");
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });
  it("does not show the raw retrieval score", () => {
    show([passage], "c1");
    expect(screen.queryByText(/0\.91/)).not.toBeInTheDocument();
  });
  it("renders nothing without sources", () => {
    expect(show([], null).container).toBeEmptyDOMElement();
  });
});
