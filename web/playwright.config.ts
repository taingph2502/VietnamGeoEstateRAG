import { defineConfig, devices } from "@playwright/test";

const WEB = "http://127.0.0.1:53900";
const API = "http://127.0.0.1:58900";

// Chạy trên bản build thật với API giả, nên không cần cơ sở dữ liệu hay khóa AI.
export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  workers: 4,
  forbidOnly: !!process.env.CI,
  reporter: "list",
  use: {
    baseURL: WEB,
    // PW_CHANNEL=msedge hoặc chrome: dùng trình duyệt có sẵn thay vì tải Chromium.
    channel: process.env.PW_CHANNEL,
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], channel: process.env.PW_CHANNEL } },
    {
      name: "mobile",
      use: { ...devices["Pixel 7"], channel: process.env.PW_CHANNEL },
      grep: /@mobile/,
    },
  ],
  webServer: [
    { command: "node e2e/fake-api.mts", url: `${API}/health`, reuseExistingServer: false },
    {
      command: "npx next start -H 127.0.0.1 -p 53900",
      url: `${WEB}/da-luu`,
      env: { API_URL: API },
      reuseExistingServer: false,
    },
  ],
});
