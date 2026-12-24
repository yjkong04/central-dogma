"use client";

import { useRef, useState } from "react";
import { ask } from "@/lib/api";
import type { AskResponse, BatchPaper } from "@/lib/types";
import { useUploads } from "@/lib/useUploads";
import { AskBar } from "@/components/AskBar";
import { AnswerView } from "@/components/AnswerView";
import { LoadingState } from "@/components/LoadingState";
import { Sidebar } from "@/components/Sidebar";
import { SourceReader } from "@/components/SourceReader";
import { StatusBanner } from "@/components/StatusBanner";
import { UploadPanel } from "@/components/UploadPanel";
import styles from "./page.module.css";

// Seeded questions targeting the deployed demo corpus (the curated ~18 PMC papers
// in scripts/build_demo_corpus.py). Re-tune against the real answers after a deploy dry-run.
const EXAMPLES = [
  "What peripheral blood biomarkers distinguish responders in PD-1/PD-L1 immunotherapy?",
  "What does the m6A prognostic model show about survival in lung squamous carcinoma?",
  "How does the radiomics-habitat model make its preoperative prediction?",
];

function scrollToTopOf(el: HTMLElement | null) {
  const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  el?.scrollIntoView?.({ block: "start", behavior: still ? "auto" : "smooth" });
}

// One question from this visit. It is loading until it has a response or an error.
interface Entry {
  id: number;
  question: string;
  response: AskResponse | null;
  error: string | null;
  /** The source open in the reader. */
  sourceId: string | null;
  /** The uploaded paper the question was limited to. */
  scope: BatchPaper | null;
}

export default function Page() {
  const [draft, setDraft] = useState("");
  const [entries, setEntries] = useState<Entry[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [showUpload, setShowUpload] = useState(false);
  // The uploaded paper the next question is limited to.
  const [scope, setScope] = useState<BatchPaper | null>(null);
  const { limits, uploads, add, checkAgain, dismiss } = useUploads();
  const nextId = useRef(1);
  const readerRef = useRef<HTMLElement>(null);
  const mainRef = useRef<HTMLElement>(null);
  const answerRef = useRef<HTMLHeadingElement>(null);

  const entry = entries.find((e) => e.id === selectedId) ?? null;
  const loading = entry !== null && !entry.response && !entry.error;
  const answered = entry?.response?.status === "answered" ? entry.response : null;

  function update(id: number, change: Partial<Entry>) {
    setEntries((all) => all.map((e) => (e.id === id ? { ...e, ...change } : e)));
  }

  async function load(id: number, question: string, paper: BatchPaper | null) {
    try {
      const response = await ask(paper ? { question, paper_id: paper.paper_id } : { question });
      update(id, { response, error: null, sourceId: response.citations[0]?.source_id ?? null });
    } catch (e) {
      update(id, { error: e instanceof Error ? e.message : "Something went wrong. Try again." });
    }
  }

  // Start each screen at its top: the pane scrolls on wide screens, the page on phones.
  function select(id: number | null, nextScope: BatchPaper | null) {
    setSelectedId(id);
    setScope(nextScope);
    setShowUpload(false);
    toTop();
  }

  function openUpload() {
    setSelectedId(null);
    setShowUpload(true);
    toTop();
  }

  function toTop() {
    if (mainRef.current) mainRef.current.scrollTop = 0;
    if (readerRef.current) readerRef.current.scrollTop = 0;
    document.documentElement.scrollTop = 0;
  }

  function run(question: string) {
    const id = nextId.current++;
    setEntries((all) => [{ id, question, response: null, error: null, sourceId: null, scope }, ...all]);
    select(id, scope);
    setDraft("");
    void load(id, question, scope);
  }

  function retry(e: Entry) {
    update(e.id, { error: null });
    void load(e.id, e.question, e.scope);
  }

  function openSource(sourceId: string) {
    if (!entry) return;
    update(entry.id, { sourceId });
    if (readerRef.current) readerRef.current.scrollTop = 0;
    // Where the reader sits below the answer, bring it into view.
    if (window.matchMedia?.("(max-width: 759px)").matches) {
      scrollToTopOf(readerRef.current);
    }
  }

  const papers = uploads.flatMap((u) => u.papers);
  const scopeProps = { scope: scope?.filename, onClearScope: () => setScope(null) };

  return (
    <div className={styles.app}>
      <Sidebar
        entries={entries}
        selectedId={selectedId}
        citations={answered?.citations ?? []}
        onSelect={(id) => select(id, entries.find((e) => e.id === id)?.scope ?? null)}
        onNew={() => select(null, null)}
        onOpenSource={openSource}
        uploads={
          limits
            ? {
                ready: papers.filter((p) => p.state === "done"),
                reading: uploads.filter((u) => u.phase === "sending" || u.phase === "reading").length,
                open: showUpload,
                onOpen: openUpload,
                onAsk: (p) => select(null, p),
              }
            : undefined
        }
      />

      <main ref={mainRef} className={styles.main} data-reader={answered !== null && answered.citations.length > 0}>
        {showUpload && limits ? (
          <div className={styles.home}>
            <UploadPanel
              limits={limits}
              uploads={uploads}
              onAdd={add}
              onAsk={(p) => select(null, p)}
              onCheckAgain={checkAgain}
              onDismiss={dismiss}
            />
          </div>
        ) : entry === null ? (
          <div className={styles.home}>
            <h1 className={styles.title}>
              {scope ? "What do you want to know about this paper?" : "What do you want to find in the papers?"}
            </h1>
            <p className={styles.intro}>
              The answer appears next to the passages and figures it draws on, so you can read both
              together. If {scope ? "the paper doesn't" : "the papers don't"} support an answer,
              you&apos;ll be told so.
            </p>
            <AskBar
              value={draft}
              onChange={setDraft}
              onAsk={run}
              placeholder={scope ? "Ask about this paper" : "Ask about the papers"}
              {...scopeProps}
            />
            {!scope && (
              <>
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
              </>
            )}
          </div>
        ) : (
          <div className={styles.answerPane}>
            <section className={styles.result} aria-busy={loading}>
              <h1 ref={answerRef} className={styles.question}>
                {entry.question}
              </h1>
              {loading && <LoadingState key={entry.id} />}
              <StatusBanner
                response={entry.response}
                error={entry.error}
                scoped={entry.scope !== null}
                onRetry={() => retry(entry)}
              />
              {answered && (
                <AnswerView
                  answer={answered.answer}
                  citations={answered.citations}
                  activeSourceId={entry.sourceId}
                  onOpenSource={openSource}
                />
              )}
            </section>
            <div className={styles.dock}>
              <AskBar
                value={draft}
                onChange={setDraft}
                onAsk={run}
                disabled={loading}
                placeholder="Ask another question"
                {...scopeProps}
              />
              <p className={styles.caveat}>
                AI-written answers can be wrong. Check the source before relying on one.
              </p>
            </div>
          </div>
        )}
      </main>

      {answered && entry && (
        <SourceReader
          ref={readerRef}
          citations={answered.citations}
          activeSourceId={entry.sourceId}
          onOpenSource={openSource}
          onBackToAnswer={() => scrollToTopOf(answerRef.current)}
        />
      )}
    </div>
  );
}
