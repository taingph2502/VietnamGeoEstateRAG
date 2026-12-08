import { expect, test } from "@playwright/test";

test("chính sách bảo mật chặn gửi dữ liệu ra ngoài mà không làm hỏng trang", async ({ page }) => {
  const blocked: string[] = [];
  await page.exposeFunction("report", (directive: string) => blocked.push(directive));
  await page.addInitScript(() =>
    document.addEventListener("securitypolicyviolation", (event) =>
      (window as unknown as { report: (d: string) => void }).report(event.effectiveDirective),
    ),
  );
  for (const path of ["/", "/?q=can+ho", "/tin/90000001", "/tu-van", "/da-luu"]) {
    const response = await page.goto(path);
    expect(response?.headers()["x-content-type-options"]).toBe("nosniff");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  }
  // Ảnh của API giả nằm ngoài danh sách cho phép, nên bị chặn là đúng.
  expect(blocked.filter((directive) => directive !== "img-src")).toEqual([]);

  const sent = await page.evaluate(() =>
    fetch("http://127.0.0.1:58900/health", { mode: "no-cors" }).then(
      () => true,
      () => false,
    ),
  );
  expect(sent).toBe(false);
  await expect.poll(() => blocked).toContain("connect-src");
});

test("cầu nối chỉ mở các đường dẫn trình duyệt cần", async ({ request }) => {
  for (const path of [
    "filters",
    "health",
    "docs",
    "listings/90000001/related",
    "listings/%2e%2e/health",
  ]) {
    expect((await request.get(`/api/${path}`)).status(), path).toBe(404);
  }
  expect((await request.post("/api/search", { data: {} })).status()).toBe(404);
  expect((await request.get("/api/listings/90000001")).status()).toBe(200);
});
