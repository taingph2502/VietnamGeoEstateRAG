"use client";

import { Problem } from "@/components/problem";

export default function ErrorPage() {
  return (
    <Problem title="Trang gặp lỗi">
      <p>Hãy tải lại trang. Tin đã lưu và hội thoại của bạn không bị mất.</p>
      <button type="button" className="btn main" onClick={() => location.reload()}>
        Tải lại
      </button>
    </Problem>
  );
}
