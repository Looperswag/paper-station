import type {
  ChatEvent,
  Digest,
  FeedbackEvent,
  PaperCard,
  PaperContent,
  PaperDetail,
  Profile,
} from "./types";

// 同源 /api/*（由 next.config.mjs 代理到 FastAPI）
async function getJSON<T>(url: string): Promise<T> {
  const resp = await fetch(url, { cache: "no-store" });
  if (!resp.ok) {
    const detail = await resp.text().catch(() => "");
    throw new Error(`${resp.status} ${detail || resp.statusText}`);
  }
  return resp.json() as Promise<T>;
}

async function sendJSON<T>(method: string, url: string, body?: unknown): Promise<T> {
  const resp = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!resp.ok) {
    const detail = await resp.text().catch(() => "");
    throw new Error(`${resp.status} ${detail || resp.statusText}`);
  }
  return resp.json() as Promise<T>;
}

export const getLatestDigest = () => getJSON<Digest>("/api/digests/latest");

export const getPapers = (date?: string, limit = 30) =>
  getJSON<PaperCard[]>(
    `/api/papers?limit=${limit}${date ? `&date=${encodeURIComponent(date)}` : ""}`,
  );

export const getPaperDetail = (id: string) =>
  getJSON<PaperDetail>(`/api/papers/${encodeURIComponent(id)}`);

export const getPaperContent = (id: string, lang: "zh" | "en" = "zh") =>
  getJSON<PaperContent>(`/api/papers/${encodeURIComponent(id)}/content?lang=${lang}`);

// ---- 反馈 / 画像 ----
export const sendFeedback = (paperId: string, event: FeedbackEvent) =>
  sendJSON<{ ok: boolean }>("POST", "/api/feedback", { paper_id: paperId, event });

export const getProfile = () => getJSON<Profile>("/api/profile");

export const updateInterests = (text: string) =>
  sendJSON<Profile>("PUT", "/api/profile/interests", { text });

export const rebuildProfile = () => sendJSON<Profile>("POST", "/api/profile/rebuild", {});

export interface ChatTurn {
  role: "user" | "assistant";
  content: string;
}

/** 调用 /api/chat 的 SSE 流，逐事件 yield。 */
export async function* streamChat(
  paperId: string,
  query: string,
  history: ChatTurn[] = [],
): AsyncGenerator<ChatEvent> {
  const resp = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ paper_id: paperId, query, history }),
  });
  if (!resp.ok || !resp.body) {
    throw new Error(`聊天接口错误 ${resp.status}`);
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    // SSE 以空行分隔事件
    let idx: number;
    while ((idx = buffer.indexOf("\n\n")) !== -1) {
      const raw = buffer.slice(0, idx).trim();
      buffer = buffer.slice(idx + 2);
      if (!raw.startsWith("data:")) continue;
      const payload = raw.slice(5).trim();
      try {
        yield JSON.parse(payload) as ChatEvent;
      } catch {
        // 半截 JSON：忽略，等下个分片
      }
    }
  }
}
