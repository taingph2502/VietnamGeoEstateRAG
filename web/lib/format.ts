import type { Listing } from "./types";

const formatter = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 });
export const number = (value: number) => formatter.format(value);

export const priceText = (listing: Listing) =>
  listing.price_billion ? `${number(listing.price_billion)} tỷ` : "Giá thỏa thuận";

/** Triệu đồng mỗi m², hoặc `null` khi thiếu giá hay diện tích. */
export const unitPrice = ({ price_billion, area_m2 }: Listing) =>
  price_billion && area_m2 ? (price_billion * 1000) / area_m2 : null;

export const date = (iso: string) => iso.split("-").reverse().join("/");

export const dataNotice = (iso: string) => `Dữ liệu ngày ${date(iso)}, tin có thể không còn bán.`;

export const areaText = (listing: Listing) =>
  listing.area_m2 ? `${number(listing.area_m2)} m²` : null;

export const facts = (listing: Listing) =>
  [
    areaText(listing),
    listing.bedrooms && `${listing.bedrooms} phòng ngủ`,
    listing.bathrooms && `${listing.bathrooms} phòng tắm`,
    listing.floors && `${listing.floors} tầng`,
    listing.legal_status?.label,
  ]
    .filter(Boolean)
    .join(" · ");

export const placeText = ({ ward, former_area }: Listing) =>
  [ward, former_area && `(${former_area} cũ)`].filter(Boolean).join(" ") || "Chưa rõ khu vực";

export const distance = (km: number, byRoad: boolean) =>
  `${number(km)} km${byRoad ? "" : " đường chim bay"}`;

export const clip = (text: string, length: number) =>
  text.length > length ? `${text.slice(0, length - 1).trimEnd()}…` : text;

/** Bỏ dấu và viết thường, để ô lọc danh sách khớp cả khi gõ không dấu. */
export const fold = (text: string) =>
  text.normalize("NFD").replace(/\p{M}/gu, "").replace(/[đĐ]/g, "d").toLowerCase();

/** Chỉ mở liên kết http(s), vì địa chỉ đến từ dữ liệu thu thập. */
export const safeUrl = (url: string) => (/^https?:\/\//i.test(url) ? url : undefined);
