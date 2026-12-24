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
            <button
              key={i}
              type="button"
              className={styles.marker}
              aria-label={`Open source ${t.label}, ${sourcePlace(citations[Number(t.label) - 1])}`}
              aria-pressed={t.sourceId === activeSourceId}
              onClick={() => onOpenSource(t.sourceId)}
            >
              {t.label}
            </button>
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
