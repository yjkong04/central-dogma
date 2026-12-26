import { describe, it, expect } from "vitest";
import { tokenizeAnswer, hasInlineMarkers } from "./citations";
import type { Citation } from "./types";

const cites: Citation[] = [
  { modality: "text", paper_id: "P", source_id: "P:c1", section: "Results", figure_label: null, image_uri: null, snippet: "a", score: 0.9 },
  { modality: "text", paper_id: "P", source_id: "P:c2", section: "Results", figure_label: null, image_uri: null, snippet: "b", score: 0.8 },
  { modality: "figure", paper_id: "P", source_id: "P:fig3", section: "Results", figure_label: "Figure 3", image_uri: null, snippet: "c", score: 0.7 },
];

describe("tokenizeAnswer", () => {
  it("resolves [n] to the nth citation, in order", () => {
    expect(tokenizeAnswer("It plateaus [3].", cites)).toEqual([
      { kind: "text", text: "It plateaus " },
      { kind: "marker", label: "3", sourceId: "P:fig3" },
      { kind: "text", text: "." },
    ]);
  });
  it("tells apart passages from the same section", () => {
    expect(tokenizeAnswer("[1][2]", cites)).toEqual([
      { kind: "marker", label: "1", sourceId: "P:c1" },
      { kind: "marker", label: "2", sourceId: "P:c2" },
    ]);
  });
  it("leaves a number with no source, or a word, as text", () => {
    expect(tokenizeAnswer("[9]", cites)).toEqual([{ kind: "text", text: "[9]" }]);
    expect(tokenizeAnswer("[0]", cites)).toEqual([{ kind: "text", text: "[0]" }]);
    expect(tokenizeAnswer("See [Methods].", cites)).toEqual([{ kind: "text", text: "See [Methods]." }]);
  });
  it("returns a single text token when there are no markers", () => {
    expect(tokenizeAnswer("Plain prose.", cites)).toEqual([{ kind: "text", text: "Plain prose." }]);
  });
  it("returns an empty array for an empty string", () => {
    expect(tokenizeAnswer("", cites)).toEqual([]);
  });
});

describe("hasInlineMarkers", () => {
  it("is true only when a marker names a source", () => {
    expect(hasInlineMarkers("x [3]", cites)).toBe(true);
    expect(hasInlineMarkers("x [9]", cites)).toBe(false);
    expect(hasInlineMarkers("x", cites)).toBe(false);
  });
});
