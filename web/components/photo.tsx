"use client";

import { useState } from "react";

import type { Listing } from "@/lib/types";

import { Illustration } from "./illustration";

interface PhotoProps {
  listing: Pick<Listing, "id" | "image_urls" | "property_type">;
  index?: number;
  alt?: string;
}

/** Ảnh lấy thẳng từ trang nguồn; không tải được thì thay bằng hình vẽ. */
export function Photo({ listing, index = 0, alt = "" }: PhotoProps) {
  const url = listing.image_urls[index];
  const [failed, setFailed] = useState<string>();
  if (!url || failed === url) {
    return <Illustration type={listing.property_type.code} seed={listing.id + index} />;
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element -- next/image sẽ lưu bản sao ảnh ở server
    <img
      // Ảnh có thể hỏng trước khi React gắn onError vào trang dựng sẵn.
      ref={(image) => {
        if (image?.complete && !image.naturalWidth) setFailed(url);
      }}
      src={url}
      alt={alt}
      loading="lazy"
      decoding="async"
      referrerPolicy="no-referrer"
      onError={() => setFailed(url)}
    />
  );
}
