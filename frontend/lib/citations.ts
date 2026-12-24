import type { Citation } from "./types";

// A token of the answer: literal prose, or a citation marker and the source it names.
export type AnswerToken =
  | { kind: "text"; text: string }
  | { kind: "marker"; label: string; sourceId: string };

// The API cites sources as [1], [2], ...: [n] is the nth citation.
const MARKER = /\[(\d+)\]/g;

// Split an answer into ordered tokens. Unmatched markers degrade to literal text.
export function tokenizeAnswer(answer: string, citations: Citation[]): AnswerToken[] {
  const tokens: AnswerToken[] = [];
  let last = 0;
  for (const m of answer.matchAll(MARKER)) {
    const start = m.index ?? 0;
    if (start > last) tokens.push({ kind: "text", text: answer.slice(last, start) });
    const label = m[1];
    const source = citations[Number(label) - 1];
    if (source) {
      tokens.push({ kind: "marker", label, sourceId: source.source_id });
    } else {
      tokens.push({ kind: "text", text: m[0] });
    }
    last = start + m[0].length;
  }
  if (last < answer.length) tokens.push({ kind: "text", text: answer.slice(last) });
  return tokens;
}

export function hasInlineMarkers(answer: string, citations: Citation[]): boolean {
  return tokenizeAnswer(answer, citations).some((t) => t.kind === "marker");
}
