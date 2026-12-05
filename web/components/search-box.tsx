import Form from "next/form";

import { MAX_QUERY, filterEntries, type SearchState } from "@/lib/query";

/** Câu hỏi mới giữ nguyên bộ lọc nhưng quên các điều kiện đã bỏ của câu cũ. */
export function SearchBox({ query, filters }: SearchState) {
  return (
    <Form className="ask" action="/" role="search">
      <input
        key={query}
        id="q"
        name="q"
        defaultValue={query}
        maxLength={MAX_QUERY}
        autoComplete="off"
        aria-label="Mô tả nhà bạn cần tìm"
        placeholder="Bạn cần tìm nhà thế nào?"
      />
      {filterEntries(filters).map(([name, value]) => (
        <input key={name + value} type="hidden" name={name} value={value} />
      ))}
      <button className="btn main">Tìm</button>
    </Form>
  );
}
