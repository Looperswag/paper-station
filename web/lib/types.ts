export interface PaperCard {
  id: string;
  rank: number;
  title: string;
  url: string;
  source: string;
  sources: string[];
  authors: string[];
  published_at: string | null;
  composite: number;
  tldr: string;
  tags: string[];
  impact_reason: string;
}

export interface Summary {
  tldr: string;
  summary: string;
  contributions: string[];
  method: string;
  results: string;
  limitations: string;
  tags: string[];
  model: string;
}

export interface Impact {
  relevance_reason: string;
  takeaways: string[];
  action: string;
  relevance_score: number;
}

export interface Score {
  relevance: number;
  engagement: number;
  authority: number;
  recency: number;
  novelty: number;
  composite: number;
}

export interface PaperDetail {
  id: string;
  title: string;
  url: string;
  pdf_url?: string | null;
  source: string;
  sources: string[];
  authors: string[];
  affiliations: string[];
  published_at: string | null;
  abstract: string;
  categories: string[];
  has_full_text: boolean;
  summary?: Summary | null;
  impact?: Impact | null;
  score?: Score | null;
}

export interface PaperContent {
  id: string;
  title: string;
  url: string;
  pdf_url?: string | null;
  content: string;
  is_full_text: boolean;
  lang: string;
  translated: boolean;
}

export interface Digest {
  date: string;
  generated_at: string | null;
  channels_pushed: string[];
  entries: PaperCard[];
}

export interface ChatSource {
  seq: number;
  snippet: string;
  score: number;
}

export type ChatEvent =
  | { type: "sources"; sources: ChatSource[] }
  | { type: "delta"; text: string }
  | { type: "done" }
  | { type: "error"; message: string };

export type FeedbackEvent = "like" | "dismiss" | "open" | "ask" | "annotate";

export interface Profile {
  keywords: string[];
  interests: string;
  dim: number | null;
  signature: string;
  feedback_counts: Record<string, number>;
}
