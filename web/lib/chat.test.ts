import { afterEach, expect, it, vi } from "vitest";

import { type ChatEvent, historyOf, streamChat } from "./chat";

afterEach(() => vi.unstubAllGlobals());

async function run(chunks: Uint8Array[], status = 200): Promise<ChatEvent[]> {
  const body = new ReadableStream({
    start(controller) {
      chunks.forEach((chunk) => controller.enqueue(chunk));
      controller.close();
    },
  });
  const request = vi.fn(async () => new Response(body, { status }));
  vi.stubGlobal("fetch", request);
  const events = [];
  const settings = { provider: "gemini", key: "k", model: "" };
  for await (const e of streamChat(settings, [], [1], new AbortController().signal)) events.push(e);
  return events;
}
const bytes = (text: string) => new TextEncoder().encode(text);

it("ghép đúng khi luồng bị cắt giữa ký tự tiếng Việt", async () => {
  const all = bytes(
    'event: text\ndata: {"text": "Nhà ở đây"}\n\nevent: done\ndata: {"cited": []}\n\n',
  );
  const events = await run([...all].map((byte) => Uint8Array.of(byte)));
  expect(events).toEqual([{ type: "text", text: "Nhà ở đây" }, { type: "done" }]);
});

it("luồng đứt trước khi xong thì báo lỗi", async () => {
  const events = await run([bytes('event: text\ndata: {"text": "Nửa"}\n\n')]);
  expect(events.at(-1)).toMatchObject({ type: "error", problem: { code: "connection" } });
});

it("lỗi HTTP dùng thông báo của API, hoặc thông báo chung", async () => {
  const [known] = await run([bytes('{"code":"llm_key_required","message":"Cần khóa"}')], 400);
  expect(known).toMatchObject({ type: "error", problem: { message: "Cần khóa" } });
  const [unknown] = await run([bytes("<html>")], 502);
  expect(unknown).toMatchObject({ type: "error", problem: { code: "connection" } });
});

it("lịch sử bỏ cả câu hỏi của lượt lỗi", () => {
  const problem = { code: "x", message: "x" };
  const history = historyOf([
    { role: "user", content: "hỏng" },
    { role: "assistant", content: "dở", problem },
    { role: "user", content: "hỏi" },
    { role: "assistant", content: "đáp" },
    { role: "user", content: "tiếp" },
  ]);
  expect(history.map((m) => m.content)).toEqual(["hỏi", "đáp", "tiếp"]);
});
