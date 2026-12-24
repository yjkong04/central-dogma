"use client";

import { useRef, useState } from "react";
import { ask } from "@/lib/api";
import { tokenizeAnswer } from "@/lib/citations";
import type { AskResponse } from "@/lib/types";
import { AskBar } from "@/components/AskBar";
import { AnswerView } from "@/components/AnswerView";
import { EvidencePanel } from "@/components/EvidencePanel";
import { LoadingState } from "@/components/LoadingState";
import { StatusBanner } from "@/components/StatusBanner";
import styles from "./page.module.css";

// Seeded questions targeting the deployed demo corpus (the curated ~18 PMC papers
// in scripts/build_demo_corpus.py). Re-tune against the real answers after a deploy dry-run.
const EXAMPLES = [
  "What peripheral blood biomarkers distinguish responders in PD-1/PD-L1 immunotherapy?",
  "What does the m6A prognostic model show about survival in lung squamous carcinoma?",
  "How does the radiomics-habitat model make its preoperative prediction?",
];

function scrollTo(selector: string) {
  document.querySelector(selector)?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
}

export default function Page() {
  const [draft, setDraft] = useState("");
  const [asked, setAsked] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [response, setResponse] = useState<AskResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeSourceIds, setActiveSourceIds] = useState<string[]>([]);
  // Identifies the latest request, so a reply that arrives after the reader
  // went back to the start page is dropped.
  const latest = useRef(0);

  function reset() {
    latest.current += 1;
    setAsked(null);
    setDraft("");
    setLoading(false);
    setResponse(null);
    setError(null);
    setActiveSourceIds([]);
  }

  async function run(question: string) {
    const id = ++latest.current;
    setDraft(question);
    setAsked(question);
    setLoading(true);
    setError(null);
    setResponse(null);
    setActiveSourceIds([]);
    try {
      const res = await ask({ question });
      if (id === latest.current) setResponse(res);
    } catch (e) {
      if (id === latest.current) setError(e instanceof Error ? e.message : "Something went wrong. Try again.");
    } finally {
      if (id === latest.current) setLoading(false);
    }
  }

  function showSources(ids: string[]) {
    setActiveSourceIds(ids);
    if (ids[0]) scrollTo(`[data-source-id="${ids[0]}"]`);
  }
  function showInAnswer(sid: string) {
    setActiveSourceIds([sid]);
    scrollTo(`[data-source-ids~="${sid}"]`);
  }

  const askBar = <AskBar value={draft} onChange={setDraft} onAsk={run} disabled={loading} />;
  const citedIds =
    response?.status === "answered"
      ? tokenizeAnswer(response.answer, response.citations).flatMap((t) =>
          t.kind === "marker" ? t.sourceIds : []
        )
      : [];

  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <div className={styles.headerInner}>
          <button type="button" className={styles.wordmark} onClick={reset}>
            Central Dogma
          </button>
        </div>
      </header>

      <main className={styles.main}>
        {asked === null ? (
          <div className={styles.home}>
            <h1 className={styles.title}>Answers from research papers, with sources you can check</h1>
            <p className={styles.intro}>
              Ask a question about the biomedical papers in this collection. Each answer comes with the
              passages and figures it draws on. If the papers don&apos;t support an answer, you&apos;ll be
              told so.
            </p>
            {askBar}
            <h2 className={styles.examplesTitle}>Example questions</h2>
            <ul className={styles.examples}>
              {EXAMPLES.map((ex) => (
                <li key={ex}>
                  <button type="button" className={styles.example} onClick={() => run(ex)}>
                    {ex}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <>
            {askBar}
            <section className={styles.result} aria-busy={loading}>
              <h1 className={styles.question}>{asked}</h1>
              {loading && <LoadingState />}
              <StatusBanner response={response} error={error} onRetry={() => run(asked)} />
              {response?.status === "answered" && (
                <div className={styles.split}>
                  <AnswerView
                    answer={response.answer}
                    citations={response.citations}
                    activeSourceIds={activeSourceIds}
                    onHoverSources={setActiveSourceIds}
                    onSelectSources={showSources}
                  />
                  <EvidencePanel
                    citations={response.citations}
                    activeSourceIds={activeSourceIds}
                    citedIds={citedIds}
                    onShowInAnswer={showInAnswer}
                  />
                </div>
              )}
            </section>
          </>
        )}
      </main>

      <footer className={styles.footer}>
        <div className={styles.footerInner}>
          <p>Answers are written by software and can be wrong. Check the cited source before relying on one.</p>
          <a href="https://github.com/yjkong04/central-dogma">Source code</a>
        </div>
      </footer>
    </div>
  );
}
