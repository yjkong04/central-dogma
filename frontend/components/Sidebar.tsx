import { useState } from "react";
import { paperTitle } from "@/lib/sources";
import type { Citation } from "@/lib/types";
import styles from "./Sidebar.module.css";

export function Sidebar({
  entries,
  selectedId,
  citations,
  onSelect,
  onNew,
  onOpenSource,
}: {
  entries: { id: number; question: string }[];
  selectedId: number | null;
  /** Sources of the answer on screen; empty when there is none. */
  citations: Citation[];
  onSelect: (id: number) => void;
  onNew: () => void;
  onOpenSource: (sourceId: string) => void;
}) {
  // Only matters on narrow screens, where the lists are folded away.
  const [open, setOpen] = useState(false);
  // The first source of each paper, in source order.
  const papers = citations.filter((c, i) => citations.findIndex((d) => d.paper_id === c.paper_id) === i);
  return (
    <header className={styles.sidebar}>
      <div className={styles.top}>
        <span className={styles.wordmark}>Central Dogma</span>
        {entries.length > 0 && (
          <button
            type="button"
            className={styles.toggle}
            aria-expanded={open}
            aria-controls="sidebar-lists"
            onClick={() => setOpen(!open)}
          >
            Questions ({entries.length})
          </button>
        )}
        {selectedId !== null && (
          <button
            type="button"
            className={styles.new}
            onClick={() => {
              setOpen(false);
              onNew();
            }}
          >
            New question
          </button>
        )}
      </div>

      <div id="sidebar-lists" className={styles.lists} data-open={open}>
        <nav aria-labelledby="questions-title">
          <h2 id="questions-title" className={styles.title}>
            Your questions
          </h2>
          {entries.length === 0 ? (
            <p className={styles.empty}>Questions from this visit appear here.</p>
          ) : (
            <ul className={styles.list}>
              {entries.map((e) => (
                <li key={e.id}>
                  <button
                    type="button"
                    className={styles.item}
                    aria-current={e.id === selectedId ? "true" : undefined}
                    onClick={() => {
                      setOpen(false);
                      onSelect(e.id);
                    }}
                  >
                    {e.question}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </nav>
        {papers.length > 0 && (
          <section aria-labelledby="papers-title">
            <h2 id="papers-title" className={styles.title}>
              Papers in this answer
            </h2>
            <ul className={styles.list}>
              {papers.map((c) => (
                <li key={c.paper_id}>
                  <button
                    type="button"
                    className={styles.item}
                    onClick={() => {
                      setOpen(false);
                      onOpenSource(c.source_id);
                    }}
                  >
                    {paperTitle(c)}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
        <a className={styles.code} href="https://github.com/yjkong04/central-dogma">
          Source code
        </a>
      </div>
    </header>
  );
}
