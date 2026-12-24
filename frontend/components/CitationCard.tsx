import { useState } from "react";
import { paperUrl } from "@/lib/sources";
import type { Citation } from "@/lib/types";
import styles from "./CitationCard.module.css";

// Longer passages start collapsed so the source list stays scannable.
const LONG_SNIPPET = 320;

export function CitationCard({
  citation,
  number,
  active,
  onShowInAnswer,
}: {
  citation: Citation;
  number: number;
  active: boolean;
  /** Set only when the answer cites this source inline. */
  onShowInAnswer?: (sourceId: string) => void;
}) {
  const [imgOk, setImgOk] = useState(true);
  const [expanded, setExpanded] = useState(false);
  const imageUrl =
    citation.modality === "figure" && citation.image_uri && /^https?:\/\//.test(citation.image_uri)
      ? citation.image_uri
      : null;
  const url = paperUrl(citation.paper_id);
  const title = citation.paper_title || citation.paper_id;
  const long = citation.snippet.length > LONG_SNIPPET;
  const place = citation.figure_label ?? citation.section ?? (citation.modality === "figure" ? "Figure" : "Passage");
  return (
    <li className={styles.card} data-source-id={citation.source_id} data-active={active}>
      <span className={styles.number}>{number}</span>
      <div className={styles.body}>
        <h3 className={styles.paper}>
          {url ? (
            <a href={url} target="_blank" rel="noreferrer">
              {title}
            </a>
          ) : (
            title
          )}
        </h3>
        <p className={styles.place}>
          {place}
          {citation.paper_title && <span className={styles.paperId}>{citation.paper_id}</span>}
        </p>
        {imageUrl && imgOk && (
          <a href={imageUrl} target="_blank" rel="noreferrer" className={styles.imageLink}>
            <img
              className={styles.image}
              src={imageUrl}
              alt={`${citation.figure_label ?? "Figure"}, full size`}
              onError={() => setImgOk(false)}
            />
          </a>
        )}
        <p className={styles.snippet} data-collapsed={long && !expanded}>
          {citation.snippet}
        </p>
        {(long || onShowInAnswer) && (
          <div className={styles.actions}>
            {long && (
              <button type="button" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
                {expanded ? "Show less" : "Show full passage"}
              </button>
            )}
            {onShowInAnswer && (
              <button type="button" onClick={() => onShowInAnswer(citation.source_id)}>
                Show in answer
              </button>
            )}
          </div>
        )}
      </div>
    </li>
  );
}
