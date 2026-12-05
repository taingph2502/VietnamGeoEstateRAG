// Lời gọi chat: đọc luồng SSE và chuẩn bị lịch sử gửi đi.
import type { ApiProblem, Listing, SearchResponse } from "./types";

export interface LlmSettings {
  provider: string;
  key: string;
  model: string;
}

export type ChatEvent =
  | { type: "status"; query: string | null }
  | { type: "search"; response: SearchResponse }
  | { type: "text"; text: string }
  | { type: "done" }
  | { type: "error"; problem: ApiProblem };

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  /** Số thứ tự của từng tin lúc trả lời, để số trong câu cũ không đổi khi danh sách đổi. */
  numbers?: Record<string, number>;
  problem?: ApiProblem;
}

export const llmHeaders = ({ provider, key, model }: LlmSettings): Record<string, string> => ({
  "x-llm-provider": provider,
  "x-llm-key": key,
  ...(model && { "x-llm-model": model }),
});

export const numberListings = (listings: Listing[]): Record<string, number> =>
  Object.fromEntries(listings.map((listing, index) => [listing.id, index + 1]));

/** Bỏ các lượt lỗi (cả câu hỏi của lượt đó), vì API cần hỏi và đáp xen kẽ. */
export function historyOf(messages: ChatMessage[]) {
  return messages
    .filter((m, i) => !(m.problem || messages[i + 1]?.problem))
    .slice(-20)
    .map(({ role, content }) => ({ role, content: content.slice(0, 8000) }));
}

const CONNECTION: ApiProblem = {
  code: "connection",
  message: "Mất kết nối với máy chủ, hãy thử lại.",
};

export async function readProblem(response: Response): Promise<ApiProblem> {
  const body = await response.json().catch(() => null);
  return typeof body?.message === "string" ? body : CONNECTION;
}

function parseEvent(block: string): ChatEvent | null {
  let name = "";
  let data = "";
  for (const line of block.split("\n")) {
    if (line.startsWith("event: ")) name = line.slice(7);
    if (line.startsWith("data: ")) data += line.slice(6);
  }
  if (!data) return null;
  const value = JSON.parse(data);
  switch (name) {
    case "status":
      return { type: "status", query: value.query };
    case "search":
      return { type: "search", response: value };
    case "text":
      return { type: "text", text: value.text };
    case "done":
      return { type: "done" };
    case "error":
      return { type: "error", problem: value };
    default:
      return null;
  }
}

/** Sự kiện cuối luôn là `done` hoặc `error`, kể cả khi luồng đứt giữa chừng. */
export async function* streamChat(
  settings: LlmSettings,
  messages: { role: string; content: string }[],
  listingIds: number[],
  signal: AbortSignal,
): AsyncGenerator<ChatEvent> {
  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      signal,
      headers: { "content-type": "application/json", ...llmHeaders(settings) },
      body: JSON.stringify({ messages, listing_ids: listingIds.slice(0, 100) }),
    });
    if (!response.ok || !response.body) {
      yield { type: "error", problem: await readProblem(response) };
      return;
    }
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += value;
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() ?? "";
      for (const block of blocks) {
        const event = parseEvent(block);
        if (event) yield event;
        if (event?.type === "done" || event?.type === "error") return;
      }
    }
    yield { type: "error", problem: CONNECTION };
  } catch {
    yield {
      type: "error",
      problem: signal.aborted ? { code: "stopped", message: "Đã dừng trả lời." } : CONNECTION,
    };
  }
}
