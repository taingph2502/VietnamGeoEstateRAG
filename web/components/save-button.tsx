"use client";

import { savedStore } from "@/lib/stores";

export function toggleSaved(id: number) {
  const saved = savedStore.get();
  savedStore.set(saved.includes(id) ? saved.filter((other) => other !== id) : [...saved, id]);
}

export function SaveButton({ id }: { id: number }) {
  const isSaved = savedStore.use().includes(id);
  return (
    <button type="button" className="btn" aria-pressed={isSaved} onClick={() => toggleSaved(id)}>
      {isSaved ? "Đã lưu" : "Lưu tin"}
    </button>
  );
}
