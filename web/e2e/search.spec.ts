import { expect, test } from "@playwright/test";

const QUERY = "căn hộ khoảng 5 tỷ gần trường, không gần chợ";
const url = (query: string) => `/?q=${encodeURIComponent(query)}`;

test("tìm, bỏ điều kiện, khôi phục rồi quay lại", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("searchbox").or(page.getByLabel("Mô tả nhà bạn cần tìm")).fill(QUERY);
  await page.getByRole("button", { name: "Tìm", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "2 tin đạt mọi điều kiện bắt buộc",
  );
  await expect(page.getByText("1 tin gần đạt.")).toBeVisible();
  await expect(page.getByText("Giá khoảng 5 tỷ (đã nới)")).toHaveCount(1);
  await expect(page.getByText("Dữ liệu ngày 04/10/2026, tin có thể không còn bán.")).toBeVisible();

  await page.getByRole("link", { name: "Bỏ điều kiện Giá khoảng 5 tỷ" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "3 tin đạt mọi điều kiện bắt buộc",
  );
  await page.getByRole("link", { name: "Khôi phục 1 điều kiện đã bỏ" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "2 tin đạt mọi điều kiện bắt buộc",
  );
  await page.goBack();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "3 tin đạt mọi điều kiện bắt buộc",
  );
});

test("bộ lọc kiểm tra số, giữ câu hỏi và bỏ được từ nhãn", async ({ page }) => {
  await page.goto(url(QUERY));
  await page.getByRole("button", { name: "Bộ lọc" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Giá từ (tỷ)").fill("6");
  await dialog.getByLabel("Giá đến (tỷ)").fill("5,5");
  await dialog.getByRole("button", { name: "Xem kết quả" }).click();
  await expect(dialog.getByRole("alert")).toHaveText("Mức thấp nhất đang lớn hơn mức cao nhất.");
  await dialog.getByLabel("Giá từ (tỷ)").fill("");
  await dialog.getByLabel("Lọc danh sách khu vực").fill("thao dien");
  await expect(dialog.getByLabel("Phường Tân Mỹ")).toBeHidden();
  await dialog.getByLabel("Phường Thảo Điền").check();
  await dialog.getByLabel("Lọc danh sách khu vực").fill("quận 7");
  await dialog.getByRole("button", { name: "Xem kết quả" }).click();

  await expect(page).toHaveURL(/price_max=5\.5/);
  await expect(page).toHaveURL(/places=ward%3A2/);
  await expect(page.getByLabel("Mô tả nhà bạn cần tìm")).toHaveValue(QUERY);
  await expect(page.getByRole("button", { name: "Bộ lọc (2)" })).toBeVisible();
  await page.getByRole("link", { name: "Bỏ điều kiện Giá tối đa 5.5 tỷ" }).click();
  await expect(page).not.toHaveURL(/price_max/);
  await expect(page).toHaveURL(/places=ward%3A2/);
});

test("báo rõ khi không có tin, đồ thị tắt hoặc máy chủ hỏng", async ({ page }) => {
  await page.goto(url("không có gì"));
  await expect(page.getByText("Không có tin nào đạt, kể cả khi đã nới")).toBeVisible();
  await expect(page.getByRole("link", { name: "Bỏ “Cách chợ trên 1,5 km”" })).toBeVisible();
  await page.goto(url("đồ thị tắt"));
  await expect(page.getByText("Đồ thị quan hệ đang tắt.")).toBeVisible();
  await page.goto(url("máy chủ hỏng"));
  await expect(page.getByText("Cơ sở dữ liệu đang tắt.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Thử lại" })).toBeVisible();
});

test("mọi trang vừa màn hình hẹp @mobile", async ({ page }) => {
  await page.addInitScript(() =>
    localStorage.setItem("geoestate.saved", "[90000001,90000002,90000003]"),
  );
  for (const path of ["/", url(QUERY), "/tin/90000001", "/tu-van", "/da-luu"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    if (path === "/da-luu") await expect(page.getByRole("table")).toBeVisible();
    const extra = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(extra, path).toBe(0);
  }
});
