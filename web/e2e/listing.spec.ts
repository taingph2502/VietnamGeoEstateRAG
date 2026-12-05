import { expect, test } from "@playwright/test";

test("xem chi tiết, đồ thị, tin liên quan rồi mở tin khác", async ({ page }) => {
  await page.goto("/tin/90000001");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Căn hộ view sông");
  await expect(page.getByText("Dòng hai <b>không phải HTML</b>.")).toBeVisible();
  await expect(page.getByText("2,2 km đường chim bay")).toBeVisible();
  await expect(page.getByRole("link", { name: "Mở tin gốc" })).toHaveAttribute(
    "href",
    "https://example.com/tin/90000001",
  );
  await expect(page.getByText("Cùng dự án Vườn Xanh Mẫu").first()).toBeVisible();
  await page.getByRole("link", { name: "Mở tin Căn góc tầng cao" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Căn góc tầng cao");
});

test("ảnh hỏng thì thay bằng hình vẽ, và mở được bộ ảnh", async ({ page }) => {
  await page.goto("/tin/90000001");
  const shots = page.locator(".shots");
  await expect(shots.locator("svg")).toHaveCount(3);
  await expect(shots.locator("img")).toHaveCount(0);
  await shots.getByRole("button", { name: "Xem 4 ảnh" }).click();
  const dialog = page.getByRole("dialog", { name: "Ảnh của tin" });
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
});

test("đồ thị tắt không làm hỏng trang chi tiết", async ({ page }) => {
  await page.goto("/tin/90000005");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Căn hộ gần công viên");
  await expect(page.getByText("Đồ thị quan hệ đang tắt, nên chưa vẽ được hình")).toBeVisible();
});

test("tin không tồn tại trả về 404", async ({ page }) => {
  for (const id of ["12345678", "abc"]) {
    const response = await page.goto(`/tin/${id}`);
    expect(response?.status()).toBe(404);
    await expect(page.getByText("Không tìm thấy trang hoặc tin này")).toBeVisible();
  }
});

test("lưu tin, còn sau khi tải lại, rồi so sánh", async ({ page }) => {
  await page.goto("/tin/90000001");
  await page.getByRole("button", { name: "Lưu tin" }).click();
  await page.goto("/tin/90000003");
  await page.getByRole("button", { name: "Lưu tin" }).click();
  await expect(page.getByRole("link", { name: "Đã lưu (2)" })).toBeVisible();
  await page.goto("/da-luu");
  const price = page.getByRole("row", { name: /^Giá / }).first();
  await expect(price.getByRole("cell")).toHaveText(["5,2 tỷ", "7,1 tỷ"]);
  await expect(price.locator(".best")).toHaveText("5,2 tỷ");
  await expect(page.getByRole("rowheader", { name: "Dự án" })).toBeVisible();
  await page.getByLabel("Chỉ hiện điểm khác nhau").check();
  await expect(page.getByRole("rowheader", { name: "Dự án" })).toBeHidden();
  await page.getByRole("button", { name: "Bỏ lưu" }).first().click();
  await expect(page.getByText("Chọn từ 2 đến 4 tin để so sánh.")).toBeVisible();
});

test("tin đã lưu không còn trong dữ liệu thì gỡ được", async ({ page }) => {
  await page.goto("/");
  await page.evaluate(() => localStorage.setItem("geoestate.saved", "[90000001,11111111]"));
  await page.goto("/da-luu");
  await expect(page.getByText("1 tin không còn trong dữ liệu.")).toBeVisible();
  await page.getByRole("button", { name: "Bỏ khỏi danh sách" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("1 tin đã lưu");
});
