import { tokenizeAnswer } from "@/lib/citations";
import { describeEvidence } from "@/lib/sources";
import type { Citation } from "@/lib/types";
import styles from "./AnswerView.module.css";

export function AnswerView({
  answer,
  citations,
  activeSourceIds,
  onHoverSources,
  onSelectSources,
}: {
  answer: string;
  citations: Citation[];
  activeSourceIds: string[];
  onHoverSources: (sourceIds: string[]) => void;
  onSelectSources: (sourceIds: string[]) => void;
}) {
  const tokens = tokenizeAnswer(answer, citations);
  const hasMarkers = tokens.some((t) => t.kind === "marker");
  // Sources are numbered by their position in the source list.
  const numbers = (ids: string[]) =>
    ids.map((id) => citations.findIndex((c) => c.source_id === id) + 1).join(", ");
  return (
    <div>
      <p className={styles.summary} role="status">
        Based on {describeEvidence(citations)}
      </p>
      <p className={styles.answer}>
        {tokens.map((t, i) =>
          t.kind === "text" ? (
            <span key={i}>{t.text}</span>
          ) : (
            <button
              key={i}
              type="button"
              className={styles.marker}
              aria-label={`Source ${numbers(t.sourceIds)}: ${t.label}`}
              title={t.label}
              data-marker={t.label}
              data-source-ids={t.sourceIds.join(" ")}
              data-active={t.sourceIds.some((s) => activeSourceIds.includes(s))}
              onMouseEnter={() => onHoverSources(t.sourceIds)}
              onFocus={() => onHoverSources(t.sourceIds)}
              onClick={() => onSelectSources(t.sourceIds)}
            >
              [{numbers(t.sourceIds)}]
            </button>
          )
        )}
      </p>
      {!hasMarkers && (
        <p className={styles.note}>
          This answer doesn&apos;t mark which source supports each statement. Compare it with the sources
          listed.
        </p>
      )}
    </div>
  );
}
