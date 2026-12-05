"use client";

// Dữ liệu chỉ nằm trong trình duyệt: tin đã lưu, khóa AI, hội thoại đang mở.
import { useSyncExternalStore } from "react";

import type { ChatMessage, LlmSettings } from "./chat";
import type { Listing } from "./types";

interface Store<T> {
  get: () => T;
  set: (value: T) => void;
  use: () => T;
}

function createStore<T>(
  key: string,
  storage: () => Storage,
  initial: T,
  isValid: (value: unknown) => boolean,
): Store<T> {
  let current: T | undefined;
  const listeners = new Set<() => void>();
  const read = (): T => {
    try {
      const value: unknown = JSON.parse(storage().getItem(key) ?? "null");
      return isValid(value) ? (value as T) : initial;
    } catch {
      return initial;
    }
  };
  const notify = () => listeners.forEach((listener) => listener());
  const onStorage = (event: StorageEvent) => {
    if (event.key !== null && event.key !== key) return;
    current = read();
    notify();
  };
  const get = () => (current ??= read());
  const subscribe = (listener: () => void) => {
    if (!listeners.size) window.addEventListener("storage", onStorage);
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
      if (!listeners.size) window.removeEventListener("storage", onStorage);
    };
  };
  return {
    get,
    set(value) {
      current = value;
      try {
        storage().setItem(key, JSON.stringify(value));
      } catch {
        // Bộ nhớ bị chặn hoặc đầy: vẫn dùng được tới khi đóng trang.
      }
      notify();
    },
    use: () => useSyncExternalStore(subscribe, get, () => initial),
  };
}

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null;

export const savedStore = createStore<number[]>(
  "geoestate.saved",
  () => localStorage,
  [],
  (value) => Array.isArray(value) && value.every(Number.isSafeInteger),
);

export const llmStore = createStore<LlmSettings | null>(
  "geoestate.llm",
  () => localStorage,
  null,
  (value) =>
    isObject(value) && ["provider", "key", "model"].every((k) => typeof value[k] === "string"),
);

export interface Conversation {
  messages: ChatMessage[];
  /** Tin đang hiển thị, theo thứ tự trên màn hình. */
  listings: Listing[];
}

export const chatStore = createStore<Conversation>(
  "geoestate.chat",
  () => sessionStorage,
  { messages: [], listings: [] },
  (value) => isObject(value) && Array.isArray(value.messages) && Array.isArray(value.listings),
);

const never = () => () => {};
/** `false` khi dựng ở server và lần vẽ đầu, lúc chưa đọc được bộ nhớ trình duyệt. */
export const useHydrated = () =>
  useSyncExternalStore(
    never,
    () => true,
    () => false,
  );
