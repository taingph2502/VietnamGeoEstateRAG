import { describe, expect, it } from "vitest";

import { dropCondition, isEmpty, parseAmount, readSearch, searchHref } from "./query";

const read = (query: string) => readSearch(new URLSearchParams(query));
const condition = (key: string, is_filter: boolean) =>
  ({ key, is_filter, label: "", strength: "required" }) as const;

describe("trạng thái tìm kiếm trong URL", () => {
  it("đọc lại đúng những gì đã ghi", () => {
    const state = {
      query: "căn hộ & nhà 5 tỷ?",
      filters: {
        property_types: ["house", "villa"],
        places: ["former_area:Quận 7"],
        price_max: 4.5,
      },
      removed: ["not:near:market"],
    };
    expect(read(searchHref(state).slice(2))).toEqual(state);
  });
  it("bỏ qua số sai và giá trị lặp", () => {
    expect(read("price_min=abc&price_max=-1&area_min=0&near=park&near=park").filters).toEqual({
      near: ["park"],
    });
  });
  it("trang đầu khi không có câu hỏi lẫn bộ lọc", () => {
    expect(isEmpty(read("q=++&removed=x"))).toBe(true);
    expect(isEmpty(read("near=park"))).toBe(false);
    expect(searchHref(read(""))).toBe("/");
  });
});

describe("bỏ điều kiện", () => {
  it("của câu hỏi thì ghi vào removed", () => {
    const next = dropCondition(read("q=a&price_max=5"), condition("price_billion", false));
    expect(next.removed).toEqual(["price_billion"]);
    expect(next.filters.price_max).toBe(5);
  });
  it.each([
    ["price_billion", "price_min=1&price_max=5"],
    ["area_m2", "area_min=1&area_max=5"],
    ["bedrooms", "bedrooms_min=2"],
    ["bathrooms", "bathrooms_min=2"],
    ["property_type", "property_types=house"],
    ["legal_status", "legal_statuses=deed"],
    ["furnishing", "furnishings=full"],
    ["house_direction", "house_directions=east"],
    ["places", "places=ward%3A1"],
    ["near:park", "near=park"],
    ["feature:pool", "features=pool"],
  ])("của bộ lọc thì xóa đúng mục %s", (key, query) => {
    const next = dropCondition(read(`${query}&q=a`), condition(key, true));
    expect(searchHref(next)).toBe("/?q=a");
  });
  it("chỉ xóa một tiện ích trong nhiều tiện ích", () => {
    const next = dropCondition(read("near=park&near=metro"), condition("near:park", true));
    expect(next.filters.near).toEqual(["metro"]);
  });
});

it.each([
  ["4,5", 4.5],
  ["4.5", 4.5],
  ["1.200", 1200],
  ["1.200,5", 1200.5],
  [" 7 ", 7],
  ["0", null],
  ["-3", null],
  ["5 tỷ", null],
])("đọc số %s", (text, value) => expect(parseAmount(text)).toBe(value));
