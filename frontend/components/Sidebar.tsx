import { useState } from "react";
import { paperTitle } from "@/lib/sources";
import type { BatchPaper, Citation } from "@/lib/types";
import styles from "./Sidebar.module.css";

export function Sidebar({
  entries,
  selectedId,
  citations,
  onSelect,
  onNew,
  onOpenSource,
  uploads,
}: {
  entries: { id: number; question: string }[];
  selectedId: number | null;
  /** Sources of the answer on screen; empty when there is none. */
  citations: Citation[];
  onSelect: (id: number) => void;
  onNew: () => void;
  onOpenSource: (sourceId: string) => void;
  /** Absent where the server doesn't take uploads. */
  uploads?: { ready: BatchPaper[]; reading: number; open: boolean; onOpen: () => void; onAsk: (p: BatchPaper) => void };
}) {
  // Only matters on narrow screens, where the lists are folded away.
  const [open, setOpen] = useState(false);
  // The first source of each paper, in source order.
  const papers = citations.filter((c, i) => citations.findIndex((d) => d.paper_id === c.paper_id) === i);
  return (
    <header className={styles.sidebar}>
      <div className={styles.top}>
        <span className={styles.wordmark}>Central Dogma</span>
        <button
          type="button"
          className={styles.toggle}
          aria-expanded={open}
          aria-controls="sidebar-lists"
          onClick={() => setOpen(!open)}
        >
          Menu
        </button>
        {(selectedId !== null || uploads?.open) && (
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
        {uploads && (
          <section aria-labelledby="own-papers-title">
            <h2 id="own-papers-title" className={styles.title}>
              Your papers
            </h2>
            <ul className={styles.list}>
              {uploads.ready.map((p) => (
                <li key={p.paper_id}>
                  <button
                    type="button"
                    className={styles.item}
                    onClick={() => {
                      setOpen(false);
                      uploads.onAsk(p);
                    }}
                  >
                    {p.filename}
                  </button>
                </li>
              ))}
              <li>
                <button
                  type="button"
                  className={`${styles.item} ${styles.upload}`}
                  aria-current={uploads.open ? "true" : undefined}
                  onClick={() => {
                    setOpen(false);
                    uploads.onOpen();
                  }}
                >
                  Upload papers{uploads.reading > 0 ? ` (${uploads.reading} in progress)` : ""}
                </button>
              </li>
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
