import type { Citation } from "./types";

// Link to the original paper. Only PMC ids have a public page we can derive;
// other papers (demo data, uploaded PDFs) get no link rather than a guessed one.
export function paperUrl(paperId: string): string | null {
  return /^PMC\d+$/.test(paperId) ? `https://pmc.ncbi.nlm.nih.gov/articles/${paperId}/` : null;
}

// Titles can be missing or empty, e.g. when a PDF's first line didn't parse.
export function paperTitle(c: Citation): string {
  return c.paper_title || c.paper_id;
}

// Ids of uploaded papers are random and mean nothing to a reader.
export function publicPaperId(c: Citation): string | null {
  return c.paper_title && !c.paper_id.startsWith("batch-") ? c.paper_id : null;
}

// Where in the paper the source sits: "Figure 3", or the section name.
export function sourcePlace(c: Citation): string {
  return c.figure_label || c.section || (c.modality === "figure" ? "Figure" : "Passage");
}

export function count(n: number, noun: string): string {
  return `${n} ${noun}${n === 1 ? "" : "s"}`;
}

// "Searched 18 papers, used 2 (5 passages and 1 figure)", or without a number of papers
// searched, "Based on 5 passages and 1 figure from 2 papers".
export function describeEvidence(citations: Citation[], searched?: number | null): string {
  const figures = citations.filter((c) => c.modality === "figure").length;
  const passages = citations.length - figures;
  const papers = new Set(citations.map((c) => c.paper_id)).size;
  const parts = [
    passages > 0 ? count(passages, "passage") : null,
    figures > 0 ? count(figures, "figure") : null,
  ].filter(Boolean);
  const sources = parts.join(" and ");
  return searched
    ? `Searched ${count(searched, "paper")}, used ${papers} (${sources})`
    : `Based on ${sources} from ${count(papers, "paper")}`;
}
