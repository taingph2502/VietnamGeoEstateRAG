import { expect, type Page, test } from "@playwright/test";

async function open(page: Page) {
  await page.goto("/");
  await page.evaluate(() => {
    const settings = { provider: "gemini", key: "khoa-dung", model: "" };
    localStorage.setItem("geoestate.llm", JSON.stringify(settings));
  });
}
async function ask(page: Page, question: string) {
  await page.getByLabel("Câu hỏi cho trợ lý").fill(question);
  await page.getByRole("button", { name: "Gửi", exact: true }).click();
}

test("cần khóa, từ chối khóa sai, lưu và xóa khóa đúng", async ({ page }) => {
  await page.goto("/tu-van");
  await expect(page.getByText("Cần khóa AI để tư vấn.")).toBeVisible();
  await page.getByRole("button", { name: "Nhập khóa", exact: true }).click();
  const dialog = page.getByRole("dialog");
  const key = dialog.getByLabel("Khóa", { exact: true });
  await key.fill("khoa-sai");
  await dialog.getByRole("button", { name: "Kiểm tra và lưu" }).click();
  await expect(dialog.getByRole("status")).toHaveText("Khóa AI không đúng.");
  expect(await page.evaluate(() => localStorage.getItem("geoestate.llm"))).toBeNull();
  await key.fill("khoa-dung");
  await dialog.getByRole("button", { name: "Kiểm tra và lưu" }).click();
  await expect(dialog.getByRole("status")).toContainText("Khóa dùng được với model mau-1");
  await dialog.getByRole("button", { name: "Đóng" }).click();
  await expect(page.getByLabel("Câu hỏi cho trợ lý")).toBeVisible();
  await page.getByRole("button", { name: "Khóa AI: Google Gemini" }).click();
  await page.getByRole("button", { name: "Xóa khóa" }).click();
  await expect(page.getByText("Cần khóa AI để tư vấn.")).toBeVisible();
});

test("trả lời theo tin đang hiển thị, dẫn đúng số tin và bỏ liên kết lạ", async ({ page }) => {
  await open(page);
  await page.goto("/?q=can+ho");
  await page.getByRole("link", { name: "Hỏi trợ lý" }).click();
  await ask(page, "tin nào đáng xem?");
  const log = page.getByRole("log");
  await expect(log).toContainText("Bạn gửi 1 tin nhắn, đang xem 3 tin.");
  await expect(log.getByText("Nên xem")).toHaveRole("strong");
  await expect(log.getByRole("link")).toHaveCount(1);
  await expect(log.locator("img")).toHaveCount(0);
  await log.getByRole("link", { name: "Xem tin 2" }).click();
  await expect(page).toHaveURL("/tin/90000002");
  await page.goBack();
  await expect(log).toContainText("Bạn gửi 1 tin nhắn");
  await ask(page, "còn gì nữa?");
  await expect(log).toContainText("Bạn gửi 3 tin nhắn");
});

test("trợ lý tìm tin thì danh sách bên cạnh đổi theo", async ({ page }) => {
  await open(page);
  await page.goto("/tu-van");
  await expect(page.getByText("Chưa có tin nào.")).toBeVisible();
  await ask(page, "Tìm căn hộ");
  await expect(page.locator(".side li")).toHaveCount(3);
  await expect(page.getByRole("log").getByRole("link", { name: "Xem tin 2" })).toBeVisible();
});

test("dừng giữa chừng giữ lại phần đã trả lời", async ({ page }) => {
  await open(page);
  await page.goto("/tu-van");
  await ask(page, "trả lời chậm");
  await expect(page.getByText("Bạn gửi 1 tin nhắn")).toBeVisible();
  await page.getByRole("button", { name: "Dừng" }).click();
  await expect(page.getByRole("log")).toContainText("(Đã dừng.)");
  await expect(page.getByRole("log")).not.toContainText("chỗ này");
});

test("lỗi của nhà cung cấp hiện rõ và không vào lịch sử gửi đi", async ({ page }) => {
  await open(page);
  await page.goto("/tu-van");
  await ask(page, "câu này hết hạn mức");
  await expect(page.getByRole("log")).toContainText("Khóa AI đã hết hạn mức.");
  await page.getByRole("button", { name: "Gửi lại" }).click();
  await expect(page.getByRole("log").locator(".me")).toHaveCount(1);
  await ask(page, "câu khác");
  await expect(page.getByRole("log")).toContainText("Bạn gửi 1 tin nhắn");
});
