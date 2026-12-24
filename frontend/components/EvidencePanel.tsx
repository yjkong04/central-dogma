import type { Citation } from "@/lib/types";
import { CitationCard } from "./CitationCard";
import styles from "./EvidencePanel.module.css";

export function EvidencePanel({
  citations,
  activeSourceIds,
  citedIds,
  onShowInAnswer,
}: {
  citations: Citation[];
  activeSourceIds: string[];
  /** Sources the answer cites inline. */
  citedIds: string[];
  onShowInAnswer: (sourceId: string) => void;
}) {
  if (citations.length === 0) return null;
  return (
    <section aria-labelledby="sources-title">
      <h2 id="sources-title" className={styles.title}>
        Sources
      </h2>
      <p className={styles.note}>Closest match to your question first</p>
      <ol className={styles.list}>
        {citations.map((c, i) => (
          <CitationCard
            key={c.source_id}
            citation={c}
            number={i + 1}
            active={activeSourceIds.includes(c.source_id)}
            onShowInAnswer={citedIds.includes(c.source_id) ? onShowInAnswer : undefined}
          />
        ))}
      </ol>
    </section>
  );
}
