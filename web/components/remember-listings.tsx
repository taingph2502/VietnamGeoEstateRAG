"use client";

import { useEffect } from "react";

import { chatStore } from "@/lib/stores";
import type { Listing } from "@/lib/types";

/** Ghi lại các tin đang hiển thị, để trang tư vấn hiểu "tin 1", "tin đầu tiên". */
export function RememberListings({ listings }: { listings: Listing[] }) {
  useEffect(() => {
    chatStore.set({ ...chatStore.get(), listings });
  }, [listings]);
  return null;
}
