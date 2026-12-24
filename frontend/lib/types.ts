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
}

export interface AskRequest {
  question: string;
  top_k_text?: number;
  top_k_figures?: number;
  /** Answer from this paper only. */
  paper_id?: string;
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
