import Link from "next/link";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";

import type { ChatMessage } from "@/lib/chat";

const CITATION = /\[tin:(\d+)\]/g;
const LISTING_PATH = /^\/tin\/(\d+)$/;

/** Câu trả lời của trợ lý. Chỉ trích dẫn tin mới thành liên kết; HTML và ảnh không được vẽ. */
export function Answer({ content, numbers }: Pick<ChatMessage, "content" | "numbers">) {
  return (
    <Markdown
      remarkPlugins={[remarkGfm]}
      disallowedElements={["img"]}
      components={{
        a({ href, children }) {
          const id = href?.match(LISTING_PATH)?.[1];
          if (!id) return children;
          const number = numbers?.[id];
          return (
            <Link
              className="cite"
              href={`/tin/${id}`}
              prefetch={false}
              aria-label={number ? `Xem tin ${number}` : `Xem tin mã ${id}`}
            >
              <span className="plate">{number ?? `Tin ${id}`}</span>
            </Link>
          );
        },
        table: ({ children }) => (
          <div className="scroll" tabIndex={0} role="region" aria-label="Bảng">
            <table>{children}</table>
          </div>
        ),
      }}
    >
      {content.replace(CITATION, "[$1](/tin/$1)")}
    </Markdown>
  );
}
