import type { AskRequest, AskResponse } from "./types";

const UNREACHABLE = "The search service couldn't be reached. Check your connection and try again.";
const NOT_READY = "The search service isn't ready yet. Try again in a few seconds.";

// The API reports failures as {error} (daily cap) or {detail} (everything else).
// FastAPI validation errors put a list in `detail`, which isn't fit to show.
function serverMessage(data: unknown): string | null {
  if (typeof data !== "object" || data === null) return null;
  const { error, detail } = data as { error?: unknown; detail?: unknown };
  if (typeof error === "string") return error;
  if (typeof detail === "string") return detail;
  return null;
}

export async function ask(req: AskRequest): Promise<AskResponse> {
  const base = process.env.NEXT_PUBLIC_API_URL;
  const url = base ? `${base.replace(/\/$/, "")}/ask` : "/api/ask";
  let res: Response;
  try {
    res = await fetch(url, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(req),
    });
  } catch {
    throw new Error(UNREACHABLE);
  }
  // A gateway or missing route answers with HTML, so the body may not be JSON.
  const data: unknown = await res.json().catch(() => null);
  // 503 means the database is waking up or AWS had a transient fault; the API's
  // wording for those is written for operators.
  if (res.status === 503) throw new Error(NOT_READY);
  const message = serverMessage(data);
  if (!res.ok || message || data === null) {
    throw new Error(message ?? `The search service returned an error (${res.status}). Try again in a moment.`);
  }
  return data as AskResponse;
}
