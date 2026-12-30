import { count } from "@/lib/sources";
import type { AskResponse } from "@/lib/types";
import styles from "./StatusBanner.module.css";

// Everything the reader needs to know before the answer itself: a failure, a
// refusal, or that the answer comes from made-up demo data.
export function StatusBanner({
  response,
  error,
  scoped = false,
  onRetry,
}: {
  response: AskResponse | null;
  error: string | null;
  /** The question was limited to one paper. */
  scoped?: boolean;
  onRetry: () => void;
}) {
  if (error) {
    return (
      <div role="alert" className={`${styles.banner} ${styles.error}`}>
        <p>{error}</p>
        <button type="button" className={styles.retry} onClick={onRetry}>
          Try again
        </button>
      </div>
    );
  }
  if (!response) return null;
  if (response.status === "refused") {
    const searched = response.papers_searched;
    return (
      <div role="status" className={styles.banner}>
        <p className={styles.heading}>
          {scoped ? "This paper doesn't support an answer" : "The papers in this collection don't support an answer"}
        </p>
        <p>
          {searched ? `Searched ${count(searched, "paper")}. ` : ""}Nothing relevant enough was found, so no
          answer was written. Try naming a specific gene, method,
          disease or figure.
        </p>
      </div>
    );
  }
  if (response.backend === "demo") {
    return (
      <div role="note" className={styles.banner}>
        <p>This is demo data. The paper is synthetic and isn&apos;t real research.</p>
      </div>
    );
  }
  return null;
}
