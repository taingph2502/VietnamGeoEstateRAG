// Các dòng của bảng so sánh. Chỉ đánh dấu hơn kém ở những dòng có thứ tự rõ ràng.
import { areaText, distance, number, placeText, priceText, unitPrice } from "./format";
import type { Listing } from "./types";

export interface CompareRow {
  name: string;
  values: string[];
  /** Vị trí các tin tốt nhất; rỗng khi mọi tin bằng nhau hoặc dòng không xếp hạng được. */
  best: number[];
}

interface Field {
  name: string;
  text: (listing: Listing) => string | number | null | undefined;
  rank?: { value: (listing: Listing) => number | null; pick: "min" | "max" };
}

const nearest = (category: string, name: string): Field => ({
  name,
  text: (listing) => {
    const found = listing.nearest.find((n) => n.category.code === category);
    return found && distance(found.km, found.by_road);
  },
});

const FIELDS: Field[] = [
  { name: "Giá", text: priceText, rank: { value: (l) => l.price_billion, pick: "min" } },
  {
    name: "Giá mỗi m²",
    text: (l) => {
      const price = unitPrice(l);
      return price && `${number(price)} triệu`;
    },
    rank: { value: unitPrice, pick: "min" },
  },
  { name: "Diện tích", text: areaText, rank: { value: (l) => l.area_m2, pick: "max" } },
  { name: "Phòng ngủ", text: (l) => l.bedrooms },
  { name: "Phòng tắm", text: (l) => l.bathrooms },
  { name: "Số tầng", text: (l) => l.floors },
  { name: "Loại nhà", text: (l) => l.property_type.label },
  { name: "Khu vực", text: placeText },
  { name: "Dự án", text: (l) => l.project },
  { name: "Pháp lý", text: (l) => l.legal_status?.label },
  { name: "Nội thất", text: (l) => l.furnishing?.label },
  { name: "Hướng nhà", text: (l) => l.house_direction?.label },
  nearest("metro", "Ga metro"),
  nearest("school", "Trường học"),
  nearest("hospital", "Bệnh viện/phòng khám"),
  nearest("supermarket", "Siêu thị"),
  nearest("market", "Chợ"),
  { name: "Tiện nghi", text: (l) => l.features.map((f) => f.label).join(", ") },
];

function bestOf(listings: Listing[], rank: NonNullable<Field["rank"]>): number[] {
  const values = listings.map(rank.value);
  const known = values.filter((value) => value !== null);
  if (known.length < 2 || new Set(known).size < 2) return [];
  const best = Math[rank.pick](...known);
  return values.flatMap((value, index) => (value === best ? [index] : []));
}

export function compare(listings: Listing[], onlyDifferences: boolean): CompareRow[] {
  return FIELDS.map(({ name, text, rank }) => ({
    name,
    values: listings.map((listing) => String(text(listing) || "Không rõ")),
    best: rank ? bestOf(listings, rank) : [],
  })).filter(
    ({ values }) =>
      values.some((value) => value !== "Không rõ") &&
      (!onlyDifferences || new Set(values).size > 1),
  );
}
