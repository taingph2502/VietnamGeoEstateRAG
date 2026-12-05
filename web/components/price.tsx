import { number, priceText, unitPrice } from "@/lib/format";
import type { Listing } from "@/lib/types";

export function Price({ listing }: { listing: Listing }) {
  const perM2 = unitPrice(listing);
  return (
    <p className="price">
      {priceText(listing)}
      {perM2 && <small>{number(perM2)} triệu/m²</small>}
    </p>
  );
}
