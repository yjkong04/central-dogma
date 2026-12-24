import { useCallback, useEffect, useRef, useState } from "react";
import type { BatchPaper, UploadLimits } from "./types";
import { checkFile, createUpload, fetchBatch, fetchUploadLimits, isSettled, sendFile } from "./uploads";

export interface Upload {
  key: string;
  filename: string;
  phase: "sending" | "reading" | "settled" | "failed" | "stalled";
  /** 0 to 1, while sending. */
  progress: number;
  batchId: string | null;
  error: string | null;
  papers: BatchPaper[];
}

const STORE_KEY = "central-dogma.uploads";
const FIRST_POLL_MS = 2000;
const MAX_POLL_MS = 10_000;
// Past this the page stops asking and offers a "Check again" button.
const GIVE_UP_MS = 20 * 60_000;

// Uploads are remembered for this tab only, so a reload doesn't lose the way
// back to a paper. Storage can be blocked; then a reload just forgets them.
function remember(uploads: Upload[]) {
  const saved = uploads.filter((u) => u.batchId).map(({ batchId, filename }) => ({ batchId, filename }));
  try {
    sessionStorage.setItem(STORE_KEY, JSON.stringify(saved));
  } catch {}
}

function recall(): { batchId: string; filename: string }[] {
  try {
    const saved: unknown = JSON.parse(sessionStorage.getItem(STORE_KEY) ?? "[]");
    return Array.isArray(saved) ? saved : [];
  } catch {
    return [];
  }
}

export function useUploads() {
  const [limits, setLimits] = useState<UploadLimits | null>(null);
  const [uploads, setUploads] = useState<Upload[]>([]);
  const timers = useRef(new Set<ReturnType<typeof setTimeout>>());
  const nextKey = useRef(1);

  const update = useCallback((key: string, change: Partial<Upload>) => {
    setUploads((all) => all.map((u) => (u.key === key ? { ...u, ...change } : u)));
  }, []);

  const poll = useCallback(
    (key: string, batchId: string) => {
      const started = Date.now();
      let delay = FIRST_POLL_MS;
      const tick = async () => {
        try {
          const batch = await fetchBatch(batchId);
          if (batch.state === "failed") {
            update(key, { phase: "failed", error: batch.error ?? "This file couldn't be opened.", papers: [] });
            return;
          }
          const settled = isSettled(batch);
          update(key, { papers: batch.papers, phase: settled ? "settled" : "reading" });
          if (settled) return;
        } catch {
          // A missed check isn't a failed paper; keep asking.
        }
        if (Date.now() - started > GIVE_UP_MS) {
          update(key, { phase: "stalled" });
          return;
        }
        const timer = setTimeout(() => {
          timers.current.delete(timer);
          void tick();
        }, delay);
        timers.current.add(timer);
        delay = Math.min(delay * 1.5, MAX_POLL_MS);
      };
      void tick();
    },
    [update]
  );

  useEffect(() => {
    let live = true;
    const pending = timers.current;
    void fetchUploadLimits().then((found) => {
      if (!live || !found) return;
      setLimits(found);
      const restored = recall().map(({ batchId, filename }): Upload => ({
        key: batchId, filename, batchId, phase: "reading", progress: 1, error: null, papers: [],
      }));
      if (restored.length === 0) return;
      setUploads((all) => [...all, ...restored]);
      for (const u of restored) poll(u.key, u.batchId as string);
    });
    return () => {
      live = false;
      pending.forEach(clearTimeout);
      pending.clear();
    };
  }, [poll]);

  useEffect(() => {
    if (limits) remember(uploads);
  }, [limits, uploads]);

  const add = useCallback(
    (files: File[]) => {
      if (!limits) return;
      for (const file of files) {
        const key = `new-${nextKey.current++}`;
        setUploads((all) => [
          { key, filename: file.name, batchId: null, phase: "sending", progress: 0, error: null, papers: [] },
          ...all,
        ]);
        void (async () => {
          try {
            const problem = await checkFile(file, limits);
            if (problem) throw new Error(problem);
            const { batchId, post } = await createUpload(file);
            await sendFile(post, file, (progress) => update(key, { progress }));
            update(key, { batchId, phase: "reading", progress: 1 });
            poll(key, batchId);
          } catch (e) {
            update(key, { phase: "failed", error: e instanceof Error ? e.message : "The upload failed. Try again." });
          }
        })();
      }
    },
    [limits, poll, update]
  );

  const checkAgain = useCallback(
    (u: Upload) => {
      if (!u.batchId) return;
      update(u.key, { phase: "reading" });
      poll(u.key, u.batchId);
    },
    [poll, update]
  );

  const dismiss = useCallback((key: string) => setUploads((all) => all.filter((u) => u.key !== key)), []);

  return { limits, uploads, add, checkAgain, dismiss };
}
