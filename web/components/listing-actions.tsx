"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";

import { chatStore } from "@/lib/stores";
import type { Listing } from "@/lib/types";

/** Đưa tin lên đầu danh sách đang nói tới, để "tin 1" trong hội thoại là tin này. */
export function AskAbout({ listing }: { listing: Listing }) {
  function focus() {
    const conversation = chatStore.get();
    const others = conversation.listings.filter((other) => other.id !== listing.id);
    chatStore.set({ ...conversation, listings: [listing, ...others].slice(0, 20) });
  }
  return (
    <Link className="btn main" href="/tu-van" onClick={focus}>
      Hỏi trợ lý về tin này
    </Link>
  );
}

export function BackButton() {
  const router = useRouter();
  return (
    <button
      type="button"
      className="btn"
      onClick={() => (history.length > 1 ? router.back() : router.push("/"))}
    >
      ← Quay lại
    </button>
  );
}
