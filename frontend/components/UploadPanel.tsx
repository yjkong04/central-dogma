import { useRef, useState } from "react";
import type { BatchPaper, UploadLimits } from "@/lib/types";
import type { Upload } from "@/lib/useUploads";
import styles from "./UploadPanel.module.css";

function uploadStatus(u: Upload): string {
  if (u.phase === "sending") return `Uploading, ${Math.round(u.progress * 100)}%`;
  if (u.phase === "failed") return u.error ?? "The upload failed.";
  if (u.phase === "stalled") return "This is taking longer than expected. It may still finish.";
  if (u.papers.length === 0) return "Uploaded. Waiting to be read.";
  const ready = u.papers.filter((p) => p.state === "done").length;
  if (u.papers.length === 1) return "";
  return `${ready} of ${u.papers.length} papers ready`;
}

function PaperRow({ paper, onAsk }: { paper: BatchPaper; onAsk: (p: BatchPaper) => void }) {
  return (
    <li className={styles.paper}>
      <span className={styles.name}>{paper.filename}</span>
      {paper.state === "done" ? (
        <button type="button" className={styles.ask} onClick={() => onAsk(paper)}>
          Ask about this paper
        </button>
      ) : paper.state === "failed" ? (
        <span className={styles.problem}>Couldn&apos;t be read. It may be damaged or password-protected.</span>
      ) : (
        <span className={styles.status}>Reading the text and figures…</span>
      )}
    </li>
  );
}

export function UploadPanel({
  limits,
  uploads,
  onAdd,
  onAsk,
  onCheckAgain,
  onDismiss,
}: {
  limits: UploadLimits;
  uploads: Upload[];
  onAdd: (files: File[]) => void;
  onAsk: (paper: BatchPaper) => void;
  onCheckAgain: (upload: Upload) => void;
  onDismiss: (key: string) => void;
}) {
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  return (
    <div className={styles.panel}>
      <h1 className={styles.title}>Upload your own papers</h1>
      <p className={styles.intro}>
        Once a paper has been read, you can ask about it and check the passages and figures behind each
        answer.
      </p>
      <div
        className={styles.drop}
        data-over={over}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          onAdd(Array.from(e.dataTransfer.files));
        }}
      >
        <button type="button" className={styles.choose} onClick={() => input.current?.click()}>
          Choose files
        </button>
        <p className={styles.or}>or drop them here</p>
        <p className={styles.limits}>
          PDFs up to {limits.max_pdf_mb} MB, or a ZIP up to {limits.max_zip_mb} MB with at most{" "}
          {limits.max_pdfs_per_zip} PDFs
        </p>
        <input
          ref={input}
          type="file"
          hidden
          multiple
          accept=".pdf,.zip,application/pdf,application/zip"
          aria-label="Choose papers to upload"
          onChange={(e) => {
            onAdd(Array.from(e.target.files ?? []));
            e.target.value = ""; // so the same file can be chosen again
          }}
        />
      </div>
      <p className={styles.privacy}>
        Only this browser tab can ask about the papers you upload. The files stay on the server after you
        close it, so don&apos;t upload anything confidential.
      </p>

      {uploads.length > 0 && (
        <section aria-labelledby="uploads-title">
          <h2 id="uploads-title" className={styles.listTitle}>
            Your papers
          </h2>
          <ul className={styles.list}>
            {uploads.map((u) => {
              const status = uploadStatus(u);
              const alone = u.papers.length === 1;
              return (
                <li key={u.key} className={styles.upload}>
                  {!alone && (
                    <div className={styles.head}>
                      <span className={styles.name}>{u.filename}</span>
                      {u.phase === "failed" && (
                        <button type="button" className={styles.minor} onClick={() => onDismiss(u.key)}>
                          Remove
                        </button>
                      )}
                    </div>
                  )}
                  {u.phase === "sending" && (
                    <progress className={styles.bar} value={u.progress} max={1} aria-label={`Uploading ${u.filename}`} />
                  )}
                  {u.papers.length > 0 && (
                    <ul className={alone ? styles.alone : styles.papers}>
                      {u.papers.map((p) => (
                        <PaperRow key={p.paper_id} paper={p} onAsk={onAsk} />
                      ))}
                    </ul>
                  )}
                  {status && (
                    <p
                      className={u.phase === "failed" ? styles.problem : styles.status}
                      role={u.phase === "failed" ? "alert" : undefined}
                    >
                      {status}
                    </p>
                  )}
                  {u.phase === "stalled" && (
                    <button type="button" className={styles.minor} onClick={() => onCheckAgain(u)}>
                      Check again
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </div>
  );
}
