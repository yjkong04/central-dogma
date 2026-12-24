import type { BatchStatus, PresignedPost, UploadLimits } from "./types";

function url(path: string): string {
  const base = process.env.NEXT_PUBLIC_API_URL;
  return base ? `${base.replace(/\/$/, "")}${path}` : `/api${path}`;
}

// Null when this server doesn't take uploads, or can't be reached: either way
// there is nothing to offer.
export async function fetchUploadLimits(): Promise<UploadLimits | null> {
  try {
    const res = await fetch(url("/health"));
    if (!res.ok) return null;
    const { uploads } = (await res.json()) as { uploads?: UploadLimits | null };
    return uploads ?? null;
  } catch {
    return null;
  }
}

// Why a file can't be uploaded, or null if it can. Catches what the server
// would reject anyway, before the person waits for the transfer.
export async function checkFile(file: File, limits: UploadLimits): Promise<string | null> {
  const name = file.name.toLowerCase();
  const isPdf = name.endsWith(".pdf");
  if (!isPdf && !name.endsWith(".zip")) return "Only PDF and ZIP files can be uploaded.";
  if (file.size === 0) return "This file is empty.";
  const max = isPdf ? limits.max_pdf_mb : limits.max_zip_mb;
  if (file.size > max * 1024 * 1024) {
    return `This ${isPdf ? "PDF" : "ZIP file"} is larger than the ${max} MB limit.`;
  }
  // The PDF header may sit anywhere in the first 1024 bytes.
  if (isPdf && !(await file.slice(0, 1024).text()).includes("%PDF-")) {
    return "This file isn't a valid PDF.";
  }
  return null;
}

export async function createUpload(file: File): Promise<{ batchId: string; post: PresignedPost }> {
  const kind = file.name.toLowerCase().endsWith(".pdf") ? "pdf" : "zip";
  let res: Response;
  try {
    res = await fetch(url("/uploads"), {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ filename: file.name, kind }),
    });
  } catch {
    throw new Error("The upload service couldn't be reached. Check your connection and try again.");
  }
  if (res.status === 429) throw new Error("The daily upload limit has been reached. Try again tomorrow.");
  if (!res.ok) throw new Error("The upload couldn't be started. Try again in a moment.");
  const data = (await res.json()) as { batch_id: string; upload: PresignedPost };
  return { batchId: data.batch_id, post: data.upload };
}

// Send the file straight to storage. XMLHttpRequest because fetch can't report
// upload progress.
export function sendFile(post: PresignedPost, file: File, onProgress: (fraction: number) => void): Promise<void> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    for (const [key, value] of Object.entries(post.fields)) form.append(key, value);
    form.append("file", file); // S3 ignores any field after the file
    const xhr = new XMLHttpRequest();
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(e.loaded / e.total);
    };
    xhr.onload = () =>
      xhr.status >= 200 && xhr.status < 300
        ? resolve()
        : reject(new Error("The file was refused by storage. Try uploading it again."));
    xhr.onerror = () => reject(new Error("The upload was interrupted. Check your connection and try again."));
    xhr.open("POST", post.url);
    xhr.send(form);
  });
}

export async function fetchBatch(batchId: string): Promise<BatchStatus> {
  const res = await fetch(url(`/batches/${encodeURIComponent(batchId)}`));
  if (!res.ok) throw new Error(`status ${res.status}`);
  return (await res.json()) as BatchStatus;
}

// The total is written last, so 0 means the papers are still being unpacked.
export function isSettled(b: BatchStatus): boolean {
  return b.state === "failed" || (b.total > 0 && b.done + b.failed >= b.total);
}
