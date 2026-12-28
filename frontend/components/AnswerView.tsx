import { tokenizeAnswer } from "@/lib/citations";
import { describeEvidence, sourcePlace } from "@/lib/sources";
import type { Citation } from "@/lib/types";
import styles from "./AnswerView.module.css";

export function AnswerView({
  answer,
  citations,
  papersSearched,
  activeSourceId,
  onOpenSource,
}: {
  answer: string;
  citations: Citation[];
  papersSearched?: number | null;
  activeSourceId: string | null;
  onOpenSource: (sourceId: string) => void;
}) {
  const tokens = tokenizeAnswer(answer, citations);
  const cited = citations.length > 0;
  return (
    <div>
      <p className={styles.summary} role="status">
        {cited ? describeEvidence(citations, papersSearched) : "This answer cites no sources"}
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
      {!cited && (
        <p className={styles.note}>
          The answer doesn&apos;t say which passages it relies on, so you can&apos;t check it here.
          Don&apos;t rely on it without finding the source yourself.
        </p>
      )}
    </div>
  );
}
