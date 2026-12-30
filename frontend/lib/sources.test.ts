import { describe, it, expect } from "vitest";
import { describeEvidence, paperTitle, paperUrl, sourcePlace } from "./sources";
import type { Citation } from "./types";

const cite = (modality: "text" | "figure", paper_id: string, source_id: string): Citation => ({
  modality, paper_id, source_id, section: null, figure_label: null, image_uri: null, snippet: "", score: 0,
});

describe("paperUrl", () => {
  it("links PMC papers to PubMed Central", () => {
    expect(paperUrl("PMC13559677")).toBe("https://pmc.ncbi.nlm.nih.gov/articles/PMC13559677/");
  });
  it("gives no link for demo or uploaded papers", () => {
    expect(paperUrl("DEMO-0001")).toBeNull();
    expect(paperUrl("pdf-0a1b2c3d4e5f")).toBeNull();
    expect(paperUrl("PMC1/../x")).toBeNull();
  });
});

describe("describeEvidence", () => {
  it("counts passages, figures and distinct papers", () => {
    expect(describeEvidence([cite("text", "A", "1"), cite("text", "B", "2"), cite("figure", "A", "3")]))
      .toBe("Based on 2 passages and 1 figure from 2 papers");
  });
  it("leaves out a kind with no sources", () => {
    expect(describeEvidence([cite("figure", "A", "1")])).toBe("Based on 1 figure from 1 paper");
  });
  it("says how many papers were searched, when known", () => {
    expect(describeEvidence([cite("text", "A", "1"), cite("text", "B", "2")], 18)).toBe("Searched 18 papers, used 2 (2 passages)");
    expect(describeEvidence([cite("figure", "A", "1")], 1)).toBe("Searched 1 paper, used 1 (1 figure)");
  });
});

describe("paperTitle and sourcePlace", () => {
  it("fall back when the paper has no title or the source has no label", () => {
    const c = cite("figure", "PMC1", "1");
    expect(paperTitle({ ...c, paper_title: "" })).toBe("PMC1");
    expect(paperTitle({ ...c, paper_title: "A paper" })).toBe("A paper");
    expect(sourcePlace(c)).toBe("Figure");
    expect(sourcePlace({ ...c, section: "Results", figure_label: "Figure 3" })).toBe("Figure 3");
  });
});
