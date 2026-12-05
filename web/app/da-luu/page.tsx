import type { Metadata } from "next";

import { Saved } from "@/components/saved";

export const metadata: Metadata = { title: "Tin đã lưu" };

export default function SavedPage() {
  return <Saved />;
}
