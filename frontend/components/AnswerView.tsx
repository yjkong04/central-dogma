import { tokenizeAnswer } from "@/lib/citations";
import { describeEvidence, sourcePlace } from "@/lib/sources";
import type { Citation } from "@/lib/types";
import styles from "./AnswerView.module.css";

export function AnswerView({
  answer,
  citations,
  activeSourceId,
  onOpenSource,
}: {
  answer: string;
  citations: Citation[];
  activeSourceId: string | null;
  onOpenSource: (sourceId: string) => void;
}) {
  const tokens = tokenizeAnswer(answer, citations);
  const hasMarkers = tokens.some((t) => t.kind === "marker");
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
            // A marker names a section or figure, which can match several
            // sources. Each gets its own number, as in the reader.
            <span key={i} className={styles.markers}>
              {t.sourceIds.map((id) => {
                const index = citations.findIndex((c) => c.source_id === id);
                return (
                  <button
                    key={id}
                    type="button"
                    className={styles.marker}
                    aria-label={`Open source ${index + 1}, ${sourcePlace(citations[index])}`}
                    aria-pressed={id === activeSourceId}
                    onClick={() => onOpenSource(id)}
                  >
                    {index + 1}
                  </button>
                );
              })}
            </span>
          )
        )}
      </p>
      {!hasMarkers && (
        <p className={styles.note}>
          This answer doesn&apos;t mark which source supports each statement. Compare it with the sources
          shown.
        </p>
      )}
    </div>
  );
}
