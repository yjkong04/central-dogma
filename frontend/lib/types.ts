export type Modality = "text" | "figure";

export interface Citation {
  modality: Modality;
  paper_id: string;
  paper_title?: string | null;
  source_id: string;
  section: string | null;
  figure_label: string | null;
  image_uri: string | null;
  snippet: string;
  score: number;
}

export interface AskResponse {
  answer: string;
  citations: Citation[];
  status: "answered" | "refused";
  backend: string;
  confidence: number | null;
  sections_covered: number;
  /** The question as it was understood, with a follow-up written out in full. Null where the server can't read follow-ups. */
  question?: string | null;
  /** Null for a question about one paper. */
  papers_searched?: number | null;
}

export interface AskRequest {
  question: string;
  top_k_text?: number;
  top_k_figures?: number;
  /** Answer from this paper only. */
  paper_id?: string;
  previous?: Previous;
}

/** The question before, so that a follow-up can refer to it. */
export interface Previous {
  question: string;
  answer: string;
  paper_ids: string[];
}

export interface UploadLimits {
  max_pdf_mb: number;
  max_zip_mb: number;
  max_pdfs_per_zip: number;
}

export interface PresignedPost {
  url: string;
  fields: Record<string, string>;
}

export interface BatchPaper {
  paper_id: string;
  filename: string;
  state: string; // "pending" | "done" | "failed"
  error: string | null;
}

export interface BatchStatus {
  batch_id: string;
  state: string;
  total: number;
  done: number;
  failed: number;
  error: string | null;
  papers: BatchPaper[];
}
