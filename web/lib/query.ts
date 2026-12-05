// Toàn bộ trạng thái tìm kiếm nằm trong URL, nên nút quay lại và chia sẻ đường dẫn luôn đúng.
import type { components } from "./schema";
import type { Condition } from "./types";

type Filters = Partial<components["schemas"]["Filters"]>;

export interface SearchState {
  query: string;
  filters: Filters;
  /** `key` của các điều kiện người dùng đã bỏ khỏi cách hiểu câu hỏi. */
  removed: string[];
}

export const LIST_FILTERS = [
  "property_types",
  "places",
  "near",
  "legal_statuses",
  "furnishings",
  "house_directions",
  "features",
] as const;
export const AMOUNT_FILTERS = ["price_min", "price_max", "area_min", "area_max"] as const;
export const COUNT_FILTERS = ["bedrooms_min", "bathrooms_min"] as const;
const NUMBER_FILTERS = [...AMOUNT_FILTERS, ...COUNT_FILTERS];

export const MAX_QUERY = 500;

export function readSearch(params: URLSearchParams): SearchState {
  const filters: Filters = {};
  for (const name of LIST_FILTERS) {
    const values = [...new Set(params.getAll(name))];
    if (values.length) filters[name] = values;
  }
  for (const name of NUMBER_FILTERS) {
    const value = Number(params.get(name));
    if (value > 0 && Number.isFinite(value)) filters[name] = value;
  }
  return {
    query: (params.get("q") ?? "").trim().slice(0, MAX_QUERY),
    filters,
    removed: [...new Set(params.getAll("removed"))],
  };
}

export function filterEntries(filters: Filters): [string, string][] {
  return [
    ...LIST_FILTERS.flatMap((name) =>
      (filters[name] ?? []).map((v): [string, string] => [name, v]),
    ),
    ...NUMBER_FILTERS.flatMap((name): [string, string][] =>
      filters[name] == null ? [] : [[name, String(filters[name])]],
    ),
  ];
}

export function searchHref({ query, filters, removed }: SearchState): string {
  const params = new URLSearchParams(query ? { q: query } : undefined);
  for (const [name, value] of filterEntries(filters)) params.append(name, value);
  for (const key of removed) params.append("removed", key);
  return params.size ? `/?${params}` : "/";
}

export const isEmpty = (state: SearchState) =>
  !state.query && filterEntries(state.filters).length === 0;

const RANGES: Record<string, (typeof NUMBER_FILTERS)[number][]> = {
  price_billion: ["price_min", "price_max"],
  area_m2: ["area_min", "area_max"],
  bedrooms: ["bedrooms_min"],
  bathrooms: ["bathrooms_min"],
};
const CHOICES: Record<string, (typeof LIST_FILTERS)[number]> = {
  property_type: "property_types",
  legal_status: "legal_statuses",
  furnishing: "furnishings",
  house_direction: "house_directions",
  places: "places",
};

/** Bỏ một điều kiện: của câu hỏi thì ghi vào `removed`, của bộ lọc thì xóa khỏi bộ lọc. */
export function dropCondition(state: SearchState, { key, is_filter }: Condition): SearchState {
  if (!is_filter) return { ...state, removed: [...state.removed, key] };
  const filters = { ...state.filters };
  const [subject, code] = key.split(":");
  if (subject === "near") filters.near = filters.near?.filter((c) => c !== code);
  else if (subject === "feature") filters.features = filters.features?.filter((c) => c !== code);
  else if (subject in CHOICES) delete filters[CHOICES[subject]];
  else for (const name of RANGES[subject] ?? []) delete filters[name];
  return { ...state, filters };
}

/** Đọc số người dùng gõ kiểu Việt: "4,5" hoặc "1.200". `null` khi không phải số dương. */
export function parseAmount(text: string): number | null {
  const plain = text
    .trim()
    .replace(/\.(?=\d{3}(\D|$))/g, "")
    .replace(",", ".");
  const value = /^\d+(\.\d+)?$/.test(plain) ? Number(plain) : 0;
  return value > 0 ? value : null;
}
