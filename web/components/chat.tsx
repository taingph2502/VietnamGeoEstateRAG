"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useRef, useState } from "react";

import { type ChatMessage, historyOf, numberListings, streamChat } from "@/lib/chat";
import { areaText, dataNotice, priceText } from "@/lib/format";
import { chatStore, llmStore, useHydrated } from "@/lib/stores";
import type { Listing, Provider } from "@/lib/types";

import { Answer } from "./answer";
import { KeyDialog } from "./key-dialog";
import { Photo } from "./photo";

interface Pending {
  text: string;
  status: string;
}

export function Chat({ providers, dataDate }: { providers: Provider[]; dataDate: string }) {
  const isReady = useHydrated();
  const settings = llmStore.use();
  const { messages, listings } = chatStore.use();
  const [pending, setPending] = useState<Pending | null>(null);
  const [draft, setDraft] = useState("");
  const [isKeyOpen, setKeyOpen] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const input = useRef<HTMLInputElement>(null);

  // Rời trang thì dừng gọi AI, để không tốn hạn mức của người dùng.
  useEffect(() => () => controller.current?.abort(), []);
  useFollowBottom(messages.length, pending);

  async function send(question: string, previous: ChatMessage[] = chatStore.get().messages) {
    const content = question.trim();
    if (!content || !settings || controller.current) return;
    const asked: ChatMessage[] = [...previous, { role: "user", content }];
    const shown = chatStore.get().listings;
    chatStore.set({ messages: asked, listings: shown });
    setDraft("");
    controller.current = new AbortController();
    const answer: Pending = { text: "", status: "Đang suy nghĩ…" };
    setPending({ ...answer });
    let problem: ChatMessage["problem"];
    const events = streamChat(
      settings,
      historyOf(asked),
      shown.map((listing) => listing.id),
      controller.current.signal,
    );
    for await (const event of events) {
      if (event.type === "text") {
        answer.text += event.text;
      } else if (event.type === "status") {
        answer.status = event.query ? `Đang tìm: ${event.query}` : "Đang đọc chi tiết tin…";
      } else if (event.type === "search") {
        const found = event.response.results.map((result) => result.listing);
        answer.status = `Đã tìm thấy ${found.length} tin`;
        if (found.length) chatStore.set({ ...chatStore.get(), listings: found });
      } else if (event.type === "error") {
        problem = event.problem;
      }
      setPending({ ...answer });
    }
    if (problem?.code === "stopped" && answer.text) {
      problem = undefined;
      answer.text += "\n\n(Đã dừng.)";
    }
    const current = chatStore.get().listings;
    chatStore.set({
      messages: [
        ...asked,
        { role: "assistant", content: answer.text, numbers: numberListings(current), problem },
      ],
      listings: current,
    });
    controller.current = null;
    setPending(null);
    input.current?.focus({ preventScroll: true });
  }

  function retry() {
    const question = messages.at(-2);
    if (question) void send(question.content, messages.slice(0, -2));
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    void send(draft);
  }

  const provider = providers.find((p) => p.id === settings?.provider);
  return (
    <div className="wrap chat">
      <section className="talk" aria-label="Hội thoại">
        <div className="row" style={{ justifyContent: "space-between", marginBottom: 22 }}>
          <h1 style={{ fontSize: 26 }}>Tư vấn</h1>
          <div className="row">
            <button
              type="button"
              className="btn"
              disabled={!messages.length || pending !== null}
              onClick={() => chatStore.set({ messages: [], listings })}
            >
              Xóa hội thoại
            </button>
            <button type="button" className="btn" onClick={() => setKeyOpen(true)}>
              {provider ? `Khóa AI: ${provider.label}` : "Nhập khóa AI"}
            </button>
          </div>
        </div>
        <div className="log">
          {!messages.length && (
            <p className="bot">
              Hỏi về các tin đang hiển thị, hoặc tả căn nhà cần tìm. Trợ lý chỉ nhắc tới tin có
              trong dữ liệu, và mỗi số nhà màu xanh là một tin bấm được.
            </p>
          )}
          <div className="log" role="log">
            {messages.map((message, index) => (
              <Bubble
                key={index}
                message={message}
                onRetry={index === messages.length - 1 && !pending ? retry : undefined}
              />
            ))}
          </div>
          {pending && (
            <div className="bot">
              <p className="said" role="status">
                {pending.status}
              </p>
              <Answer content={pending.text} numbers={numberListings(listings)} />
            </div>
          )}
        </div>
        {isReady && !settings ? (
          <div className="note">
            <b>Cần khóa AI để tư vấn.</b> Khóa nằm trong trình duyệt này và chỉ gửi kèm câu hỏi; máy
            chủ không lưu.
            <div className="row" style={{ marginTop: 10 }}>
              <button type="button" className="btn main" onClick={() => setKeyOpen(true)}>
                Nhập khóa
              </button>
              <Link className="btn" href="/">
                Tìm tin không cần khóa
              </Link>
            </div>
          </div>
        ) : (
          <div className="composer">
            <div className="row sug">
              {suggestions(listings).map((question) => (
                <button
                  key={question}
                  type="button"
                  className="btn"
                  disabled={!isReady || pending !== null}
                  onClick={() => void send(question)}
                >
                  {question}
                </button>
              ))}
            </div>
            <form className="ask" onSubmit={submit}>
              <input
                ref={input}
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                maxLength={2000}
                autoComplete="off"
                aria-label="Câu hỏi cho trợ lý"
                placeholder="Hỏi về nhà bạn cần…"
              />
              {pending ? (
                <button type="button" className="btn" onClick={() => controller.current?.abort()}>
                  Dừng
                </button>
              ) : (
                <button className="btn main" disabled={!isReady || !draft.trim()}>
                  Gửi
                </button>
              )}
            </form>
          </div>
        )}
        <p className="soft small" style={{ marginTop: 10 }}>
          {dataNotice(dataDate)} Ý kiến về pháp lý và tài chính cần được kiểm chứng.
        </p>
      </section>
      <Shown listings={listings} />
      {isKeyOpen && <KeyDialog providers={providers} onClose={() => setKeyOpen(false)} />}
    </div>
  );
}

/** Cuộn theo câu trả lời, trừ khi người dùng đã cuộn lên để đọc lại. */
function useFollowBottom(count: number, pending: Pending | null) {
  const height = useRef(0);
  useEffect(() => {
    const page = document.documentElement;
    const wasAtBottom = window.scrollY + window.innerHeight >= height.current - 120;
    const hasSideBySide = window.matchMedia("(min-width: 961px)").matches;
    if (height.current && wasAtBottom && hasSideBySide) {
      window.scrollTo({ top: page.scrollHeight, behavior: "instant" });
    }
    height.current = page.scrollHeight;
  }, [count, pending]);
}

function suggestions(listings: Listing[]) {
  const general = "Mua nhà sổ chung cần lưu ý gì?";
  if (listings.length === 0) return ["Tìm căn hộ 2 phòng ngủ dưới 5 tỷ ở Bình Thạnh", general];
  const about = "Tin 1 có điểm gì cần lưu ý?";
  return listings.length > 1 ? ["So sánh tin 1 và tin 2", about, general] : [about, general];
}

function Bubble({ message, onRetry }: { message: ChatMessage; onRetry?: () => void }) {
  if (message.role === "user") return <div className="me">{message.content}</div>;
  return (
    <div className="bot">
      <Answer content={message.content} numbers={message.numbers} />
      {message.problem && (
        <div className="note" role="alert">
          {message.problem.message}{" "}
          {onRetry && (
            <button type="button" className="link" onClick={onRetry}>
              Gửi lại
            </button>
          )}
        </div>
      )}
    </div>
  );
}

function Shown({ listings }: { listings: Listing[] }) {
  return (
    <aside className="side">
      <h2 style={{ fontSize: 18 }}>Tin đang nói tới</h2>
      {listings.length === 0 && (
        <p className="soft" style={{ marginTop: 10 }}>
          Chưa có tin nào. Tin bạn vừa tìm, hoặc trợ lý tìm được, sẽ hiện ở đây.
        </p>
      )}
      <ol style={{ listStyle: "none", margin: "12px 0 0", padding: 0 }}>
        {listings.map((listing, index) => (
          <li key={listing.id}>
            <Link className="mini" href={`/tin/${listing.id}`} prefetch={false}>
              <span className="pic">
                <Photo listing={listing} />
                <span className="plate">{index + 1}</span>
              </span>
              <span>
                <b>{listing.title}</b>
                {[priceText(listing), areaText(listing)].filter(Boolean).join(" · ")}
                <br />
                <span className="soft small">{listing.ward}</span>
              </span>
            </Link>
          </li>
        ))}
      </ol>
    </aside>
  );
}
