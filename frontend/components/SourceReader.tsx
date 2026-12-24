import { useState, type Ref } from "react";
import { paperTitle, paperUrl, publicPaperId, sourcePlace } from "@/lib/sources";
import type { Citation } from "@/lib/types";
import styles from "./SourceReader.module.css";

function Figure({ citation }: { citation: Citation }) {
  const [ok, setOk] = useState(true);
  const src = citation.image_uri;
  if (!ok || !src || !/^https?:\/\//.test(src)) return null;
  return (
    <a href={src} target="_blank" rel="noreferrer" className={styles.imageLink}>
      <img
        className={styles.image}
        src={src}
        alt={`${citation.figure_label ?? "Figure"}, opens full size`}
        onError={() => setOk(false)}
      />
    </a>
  );
}

// Shows one source at a time, in full, beside the answer.
export function SourceReader({
  ref,
  citations,
  activeSourceId,
  onOpenSource,
  onBackToAnswer,
}: {
  ref?: Ref<HTMLElement>;
  citations: Citation[];
  activeSourceId: string | null;
  onOpenSource: (sourceId: string) => void;
  onBackToAnswer: () => void;
}) {
  if (citations.length === 0) return null;
  const index = Math.max(0, citations.findIndex((c) => c.source_id === activeSourceId));
  const citation = citations[index];
  const url = paperUrl(citation.paper_id);
  const title = paperTitle(citation);
  return (
    <aside ref={ref} className={styles.reader} aria-label="Sources">
      <div className={styles.bar}>
        <div className={styles.numbers} role="group" aria-label="Choose a source">
          {citations.map((c, i) => (
            <button
              key={c.source_id}
              type="button"
              className={styles.number}
              aria-label={`Source ${i + 1}, ${sourcePlace(c)}`}
              aria-pressed={i === index}
              onClick={() => onOpenSource(c.source_id)}
            >
              {i + 1}
            </button>
          ))}
        </div>
        <p className={styles.count} aria-live="polite">
          Source {index + 1} of {citations.length}
        </p>
      </div>
      <article>
        <h2 className={styles.paper}>{title}</h2>
        <p className={styles.place}>
          {sourcePlace(citation)}
          {publicPaperId(citation) && <span className={styles.paperId}>{citation.paper_id}</span>}
        </p>
        {citation.modality === "figure" && <Figure key={citation.source_id} citation={citation} />}
        <p className={styles.snippet}>{citation.snippet}</p>
        {url && (
          <a href={url} target="_blank" rel="noreferrer">
            Open the original paper
          </a>
        )}
      </article>
      <button type="button" className={styles.back} onClick={onBackToAnswer}>
        Back to the answer
      </button>
    </aside>
  );
}
