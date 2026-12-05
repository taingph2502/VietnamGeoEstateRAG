import type { Metadata } from "next";
import { connection } from "next/server";

import { Chat } from "@/components/chat";
import { Problem } from "@/components/problem";
import { ApiError, getFilters, settle } from "@/lib/api";

export const metadata: Metadata = { title: "Tư vấn" };

export default async function ChatPage() {
  await connection();
  const options = await settle(getFilters());
  if (options instanceof ApiError) {
    return (
      <Problem title="Chưa tư vấn được lúc này">
        <p>{options.message}</p>
        <a className="btn main" href="/tu-van">
          Thử lại
        </a>
      </Problem>
    );
  }
  return <Chat providers={options.llm_providers} dataDate={options.data_date} />;
}
