import { expect, it } from "vitest";

import { compare } from "./compare";
import type { Listing } from "./types";

const listing = (price_billion: number | null, area_m2: number, project: string | null = "A") =>
  ({
    price_billion,
    area_m2,
    project,
    property_type: { code: "house", label: "Nhà riêng" },
    features: [],
    nearest: [],
  }) as unknown as Listing;
const row = (rows: ReturnType<typeof compare>, name: string) => rows.find((r) => r.name === name);

it("đánh dấu giá thấp nhất và diện tích lớn nhất, kể cả khi bằng nhau", () => {
  const rows = compare([listing(5, 80), listing(4, 80), listing(4, 60)], false);
  expect(row(rows, "Giá")?.best).toEqual([1, 2]);
  expect(row(rows, "Diện tích")?.best).toEqual([0, 1]);
});

it("không xếp hạng khi bằng nhau hoặc chỉ một tin có giá", () => {
  expect(row(compare([listing(5, 80), listing(5, 80)], false), "Giá")?.best).toEqual([]);
  expect(row(compare([listing(5, 80), listing(null, 60)], false), "Giá")?.best).toEqual([]);
});

it("ẩn dòng không tin nào có, và dòng giống nhau khi được yêu cầu", () => {
  const listings = [listing(5, 80), listing(4, 80)];
  expect(row(compare(listings, false), "Số tầng")).toBeUndefined();
  expect(row(compare(listings, false), "Dự án")?.values).toEqual(["A", "A"]);
  expect(compare(listings, true).map((r) => r.name)).toEqual(["Giá", "Giá mỗi m²"]);
});
