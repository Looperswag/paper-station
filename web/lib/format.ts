/** 把内部 source 标识映射为简短可读标签。 */
export function sourceLabel(source: string): string {
  const s = source.toLowerCase();
  if (s.startsWith("arxiv")) return "arXiv";
  if (s.startsWith("huggingface")) return "HF";
  if (s.startsWith("github")) return "GitHub";
  if (s.startsWith("blog:openai")) return "OpenAI";
  if (s.startsWith("blog:anthropic")) return "Anthropic";
  if (s.startsWith("blog:deepmind")) return "DeepMind";
  if (s.startsWith("blog:googleai") || s.startsWith("blog:googleresearch")) return "Google";
  if (s.startsWith("blog:metaai")) return "Meta";
  if (s.startsWith("blog")) return "Blog";
  if (s.startsWith("x")) return "X";
  return source;
}

export function formatDate(iso?: string | null): string {
  if (!iso) return "";
  try {
    return new Date(iso).toISOString().slice(0, 10);
  } catch {
    return "";
  }
}
