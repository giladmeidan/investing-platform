import { defineConfig } from "@playwright/test";

// `make journey` starts a throw-away copy of the app and gives its address.
const baseURL = process.env.TEST_WEB_URL;
if (!baseURL) throw new Error("run the browser tests with: make journey");

export default defineConfig({
  testDir: ".",
  testMatch: /\.spec\.[cm]?[jt]sx?$/,
  forbidOnly: true,
  workers: 1, // one of them stops the database
  timeout: 60_000,
  use: { baseURL, trace: "retain-on-failure" },
});
